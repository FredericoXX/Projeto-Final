"""Pesquisa lexical sobre os fragmentos de uma configuração publicada.

Reutiliza por inteiro o plano, as quotas, a elegibilidade e a ordenação de
:class:`PostgresLexicalRetriever`. Muda apenas a origem dos candidatos. A
autorização é decidida antes: a consulta só percorre as disposições recebidas.
"""

from collections.abc import Collection, Mapping
from uuid import UUID

from sqlalchemy import Select, func, literal, null, or_, select
from sqlalchemy.sql.elements import ColumnElement

from app.models.evidence import Provision, ProvisionFragment
from app.retrieval.base import RetrievalContext
from app.retrieval.lexical import PostgresLexicalRetriever, content_vector, fts_match_columns


class ProvisionLexicalRetriever(PostgresLexicalRetriever):
    def __init__(self, configuration_id: UUID, provision_ids: Collection[UUID]) -> None:
        self._configuration_id = configuration_id
        self._provision_ids = provision_ids

    def _build_statement(
        self,
        ts_query,
        context: RetrievalContext,
        quota: int,
        official_only: bool,
        *,
        fts_probe_terms: tuple[str, ...] = (),
        accented_ts_query=None,
        accent_map: Mapping[str, str] | None = None,
    ) -> Select:
        """As datas não filtram: a vigência de cada disposição é avaliada depois."""
        source = ProvisionFragment
        match: ColumnElement[bool] = source.search_vector.op("@@")(ts_query)
        rank = func.ts_rank_cd(source.search_vector, ts_query)
        if accented_ts_query is not None:
            accented = content_vector(context.language, source)
            match = or_(match, accented.op("@@")(accented_ts_query))
            rank = func.greatest(rank, func.ts_rank_cd(accented, accented_ts_query))
        score = rank.label("score")
        return (
            select(
                source.id.label("chunk_id"),
                Provision.document_id,
                Provision.version_id.label("document_version_id"),
                source.title.label("document_title"),
                source.position.label("chunk_index"),
                source.content,
                source.normalized_content,
                score,
                source.language,
                literal(True).label("official_source"),
                null().label("source_url"),
                null().label("valid_from"),
                null().label("valid_until"),
                null().label("page_number"),
                source.locator.label("section_title"),
                null().label("structure_type"),
                null().label("chunking_strategy"),
                *fts_match_columns(fts_probe_terms, context.language, accent_map, source),
            )
            .join(Provision, Provision.id == source.provision_id)
            .where(
                source.institution_id == context.institution_id,
                Provision.institution_id == context.institution_id,
                source.configuration_id == self._configuration_id,
                source.provision_id.in_(self._provision_ids),
                source.language == context.language,
                match,
            )
            .order_by(score.desc(), source.position)
            .limit(quota)
        )
