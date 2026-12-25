"""Material de anotação humana: o corpus admissível completo de cada caso P2.

Os anotadores precisam das mesmas evidências, identificáveis e reproduzíveis,
para escrever o ``trace`` dos rótulos por chunk ID. Este módulo exporta, para
cada caso de um ficheiro com snapshots fixados, **todo** o universo documental
que a semântica D0 admite nesse contexto — instituição, papel, idioma, data de
referência, oficialidade e versão efetiva —, não os top-k de uma pesquisa.

A admissibilidade não é redefinida aqui: o universo de cada caso é
``RetrievalEligibility.select_eligible_chunk_ids`` com o mesmo
``RetrievabilityContext`` que o snapshot do caso usa (C1–C11 e a autorização por
papel, C13). Um conteúdo vedado ao papel do caso nunca entra no seu material.

Coerência e proveniência
------------------------

- Toda a leitura corre numa única transação PostgreSQL ``REPEATABLE READ`` e
  ``READ ONLY``: um só estado documental, e nenhuma escrita possível.
- O snapshot de cada caso é recalculado como em
  ``scripts.export_policy_v1_case_snapshots`` e tem de ser o
  ``expected_snapshot_id`` fixado; caso contrário, nada é escrito.
- O inventário documental da instituição (o artefacto congelado ``manifest``) é
  lido na mesma transação; se for dado o ficheiro exportado antes da rotulagem,
  tem de coincidir.

O que fica de fora
------------------

Nenhuma resposta dos sistemas, estimativa de modelos, ação da política, rótulo,
sugestão de rótulo ou juízo pré-preenchido: o material só junta o ficheiro de
casos e a base documental. ``family`` e ``source_kind`` são transportados do
ficheiro de casos, sem inferência nem definições.

O material contém conteúdo documental: fica no ambiente autorizado e não é
versionado. Nada dele é escrito no terminal ou em logs.
"""

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Final, Literal
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.documents.retrievability import (
    DOCUMENT_ACCESS_POLICY_VERSION,
    RetrievabilityContext,
    RetrievalEligibility,
)
from app.evaluation.policy_v1.cases import EvaluationCase, EvaluationCaseSet
from app.evaluation.policy_v1.corpus_inventory import (
    collect_corpus_inventory,
    corpus_inventory_bytes,
)
from app.evaluation.policy_v1.freeze import FreezeError, sha256
from app.evaluation.policy_v1.message_review import _inline, verbatim_block
from app.evaluation.snapshot_builder import build_evaluation_snapshot
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.document_version import DocumentVersion
from app.models.institution import Institution

ANNOTATION_MATERIAL_VERSION: Final = "policy_v1_annotation_material_1"
MANIFEST_FILE: Final = "annotation-manifest.json"

#: O que o material nunca contém (declarado no manifesto e verificado por teste).
EXCLUDED_CONTENT: Final = (
    "system responses",
    "model estimates",
    "policy actions or rules",
    "labels, label suggestions or prefilled judgments",
    "content not admissible for the case's role, language, date or officiality",
)

ErrorKind = Literal["invalid", "provenance"]


class AnnotationExportError(ValueError):
    """A exportação não pode ser feita: ``invalid`` (entradas) ou ``provenance``
    (estado documental diferente do fixado)."""

    def __init__(self, kind: ErrorKind, message: str) -> None:
        super().__init__(message)
        self.kind = kind


@dataclass(frozen=True)
class AnnotationPackage:
    files: Mapping[str, bytes]
    cases: int
    chunks: int


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _iso(value: date | None) -> str | None:
    return None if value is None else value.isoformat()


def _context(institution_id: UUID, case: EvaluationCase) -> RetrievabilityContext:
    # O mesmo contexto que build_evaluation_snapshot constrói para o caso.
    return RetrievabilityContext(
        institution_id=institution_id,
        language=case.language,
        reference_date=case.reference_date,
        official_only=case.official_only,
        requester_role=case.requester_role,
    )


