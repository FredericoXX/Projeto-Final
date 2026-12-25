import math
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

PROJECT_ROOT = Path(__file__).resolve().parents[3]

# Fornecedores aceites para a integração institucional (pedidos académicos).
INSTITUTIONAL_PROVIDER_DISABLED = "disabled"
INSTITUTIONAL_PROVIDER_MOCK = "mock"
INSTITUTIONAL_PROVIDERS = frozenset({INSTITUTIONAL_PROVIDER_DISABLED, INSTITUTIONAL_PROVIDER_MOCK})
# Ambientes em que o adaptador simulado pode ser ativado. Fora deles, uma
# instalação nunca apresenta dados sintéticos como se fossem institucionais.
MOCK_PROVIDER_ENVIRONMENTS = frozenset({"development", "test"})

# Ambientes em que são aceites os segredos de exemplo, que são públicos. Em
# qualquer outro valor de ENVIRONMENT a aplicação recusa arrancar com eles.
EXAMPLE_SECRET_ENVIRONMENTS = frozenset({"development", "test"})
# Valores publicados no repositório, incluindo os de versões anteriores do
# .env.example, que podem continuar em ficheiros .env já criados.
EXAMPLE_JWT_SECRET_KEYS = frozenset({"change_me_dev_secret_with_at_least_32_characters"})
EXAMPLE_BOOTSTRAP_TOKENS = frozenset({"change_me_dev_bootstrap_token"})
EXAMPLE_DATABASE_PASSWORDS = frozenset({"change_me"})
JWT_SECRET_KEY_MIN_LENGTH = 32

# Modos da política de decisão v1.7. "disabled" mantém apenas o B0.
DECISION_POLICY_DISABLED = "disabled"
DECISION_POLICY_EXPERIMENTAL = "experimental"
DECISION_POLICY_MODES = frozenset({DECISION_POLICY_DISABLED, DECISION_POLICY_EXPERIMENTAL})


