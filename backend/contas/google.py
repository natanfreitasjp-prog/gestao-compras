"""Validação do login com Google (Google Identity Services).

O front-end recebe do Google um ID token (JWT) e o envia para a API. Aqui o
token é verificado com as chaves públicas do Google, e só passam e-mails
verificados de um domínio do Workspace autorizado (GOOGLE_ALLOWED_DOMAINS).
"""

from dataclasses import dataclass

from django.conf import settings
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token


class LoginGoogleInvalido(Exception):
    pass


@dataclass
class IdentidadeGoogle:
    sub: str
    email: str
    nome: str
    sobrenome: str
    foto: str
    dominio: str


def _verificar_token(credential: str) -> dict:
    return id_token.verify_oauth2_token(
        credential, google_requests.Request(), settings.GOOGLE_CLIENT_ID
    )


def validar_credencial(credential: str) -> IdentidadeGoogle:
    if not settings.GOOGLE_CLIENT_ID:
        raise LoginGoogleInvalido("GOOGLE_CLIENT_ID não configurado.")
    try:
        dados = _verificar_token(credential)
    except ValueError as e:
        raise LoginGoogleInvalido("Token do Google inválido ou expirado.") from e

    email = (dados.get("email") or "").lower()
    if not email or not dados.get("email_verified"):
        raise LoginGoogleInvalido("E-mail do Google não verificado.")

    dominio = dados.get("hd") or ""
    permitidos = [d.lower() for d in settings.GOOGLE_ALLOWED_DOMAINS]
    if not permitidos:
        raise LoginGoogleInvalido("Nenhum domínio autorizado configurado (GOOGLE_ALLOWED_DOMAINS).")
    if dominio.lower() not in permitidos or not email.endswith("@" + dominio.lower()):
        raise LoginGoogleInvalido("Use a conta Google da empresa para entrar.")

    return IdentidadeGoogle(
        sub=dados["sub"],
        email=email,
        nome=dados.get("given_name", ""),
        sobrenome=dados.get("family_name", ""),
        foto=dados.get("picture", ""),
        dominio=dominio,
    )