def admissible_documents(
    db: Session, institution_id: UUID, case: EvaluationCase
) -> list[dict[str, Any]]:
    """O corpus admissível completo do caso, por documento e versão efetiva."""
    eligible = RetrievalEligibility.select_eligible_chunk_ids(_context(institution_id, case))
    rows = db.execute(
        select(
            Document.id,
            Document.title,
            Document.language,
            Document.official_source,
            Document.source_url,
            Document.valid_from,
            Document.valid_until,
            DocumentVersion.id,
            DocumentVersion.version_number,
            DocumentVersion.checksum_sha256,
            DocumentChunk.id,
            DocumentChunk.chunk_index,
            DocumentChunk.page_number,
            DocumentChunk.section_title,
            DocumentChunk.structure_type,
            DocumentChunk.content,
            DocumentChunk.normalized_content,
        )
        .join(Document, Document.id == DocumentChunk.document_id)
        .join(DocumentVersion, DocumentVersion.id == DocumentChunk.document_version_id)
        .where(DocumentChunk.id.in_(eligible))
        .order_by(Document.title, Document.id, DocumentVersion.id, DocumentChunk.chunk_index)
    ).all()
    documents: dict[tuple[UUID, UUID], dict[str, Any]] = {}
    for row in rows:
        key = (row[0], row[7])
        document = documents.setdefault(
            key,
            {
                "document_id": str(row[0]),
                "title": row[1],
                "language": row[2],
                "official_source": row[3],
                "source_url": row[4],
                "valid_from": _iso(row[5]),
                "valid_until": _iso(row[6]),
                "document_version_id": str(row[7]),
                "version_number": row[8],
                "version_checksum_sha256": row[9],
                "chunks": [],
            },
        )
        # Recalculados a partir do conteúdo, como no inventário documental.
        document["chunks"].append(
            {
                "chunk_id": str(row[10]),
                "chunk_index": row[11],
                "page_number": row[12],
                "section_title": row[13],
                "structure_type": row[14],
                "content": row[15],
                "content_sha256": _sha256_text(row[15]),
                "normalized_content_sha256": _sha256_text(row[16]),
            }
        )
    return list(documents.values())


def _case_header(case: EvaluationCase) -> dict[str, Any]:
    return {
        "case_id": case.case_id,
        "query": case.query,
        "language": case.language,
        "reference_date": case.reference_date.isoformat(),
        "requester_role": case.requester_role,
        "official_only": case.official_only,
        # Transportados do ficheiro de casos, tal como estão.
        "family": case.family,
        "source_kind": case.source_kind,
        "expected_snapshot_id": case.expected_snapshot_id,
    }


def _markdown(material: Mapping[str, Any]) -> str:
    case = material["case"]
    corpus = material["admissible_corpus"]
    lines = [
        f"# Material de anotação — caso {_inline(case['case_id'])}",
        "",
        "> **Material do ambiente autorizado.** Contém o pedido do caso e o texto",
        "> integral dos segmentos admissíveis para o seu contexto. Não o copie para",
        "> logs, issues, conversas externas ou repositórios.",
        "",
        "Pedido:",
        "",
        *verbatim_block(case["query"]),
        f"- Data de referência: {case['reference_date']} · papel: `{case['requester_role']}`"
        f" · idioma: `{case['language']}` · só fontes oficiais: "
        f"{'sim' if case['official_only'] else 'não'}",
        f"- Família: `{case['family']}` · origem: `{case['source_kind']}` (do ficheiro de casos)",
        f"- Snapshot: `{case['expected_snapshot_id']}` · corpus: `{corpus['corpus_digest']}`",
        f"- Documentos admissíveis: {len(corpus['documents'])} · segmentos: "
        f"{sum(len(d['chunks']) for d in corpus['documents'])}",
        "",
        "Cite as evidências pelo `chunk_id` indicado em cada segmento.",
        "",
    ]
    for document in corpus["documents"]:
        lines += [
            f"## {_inline(document['title'])}",
            "",
            f"- documento `{document['document_id']}` · versão efetiva "
            f"`{document['document_version_id']}` (n.º {document['version_number']})",
            f"- oficial: {'sim' if document['official_source'] else 'não'} · vigência: "
            f"{document['valid_from'] or 'sem limite'} → {document['valid_until'] or 'sem limite'}",
            "",
        ]
        for chunk in document["chunks"]:
            page = "" if chunk["page_number"] is None else f", página {chunk['page_number']}"
            lines += [
                f"### `{chunk['chunk_id']}`",
                "",
                f"Segmento {chunk['chunk_index']}{page} · "
                f"`content_sha256` {chunk['content_sha256']}",
                "",
                *verbatim_block(chunk["content"]),
            ]
    return "\n".join(lines).rstrip("\n") + "\n"