class Settings(BaseSettings):
    app_name: str = "Agentic Institutional Assistant"
    environment: str = "development"
    database_url: str
    test_database_url: str | None = None

    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    # Segredo exclusivo de inicialização que protege a criação de instituições,
    # register-initial-admin e PATCH
    # /api/v1/bootstrap/institutions/{id}/status até existir um papel
    # platform_admin real. None (o padrão) desativa as operações em vez de as
    # deixar abertas; um token ausente falha de forma segura em qualquer ambiente.
    bootstrap_token: str | None = None

    # Raiz do armazenamento local. Um valor relativo é resolvido a partir da
    # raiz do repositório, mantendo o padrão dentro da diretoria storage/,
    # ignorada pelo Git.
    document_storage_path: str = "storage/documents"
    document_max_file_size_mb: int = 20

    # Segmentação do texto extraído em chunks, atualmente usada pela
    # baseline lexical e mantida neutra para permitir outras estratégias.
    document_chunk_size_chars: int = 1200
    document_chunk_overlap_chars: int = 150

    # Limiar mínimo de relevância lexical composta (ver
    # app.retrieval.reranking). Aplica-se **depois** da elegibilidade e a
    # todos os candidatos elegíveis, incluindo o melhor: não substitui o
    # gate de cobertura (app.retrieval.eligibility), apenas remove
    # candidatos já elegíveis cuja relevância composta é residual. Os pesos
    # do ranking não são configuráveis — são constantes versionadas no
    # módulo; só este limiar operacional é ajustável. O score composto está
    # em [0, 1]; 0.0 desativa o piso sem afetar a elegibilidade.
    retrieval_min_relevance_score: float = 0.05

    # OCR local (Tesseract) para páginas de PDF sem texto pesquisável.
    # O comando vazio usa a resolução normal do PATH do sistema; a
    # ausência do executável nunca impede o arranque nem o processamento
    # de documentos que não precisam de OCR — só falha, de forma
    # controlada, o processamento que exigir OCR.
    document_ocr_enabled: bool = True
    document_ocr_command: str | None = None
    document_ocr_languages: str = "por+eng"
    document_ocr_dpi: int = 300
    document_ocr_timeout_seconds: int = 60
    document_ocr_min_native_chars: int = 40
    document_ocr_min_confidence: int = 60
    document_ocr_max_pages: int = 200
    document_ocr_max_pixels_per_page: int = 25_000_000

    # Geração experimental de respostas fundamentadas. Nomes neutros: o
    # provider é substituível e a abordagem não é uma decisão definitiva.
    answer_generator_provider: str = "openai"
    answering_default_top_k: int = 5
    answering_max_top_k: int = 10
    answering_max_context_chars: int = 12000
    answering_max_answer_chars: int = 4000

    # Embeddings experimentais (D4.8). Nenhuma rota os usa: servem a
    # indexação e a avaliação offline do retrieval denso, que não é a
    # estratégia de produção. Provider separado do de answering porque são
    # decisões independentes, ainda que hoje coincidam.
    embedding_provider: str = "openai"

    # Configuração específica do adapter OpenAI. A ausência da chave não
    # impede a aplicação de arrancar: só o endpoint de answering falha
    # (503) quando tenta usar o provider. Nunca escrever a chave em logs
    # nem devolvê-la em respostas.
    openai_api_key: str | None = None
    openai_model: str | None = None
    # Modelo de embeddings, distinto do modelo de geração: são capacidades
    # diferentes do mesmo fornecedor e mudam por razões diferentes.
    openai_embedding_model: str | None = None
    openai_timeout_seconds: int = 30

    # Acesso público: UUID da única instituição servida sem conta. Vazio, inválido
    # ou de uma instituição inativa, desativa o acesso público (503).
    public_institution_id: str | None = None
    public_session_minutes: int = Field(default=30, ge=1, le=1440)

    # Integração institucional preparatória (pedidos académicos do próprio
    # aluno). Desativada por omissão: a aplicação arranca sem API externa e
    # sem credenciais. "mock" ativa o adaptador simulado, com dados
    # sintéticos fixos, e só é aceite em ENVIRONMENT=development ou test.
    # Não existe ainda adaptador real: o protocolo institucional não foi
    # fornecido.
    institutional_data_provider: str = INSTITUTIONAL_PROVIDER_DISABLED

    # Política de decisão v1.7 — extensão EXPERIMENTAL, desativada por
    # omissão. Com "disabled", os endpoints da política respondem 503 e o
    # fluxo B0 (/ask) é o único disponível; nada no B0 depende destes valores.
    decision_policy_mode: str = DECISION_POLICY_DISABLED
    # Estimador das dimensões D1–D5. Neutro quanto ao fornecedor; o modelo
    # cai para OPENAI_MODEL quando não é indicado.
    decision_estimator_provider: str = "openai"
    decision_estimator_model: str | None = None
    decision_estimator_timeout_seconds: int = 30
    # Tentativas fixas por chamada ao estimador (1 = sem repetição).
    decision_estimator_max_attempts: int = 1
    # Recuperação da política: top_k por leitura, com o mesmo teto do B0.
    decision_retrieval_top_k: int = 5

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        # Um erro de validação nunca mostra os valores recebidos: a
        # configuração contém segredos.
        hide_input_in_errors=True,
    )

    @model_validator(mode="after")
    def check_secret_configuration(self) -> "Settings":
        # As mensagens indicam a variável, nunca o valor.
        if not self.jwt_secret_key.strip():
            msg = "JWT_SECRET_KEY must not be empty"
            raise ValueError(msg)
        if self.environment in EXAMPLE_SECRET_ENVIRONMENTS:
            return self
        if self.jwt_secret_key.strip() in EXAMPLE_JWT_SECRET_KEYS:
            msg = "JWT_SECRET_KEY must not use the example value outside development or test"
            raise ValueError(msg)
        if len(self.jwt_secret_key.strip()) < JWT_SECRET_KEY_MIN_LENGTH:
            msg = (
                f"JWT_SECRET_KEY must have at least {JWT_SECRET_KEY_MIN_LENGTH} characters "
                "outside development or test"
            )
            raise ValueError(msg)
        if (self.bootstrap_token or "").strip() in EXAMPLE_BOOTSTRAP_TOKENS:
            msg = "BOOTSTRAP_TOKEN must not use the example value outside development or test"
            raise ValueError(msg)
        try:
            database_password = make_url(self.database_url).password
        except (ArgumentError, ValueError):
            # O erro original pode incluir parte do URL, com a palavra-passe.
            msg = "DATABASE_URL must be a valid database URL"
            raise ValueError(msg) from None
        if database_password in EXAMPLE_DATABASE_PASSWORDS:
            msg = "DATABASE_URL must not use the example password outside development or test"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def check_chunking_configuration(self) -> "Settings":
        if self.document_chunk_size_chars <= 0:
            msg = "DOCUMENT_CHUNK_SIZE_CHARS must be greater than zero"
            raise ValueError(msg)
        if self.document_chunk_overlap_chars < 0:
            msg = "DOCUMENT_CHUNK_OVERLAP_CHARS must not be negative"
            raise ValueError(msg)
        if self.document_chunk_overlap_chars >= self.document_chunk_size_chars:
            msg = "DOCUMENT_CHUNK_OVERLAP_CHARS must be smaller than DOCUMENT_CHUNK_SIZE_CHARS"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def check_retrieval_configuration(self) -> "Settings":
        score = self.retrieval_min_relevance_score
        # O score composto é finito e vive em [0, 1]; o limiar tem de o
        # respeitar para ser comparável. isfinite rejeita NaN e ±infinito.
        if not math.isfinite(score):
            msg = "RETRIEVAL_MIN_RELEVANCE_SCORE must be a finite number"
            raise ValueError(msg)
        if not (0.0 <= score <= 1.0):
            msg = "RETRIEVAL_MIN_RELEVANCE_SCORE must be between 0 and 1"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def check_ocr_configuration(self) -> "Settings":
        if not (72 <= self.document_ocr_dpi <= 600):
            msg = "DOCUMENT_OCR_DPI must be between 72 and 600"
            raise ValueError(msg)
        if self.document_ocr_timeout_seconds <= 0:
            msg = "DOCUMENT_OCR_TIMEOUT_SECONDS must be greater than zero"
            raise ValueError(msg)
        if self.document_ocr_min_native_chars < 0:
            msg = "DOCUMENT_OCR_MIN_NATIVE_CHARS must not be negative"
            raise ValueError(msg)
        if not (0 <= self.document_ocr_min_confidence <= 100):
            msg = "DOCUMENT_OCR_MIN_CONFIDENCE must be between 0 and 100"
            raise ValueError(msg)
        if self.document_ocr_max_pages <= 0:
            msg = "DOCUMENT_OCR_MAX_PAGES must be greater than zero"
            raise ValueError(msg)
        if self.document_ocr_max_pixels_per_page < 1_000_000:
            msg = "DOCUMENT_OCR_MAX_PIXELS_PER_PAGE must be at least 1000000"
            raise ValueError(msg)
        if not self.document_ocr_languages.strip():
            msg = "DOCUMENT_OCR_LANGUAGES must not be empty"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def check_answering_configuration(self) -> "Settings":
        if self.answering_default_top_k <= 0:
            msg = "ANSWERING_DEFAULT_TOP_K must be greater than zero"
            raise ValueError(msg)
        if self.answering_max_top_k <= 0:
            msg = "ANSWERING_MAX_TOP_K must be greater than zero"
            raise ValueError(msg)
        if self.answering_default_top_k > self.answering_max_top_k:
            msg = "ANSWERING_DEFAULT_TOP_K must not be greater than ANSWERING_MAX_TOP_K"
            raise ValueError(msg)
        if self.answering_max_context_chars <= 0:
            msg = "ANSWERING_MAX_CONTEXT_CHARS must be greater than zero"
            raise ValueError(msg)
        if self.answering_max_answer_chars <= 0:
            msg = "ANSWERING_MAX_ANSWER_CHARS must be greater than zero"
            raise ValueError(msg)
        if self.openai_timeout_seconds <= 0:
            msg = "OPENAI_TIMEOUT_SECONDS must be greater than zero"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def check_institutional_integration_configuration(self) -> "Settings":
        if self.institutional_data_provider not in INSTITUTIONAL_PROVIDERS:
            msg = "INSTITUTIONAL_DATA_PROVIDER must be one of: " + ", ".join(
                sorted(INSTITUTIONAL_PROVIDERS)
            )
            raise ValueError(msg)
        if (
            self.institutional_data_provider == INSTITUTIONAL_PROVIDER_MOCK
            and self.environment not in MOCK_PROVIDER_ENVIRONMENTS
        ):
            msg = (
                "INSTITUTIONAL_DATA_PROVIDER=mock is only allowed when ENVIRONMENT is "
                "development or test"
            )
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def check_decision_policy_configuration(self) -> "Settings":
        if self.decision_policy_mode not in DECISION_POLICY_MODES:
            msg = "DECISION_POLICY_MODE must be one of: " + ", ".join(
                sorted(DECISION_POLICY_MODES)
            )
            raise ValueError(msg)
        if not 1 <= self.decision_estimator_max_attempts <= 3:
            msg = "DECISION_ESTIMATOR_MAX_ATTEMPTS must be between 1 and 3"
            raise ValueError(msg)
        if self.decision_estimator_timeout_seconds <= 0:
            msg = "DECISION_ESTIMATOR_TIMEOUT_SECONDS must be greater than zero"
            raise ValueError(msg)
        if not 1 <= self.decision_retrieval_top_k <= self.answering_max_top_k:
            msg = "DECISION_RETRIEVAL_TOP_K must be between 1 and ANSWERING_MAX_TOP_K"
            raise ValueError(msg)
        return self

    @property
    def decision_policy_enabled(self) -> bool:
        return self.decision_policy_mode == DECISION_POLICY_EXPERIMENTAL

    @property
    def resolved_document_storage_path(self) -> Path:
        path = Path(self.document_storage_path)
        return path if path.is_absolute() else PROJECT_ROOT / path

    @property
    def document_max_file_size_bytes(self) -> int:
        return self.document_max_file_size_mb * 1024 * 1024

    @property
    def resolved_test_database_url(self) -> str:
        """The database URL tests should run against.

        Falls back to `database_url` with the database name suffixed by
        `_test`, so a dedicated `TEST_DATABASE_URL` is optional locally
        but tests never touch the same database as the dev server.
        """
        if self.test_database_url:
            return self.test_database_url
        base, _, db_name = self.database_url.rpartition("/")
        return f"{base}/{db_name}_test"


# pydantic-settings preenche os campos obrigatórios (database_url, jwt_secret_key)
# a partir do ambiente/.env em runtime; o mypy vê apenas o __init__ gerado por
# BaseSettings e não consegue verificar isso, marcando-os como ausentes.
settings = Settings()  # type: ignore[call-arg]
