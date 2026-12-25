"""Segredos de exemplo e chave JWT na configuração.

Os valores publicados no repositório são públicos: fora de ``development`` e
``test``, a aplicação recusa arrancar com eles, e o erro nunca mostra o valor
recebido. Sem rede e sem base de dados: a validação de Settings, sem ler o ``.env``
local, e o carregamento da configuração pelo Alembic.
"""

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.engine import make_url

from app.api.dependencies import bootstrap
from app.core.config import PROJECT_ROOT, Settings
from app.core.exceptions import AuthenticationError

EXAMPLE_JWT = "change_me_dev_secret_with_at_least_32_characters"
EXAMPLE_BOOTSTRAP = "change_me_dev_bootstrap_token"
EXAMPLE_URL = "postgresql+psycopg://assistant_user:change_me@localhost:5433/db"

SAFE = {
    "database_url": "postgresql+psycopg://user:fictitious-password@localhost:5432/db",
    "jwt_secret_key": "fictitious-key-with-more-than-32-characters",
    "bootstrap_token": "fictitious-bootstrap-token",
}
EXAMPLES = {
    "database_url": EXAMPLE_URL,
    "jwt_secret_key": EXAMPLE_JWT,
    "bootstrap_token": EXAMPLE_BOOTSTRAP,
}


def _settings(environment: str, **overrides: Any) -> Settings:
    values: dict[str, Any] = {**SAFE, **overrides, "environment": environment}
    return Settings(_env_file=None, **values)  # type: ignore[call-arg]


@pytest.mark.parametrize("environment", ["production", "staging", "Development", ""])
@pytest.mark.parametrize(
    ("field", "secret", "variable"),
    [
        ("jwt_secret_key", EXAMPLE_JWT, "JWT_SECRET_KEY"),
        ("jwt_secret_key", f" {EXAMPLE_JWT} ", "JWT_SECRET_KEY"),
        ("bootstrap_token", EXAMPLE_BOOTSTRAP, "BOOTSTRAP_TOKEN"),
        ("database_url", EXAMPLE_URL, "DATABASE_URL"),
    ],
)
def test_example_secrets_are_rejected_outside_development_and_test(
    environment: str, field: str, secret: str, variable: str
) -> None:
    with pytest.raises(ValueError, match=variable) as error:
        _settings(environment, **{field: secret})
    assert secret.strip() not in str(error.value)
    assert "change_me" not in str(error.value)


@pytest.mark.parametrize("environment", ["development", "test"])
def test_example_secrets_are_still_accepted_in_development_and_test(environment: str) -> None:
    assert _settings(environment, **EXAMPLES).jwt_secret_key == EXAMPLE_JWT


@pytest.mark.parametrize("environment", ["development", "test", "production"])
@pytest.mark.parametrize("key", ["", "   "])
def test_an_empty_jwt_key_is_always_rejected(environment: str, key: str) -> None:
    with pytest.raises(ValueError, match="JWT_SECRET_KEY must not be empty"):
        _settings(environment, jwt_secret_key=key)


def test_a_short_jwt_key_is_rejected_only_outside_development_and_test() -> None:
    with pytest.raises(ValueError, match="at least 32 characters") as error:
        _settings("production", jwt_secret_key="k" * 31)
    assert "k" * 31 not in str(error.value)
    assert _settings("production", jwt_secret_key="k" * 32).environment == "production"
    assert _settings("development", jwt_secret_key="k" * 31).environment == "development"


@pytest.mark.parametrize("token", [None, ""])
def test_production_starts_with_own_secrets_and_without_a_bootstrap_token(
    token: str | None,
) -> None:
    assert not _settings("production", bootstrap_token=token).bootstrap_token


def test_an_invalid_database_url_is_not_echoed() -> None:
    with pytest.raises(ValueError, match="DATABASE_URL must be a valid") as error:
        _settings("production", database_url="fictitious-secret-without-scheme")
    assert "fictitious-secret" not in str(error.value)


def test_an_unencoded_password_is_not_echoed() -> None:
    """Com ``@`` e ``:`` por codificar, o SQLAlchemy lê parte da palavra-passe como
    porta e lança ``ValueError`` com esse texto, em vez de ``ArgumentError``."""
    with pytest.raises(ValueError, match="DATABASE_URL must be a valid") as error:
        _settings(
            "production",
            database_url="postgresql+psycopg://user:a@b:fictitious-secret@127.0.0.1:5433/db",
        )
    assert "fictitious-secret" not in str(error.value)


def test_alembic_accepts_an_encoded_password_and_does_not_show_it() -> None:
    """O Alembic lê a configuração com interpolação, em que ``%`` é especial. O modo
    offline carrega ``env.py`` sem abrir uma ligação."""
    url = "postgresql+psycopg://user:fictitious%40secret@127.0.0.1:5433/db"
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head:head", "--sql"],
        cwd=Path(PROJECT_ROOT) / "backend",
        env={**os.environ, "DATABASE_URL": url},
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    assert "fictitious%40secret" not in result.stdout + result.stderr
    assert result.returncode == 0


def test_no_validation_error_shows_the_received_secrets() -> None:
    with pytest.raises(ValueError) as error:
        _settings("development", retrieval_min_relevance_score=2.0)
    assert SAFE["jwt_secret_key"] not in str(error.value)
    assert SAFE["bootstrap_token"] not in str(error.value)


def _env_example() -> str:
    return (Path(PROJECT_ROOT) / ".env.example").read_text(encoding="utf-8")


def test_an_unfilled_copy_of_the_example_file_does_not_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = _env_example()
    for name in re.findall(r"^([A-Z_]+)=", content, flags=re.MULTILINE):
        monkeypatch.delenv(name, raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match="JWT_SECRET_KEY must not be empty"):
        Settings(_env_file=env_file)  # type: ignore[call-arg]

    filled = content.replace("JWT_SECRET_KEY=\n", "JWT_SECRET_KEY=fictitious-key\n")
    env_file.write_text(filled, encoding="utf-8")
    assert not Settings(_env_file=env_file).bootstrap_token  # type: ignore[call-arg]


def test_the_example_urls_use_the_address_published_by_compose() -> None:
    """Em Windows, ``localhost`` pode resolver primeiro para ``::1``, onde a porta
    não está publicada: cada ligação esperaria cerca de dois minutos."""
    compose = (Path(PROJECT_ROOT) / "docker-compose.yml").read_text(encoding="utf-8")
    ports = re.findall(r'^\s+- "(.*):5432"$', compose, flags=re.MULTILINE)
    urls = re.findall(r"^(?:TEST_)?DATABASE_URL=(.+)$", _env_example(), flags=re.MULTILINE)

    assert ports == ["127.0.0.1:${POSTGRES_HOST_PORT}"]
    assert [make_url(url).host for url in urls] == ["127.0.0.1", "127.0.0.1"]


@pytest.mark.parametrize(
    ("configured", "received"),
    [
        (None, None),
        (None, ""),
        ("", ""),
        ("fictitious", None),
        ("fictitious", ""),
        ("fictitious", "Fictitious"),
        ("fictitious", "não-ascii"),
    ],
)
def test_bootstrap_fails_closed(
    monkeypatch: pytest.MonkeyPatch, configured: str | None, received: str | None
) -> None:
    monkeypatch.setattr(bootstrap.settings, "bootstrap_token", configured)
    with pytest.raises(AuthenticationError):
        bootstrap.require_bootstrap_token(received)


def test_bootstrap_accepts_the_configured_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bootstrap.settings, "bootstrap_token", "fictitious-ção")
    bootstrap.require_bootstrap_token("fictitious-ção")
