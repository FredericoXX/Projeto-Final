from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import settings
from app.database.base import Base
from app.models.chunk_embedding import ChunkEmbedding  # noqa: F401
from app.models.conversation import Conversation  # noqa: F401
from app.models.decision_catalog import InstitutionDecisionCatalog  # noqa: F401
from app.models.decision_record import DecisionRecord  # noqa: F401
from app.models.document import Document  # noqa: F401
from app.models.document_chunk import DocumentChunk  # noqa: F401
from app.models.document_version import DocumentVersion  # noqa: F401
from app.models.evidence import (  # noqa: F401
    EvidenceConfiguration,
    Provision,
    ProvisionFragment,
    ProvisionRelation,
    ServiceCatalog,
)
from app.models.institution import Institution  # noqa: F401
from app.models.message import Message  # noqa: F401
from app.models.message_source import MessageSource  # noqa: F401
from app.models.public_access import AccessRefusal, PublicSession  # noqa: F401
from app.models.storage_cleanup_task import StorageCleanupTask  # noqa: F401
from app.models.user import User  # noqa: F401
from app.models.user_external_identity import UserExternalIdentity  # noqa: F401

# Objeto Config do Alembic, que dá acesso aos valores do arquivo .ini em uso.
config = context.config

# Interpreta o arquivo de configuração dos logs do Python.
# Esta linha configura os loggers.
if config.config_file_name is not None:
    # Sem esta opção, uma migração calaria os loggers já criados pela aplicação.
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# Adicione aqui o objeto MetaData do modelo para suportar 'autogenerate'.
# from myapp import mymodel
# target_metadata = mymodel.Base.metadata

# "%" é especial neste ficheiro de configuração e surge em palavras-passe
# codificadas, como "%40". Sem o duplicar, o Alembic falha e mostra o URL.
config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))

target_metadata = Base.metadata

# Outros valores da configuração, definidos conforme as necessidades de env.py,
# podem ser obtidos assim:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
