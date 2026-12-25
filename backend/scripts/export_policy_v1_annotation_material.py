"""Exporta o corpus admissível de cada caso P2, para a anotação humana.

Uso (a partir de backend/):

    python -m scripts.export_policy_v1_annotation_material \\
        --cases CASES-BOUND.json --institution-code CODE --output-dir DIR \\
        [--corpus-inventory INVENTARIO.json]

- ``--cases`` — o ficheiro de casos com ``expected_snapshot_id`` fixado por
  ``scripts.export_policy_v1_case_snapshots``; um caso sem snapshot é recusado.
- ``--institution-code`` — a instituição do piloto; tem de ser a do ficheiro de
  casos (identificação dupla, para não exportar outra instituição por engano).
- ``--output-dir`` — um diretório novo ou vazio; nada é sobrescrito.
- ``--corpus-inventory`` — opcional: o inventário exportado por
  ``scripts.export_policy_v1_corpus_inventory`` antes da rotulagem; a base tem
  de estar exatamente nesse estado.

Escreve ``DIR/annotation-manifest.json`` e, por caso, ``DIR/cases/NNN.json`` e
``DIR/cases/NNN.md`` (:mod:`app.evaluation.policy_v1.annotation_material`). Só
lê a base, numa transação ``REPEATABLE READ`` e ``READ ONLY``: não altera
documentos, permissões, casos nem rótulos, e não chama modelos. O material
**contém conteúdo documental** e fica no ambiente autorizado; não é acrescentado
ao Git. No terminal escreve apenas contagens.

Códigos de saída: 0 sucesso; 2 argumentos ou diretório não vazio; 3 entradas
inválidas; 4 falha de escrita, sem pacote publicado; 5 estado documental diferente
do fixado (snapshot ou inventário).
"""

import argparse
import json
import os
import shutil
import sys
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from pydantic import ValidationError

from app.core.config import settings
from app.database.session import SessionLocal
from app.evaluation.policy_v1.annotation_material import (
    AnnotationExportError,
    build_annotation_package,
)
from app.evaluation.policy_v1.artifacts import git_state
from app.evaluation.policy_v1.cases import EvaluationCaseSet
from app.evaluation.policy_v1.report import describe_validation_error

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
EXIT_USAGE = 2
EXIT_WRITE = 4
EXIT_CODES = {"invalid": 3, "provenance": 5}


def publish_package(target: Path, files: Mapping[str, bytes]) -> None:
    """Publica o pacote inteiro ou nada, sem substituir dados existentes.

    Escreve num diretório temporário ao lado do destino, relê e compara cada
    ficheiro, e só então lhe dá o nome final. Numa interrupção abrupta pode
    sobrar o temporário (``.NOME.partial-…``), nunca um destino incompleto.
    """
    target = target.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = target.with_name(f".{target.name}.partial-{uuid4().hex}")
    staging.mkdir()
    try:
        for name, content in files.items():
            path = staging / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            if path.read_bytes() != content:
                raise OSError("a written file differs from its content")
        if target.exists():
            target.rmdir()  # Só remove um diretório vazio; caso contrário, falha.
        staging.rename(target)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="export_policy_v1_annotation_material")
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--institution-code", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--corpus-inventory", type=Path)
    args = parser.parse_args(argv)

    if args.output_dir.exists() and any(args.output_dir.iterdir()):
        sys.stderr.write("refusing to write into a non-empty output directory\n")
        return EXIT_USAGE
    try:
        cases_data = args.cases.read_bytes()
        inventory = args.corpus_inventory.read_bytes() if args.corpus_inventory else None
    except OSError as exc:
        sys.stderr.write(f"cannot read an input file: {type(exc).__name__}\n")
        return EXIT_USAGE
    try:
        cases = EvaluationCaseSet.model_validate(json.loads(cases_data))
    except json.JSONDecodeError:
        sys.stderr.write("the case file is not valid JSON\n")
        return EXIT_CODES["invalid"]
    except ValidationError as exc:
        sys.stderr.write(f"invalid case file: {describe_validation_error(exc)}\n")
        return EXIT_CODES["invalid"]

    try:
        with SessionLocal() as db:
            package = build_annotation_package(
                db,
                cases,
                cases_data=cases_data,
                institution_code=args.institution_code,
                supplied_inventory=inventory,
                # A mesma configuração com que export_policy_v1_case_snapshots fixou
                # os snapshots: outra daria outro snapshot_id, e é recusada.
                snapshot_top_k=settings.answering_default_top_k,
                exported_at=datetime.now(UTC),
                export_git=git_state(REPOSITORY_ROOT),
            )
            db.rollback()
    except AnnotationExportError as exc:
        sys.stderr.write(f"{exc}\n")
        return EXIT_CODES[exc.kind]

    # Só depois de toda a leitura.
    try:
        publish_package(args.output_dir, package.files)
    except OSError as exc:
        sys.stderr.write(f"cannot write the package: {type(exc).__name__}\n")
        return EXIT_WRITE
    sys.stdout.write(json.dumps({"cases": package.cases, "chunks": package.chunks}) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