def _json_bytes(payload: Any) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def build_annotation_package(
    db: Session,
    cases: EvaluationCaseSet,
    *,
    cases_data: bytes,
    institution_code: str,
    supplied_inventory: bytes | None,
    snapshot_top_k: int,
    exported_at: datetime,
    export_git: tuple[str | None, bool],
) -> AnnotationPackage:
    """Lê a base numa transação só de leitura e devolve os ficheiros do pacote.

    Recusa — sem escrever nada — uma instituição diferente da do ficheiro de
    casos, casos sem snapshot fixado, snapshots diferentes dos fixados e um
    inventário diferente do fornecido.
    """
    if institution_code != cases.institution_code:
        raise AnnotationExportError("invalid", "the institution differs from the case file")
    unbound = [case.case_id for case in cases.cases if case.expected_snapshot_id is None]
    if unbound:
        raise AnnotationExportError(
            "invalid", f"{len(unbound)} case(s) have no expected_snapshot_id; bind them first"
        )
    # Primeira instrução da transação: um só estado documental, sem escritas.
    db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
    institution = db.scalar(select(Institution).where(Institution.code == institution_code))
    if institution is None:
        raise AnnotationExportError("invalid", "institution not found")
    try:
        inventory = corpus_inventory_bytes(collect_corpus_inventory(db, institution.id))
        supplied = None if supplied_inventory is None else corpus_inventory_bytes(
            json.loads(supplied_inventory)
        )
    except (FreezeError, ValueError) as exc:
        raise AnnotationExportError("invalid", "invalid corpus inventory") from exc
    if supplied is not None and supplied != inventory:
        raise AnnotationExportError(
            "provenance", "the documentary inventory differs from the supplied one"
        )

    files: dict[str, bytes] = {}
    entries: list[dict[str, Any]] = []
    total_chunks = 0
    for index, case in enumerate(cases.cases, start=1):
        snapshot = build_evaluation_snapshot(
            db,
            institution_id=institution.id,
            language=case.language,
            reference_date=case.reference_date,
            top_k=snapshot_top_k,
            official_only=case.official_only,
            requester_role=case.requester_role,
        )
        if snapshot.snapshot_id != case.expected_snapshot_id:
            raise AnnotationExportError(
                "provenance", f"case {case.case_id}: the corpus snapshot differs from the fixed one"
            )
        documents = admissible_documents(db, institution.id, case)
        chunks = sum(len(document["chunks"]) for document in documents)
        total_chunks += chunks
        material = {
            "material_version": ANNOTATION_MATERIAL_VERSION,
            "notice": (
                "Contains the full text of the segments admissible for this case; keep it in "
                "the authorized environment."
            ),
            "case": _case_header(case),
            "admissible_corpus": {
                "snapshot_id": snapshot.snapshot_id,
                "corpus_digest": snapshot.corpus_digest,
                "eligibility_policy": RetrievalEligibility.name,
                "conditions": list(RetrievalEligibility.condition_names),
                "document_access_policy": DOCUMENT_ACCESS_POLICY_VERSION,
                "documents": documents,
            },
        }
        names = {"json": f"cases/{index:03d}.json", "markdown": f"cases/{index:03d}.md"}
        files[names["json"]] = _json_bytes(material)
        files[names["markdown"]] = _markdown(material).encode("utf-8")
        entries.append(
            {
                "case_id": case.case_id,
                "expected_snapshot_id": case.expected_snapshot_id,
                "corpus_digest": snapshot.corpus_digest,
                "documents": len(documents),
                "chunks": chunks,
                "files": names,
            }
        )
    files[MANIFEST_FILE] = _json_bytes(
        _manifest(
            cases,
            cases_data=cases_data,
            institution=(institution.code, str(institution.id)),
            inventory=inventory,
            supplied=supplied is not None,
            snapshot_top_k=snapshot_top_k,
            entries=entries,
            files=files,
            exported_at=exported_at,
            export_git=export_git,
        )
    )
    return AnnotationPackage(files=files, cases=len(entries), chunks=total_chunks)


def _manifest(
    cases: EvaluationCaseSet,
    *,
    cases_data: bytes,
    institution: tuple[str, str],
    inventory: bytes,
    supplied: bool,
    snapshot_top_k: int,
    entries: Sequence[Mapping[str, Any]],
    files: Mapping[str, bytes],
    exported_at: datetime,
    export_git: tuple[str | None, bool],
) -> dict[str, Any]:
    from app.evaluation.policy_v1.artifacts import corpus_bytes

    return {
        "material_version": ANNOTATION_MATERIAL_VERSION,
        "exported_at": exported_at.isoformat(),
        "export_git": {"head": export_git[0], "working_tree_clean": export_git[1]},
        "institution": {"code": institution[0], "institution_id": institution[1]},
        "cases_file": {
            "file_sha256": sha256(cases_data),
            "frozen_sha256": sha256(corpus_bytes(json.loads(cases_data))),
            "set_id": cases.set_id,
            "cases": len(cases.cases),
        },
        "corpus_inventory": {
            "frozen_sha256": sha256(inventory),
            "matches_supplied_file": True if supplied else None,
        },
        "admissibility": {
            "eligibility_policy": RetrievalEligibility.name,
            "conditions": list(RetrievalEligibility.condition_names),
            "document_access_policy": DOCUMENT_ACCESS_POLICY_VERSION,
            "snapshot_top_k": snapshot_top_k,
        },
        "read_consistency": "single PostgreSQL transaction, REPEATABLE READ and READ ONLY",
        "cases": list(entries),
        "files": {
            name: {"sha256": sha256(data), "bytes": len(data)}
            for name, data in sorted(files.items())
        },
        "contains": "case requests and the full text of admissible segments",
        "excludes": list(EXCLUDED_CONTENT),
    }
