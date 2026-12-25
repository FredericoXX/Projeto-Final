"""Contratos do acesso público."""

from datetime import datetime

from pydantic import BaseModel


class PublicSessionRead(BaseModel):
    # O código só é devolvido aqui. A base de dados guarda apenas o seu resumo.
    token: str
    expires_at: datetime
