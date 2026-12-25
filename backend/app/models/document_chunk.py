from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.core.document_structure import CHUNKING_STRATEGIES, STRUCTURE_TYPES
from app.database.base import Base

_STRUCTURE_TYPES_SQL = ", ".join(f"'{value}'" for value in STRUCTURE_TYPES)
_CHUNKING_STRATEGIES_SQL = ", ".join(f"'{value}'" for value in CHUNKING_STRATEGIES)


# Partilhada com os fragmentos das disposições: a pesquisa lexical exige que
# ambas as tabelas indexem o texto da mesma forma.
SEARCH_VECTOR_SQL = (
    "CASE "
    "WHEN lower(split_part(language, '-', 1)) = 'pt' "
    "THEN to_tsvector('portuguese'::regconfig, normalized_content) "
    "WHEN lower(split_part(language, '-', 1)) = 'en' "
    "THEN to_tsvector('english'::regconfig, normalized_content) "
    "ELSE to_tsvector('simple'::regconfig, normalized_content) "
    "END"
)


class DocumentChunk(Base):
    """Segmento (chunk) do texto extraído de uma versão de documento.

    Estrutura interna que prepara os documentos para futuras estratégias
    de recuperação de informação (a decidir após a revisão da literatura);
    nesta fase existe apenas uma baseline lexical substituível; não há
    embeddings, pesquisa semântica/híbrida nem endpoints públicos de
    chunks. Cada versão mantém o seu próprio conjunto de chunks, que é
    substituído por inteiro no reprocessamento.
    """

    __tablename__ = "document_chunks"
    __table_args__ = (
        # Um índice de chunk é único dentro da versão: o reprocessamento
        # substitui o conjunto inteiro, nunca acrescenta duplicados.
        UniqueConstraint(
            "document_version_id",
            "chunk_index",
            name="uq_document_chunks_document_version_id_chunk_index",
        ),
        # Suporta a FK composta de message_sources e torna impossível
        # associar uma citação a uma combinação inconsistente de chunk,
        # versão, documento e instituição.
        UniqueConstraint(
            "id",
            "document_version_id",
            "document_id",
            "institution_id",
            name="uq_document_chunks_id_version_document_institution",
        ),
        # O chunk pertence obrigatoriamente à versão indicada, ao documento
        # dessa versão e à mesma instituição — o PostgreSQL rejeita qualquer
        # combinação cruzada, sem depender das verificações do service.
        ForeignKeyConstraint(
            ["document_version_id", "document_id", "institution_id"],
            [
                "document_versions.id",
                "document_versions.document_id",
                "document_versions.institution_id",
            ],
            name="fk_document_chunks_version_document_institution",
        ),
        CheckConstraint(
            "chunk_index >= 0",
            name="ck_document_chunks_chunk_index_non_negative",
        ),
        CheckConstraint(
            "start_char >= 0",
            name="ck_document_chunks_start_char_non_negative",
        ),
        CheckConstraint(
            "end_char > start_char",
            name="ck_document_chunks_end_char_after_start_char",
        ),
        CheckConstraint(
            "btrim(content) <> ''",
            name="ck_document_chunks_content_not_blank",
        ),
        CheckConstraint(
            "btrim(normalized_content) <> ''",
            name="ck_document_chunks_normalized_content_not_blank",
        ),
        CheckConstraint(
            "page_number IS NULL OR page_number > 0",
            name="ck_document_chunks_page_number_positive",
        ),
        CheckConstraint(
            f"structure_type IS NULL OR structure_type IN ({_STRUCTURE_TYPES_SQL})",
            name="ck_document_chunks_structure_type_allowed",
        ),
        CheckConstraint(
            "chunking_strategy IS NULL OR "
            f"chunking_strategy IN ({_CHUNKING_STRATEGIES_SQL})",
            name="ck_document_chunks_chunking_strategy_allowed",
        ),
        # Consultas de retrieval por instituição e idioma.
        Index(
            "ix_document_chunks_institution_id_language",
            "institution_id",
            "language",
        ),
        Index(
            "ix_document_chunks_search_vector",
            "search_vector",
            postgresql_using="gin",
        ),
        # O par (document_version_id, chunk_index) já é indexado pela UNIQUE
        # constraint acima; não é criado um índice adicional duplicado.
    )

    id: Mapped[UUID] = mapped_column(
        primary_key=True,
        default=uuid4,
    )

    # Duplicado de propósito a partir da versão: sustenta o isolamento e as
    # consultas por instituição sem join com "document_versions".
    institution_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "institutions.id",
            name="fk_document_chunks_institution_id_institutions",
        ),
        nullable=False,
        index=True,
    )

    # A referência real à versão/documento é a foreign key composta
    # (document_version_id, document_id, institution_id) em __table_args__.
    document_id: Mapped[UUID] = mapped_column(
        nullable=False,
        index=True,
    )

    document_version_id: Mapped[UUID] = mapped_column(
        nullable=False,
        index=True,
    )

    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)

    # Texto original do chunk, tal como aparece no extracted_text da versão
    # (content == extracted_text[start_char:end_char]).
    content: Mapped[str] = mapped_column(Text, nullable=False)

    # Forma normalizada e determinística do content (ver
    # app.core.text_normalization), usada pela pesquisa lexical.
    normalized_content: Mapped[str] = mapped_column(Text, nullable=False)

    # Baseline lexical: o PostgreSQL mantém este vetor automaticamente.
    # A configuração é escolhida pela subtag primária do idioma do chunk
    # (portuguese/english/simple), para que o stemming linguístico melhore
    # a recuperação. A expressão é idêntica à da migração
    # e7b1c9d4a2f0; o nome da configuração é sempre um literal fixo, nunca
    # input do utilizador. Ver app.retrieval.fts_config.
    search_vector: Mapped[str | None] = mapped_column(
        TSVECTOR,
        Computed(SEARCH_VECTOR_SQL, persisted=True),
        nullable=True,
    )

    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)

    start_char: Mapped[int] = mapped_column(Integer, nullable=False)

    end_char: Mapped[int] = mapped_column(Integer, nullable=False)

    # Metadados estruturais anuláveis: chunks históricos anteriores à
    # segmentação structured_v1 permanecem NULL, sem backfill.
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)

    section_title: Mapped[str | None] = mapped_column(Text, nullable=True)

    structure_type: Mapped[str | None] = mapped_column(String(32), nullable=True)

    chunking_strategy: Mapped[str | None] = mapped_column(String(32), nullable=True)

    # Idioma herdado do documento no momento da segmentação.
    language: Mapped[str] = mapped_column(String(8), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
