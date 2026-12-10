from unittest import mock

import pytest
from django.test import override_settings

from core.models import Auditoria

TOKEN_OK = {
    "sub": "123", "email": "joao@empresa.com.br", "email_verified": True,
    "hd": "empresa.com.br", "given_name": "João", "family_name": "Silva", "picture": "",
}

CONF = dict(GOOGLE_CLIENT_ID="cid.apps.googleusercontent.com", GOOGLE_ALLOWED_DOMAINS=["empresa.com.br"])


def _login(api, dados):
    with mock.patch("contas.google._verificar_token", return_value=dados):
        return api.post("/api/auth/google/", {"credential": "x"}, format="json")


@pytest.mark.django_db
@override_settings(**CONF)
def test_login_google_ok_cria_sessao_e_auditoria(api, comprador):
    r = _login(api, TOKEN_OK)
    assert r.status_code == 200, r.data
    assert r.data["perfil"] == "comprador"
    assert "followup.criar" in r.data["permissoes"]
    assert api.get("/api/auth/eu/").status_code == 200
    assert Auditoria.objects.filter(acao="LOGIN", registro_id=str(comprador.pk)).exists()
    comprador.refresh_from_db()
    assert comprador.google_sub == "123"


@pytest.mark.django_db
@override_settings(**CONF)
def test_login_recusa_outro_dominio(api, comprador):
    r = _login(api, {**TOKEN_OK, "email": "joao@gmail.com", "hd": None})
    assert r.status_code == 403
    assert Auditoria.objects.filter(acao="LOGIN_NEGADO").exists()


@pytest.mark.django_db
@override_settings(**CONF)
def test_login_recusa_email_nao_cadastrado(api, db):
    r = _login(api, TOKEN_OK)
    assert r.status_code == 403
    assert "coordenador" in r.data["detail"]


@pytest.mark.django_db
@override_settings(**CONF)
def test_login_recusa_usuario_inativo(api, comprador):
    comprador.is_active = False
    comprador.save()
    assert _login(api, TOKEN_OK).status_code == 403


@pytest.mark.django_db
@override_settings(**CONF)
def test_login_recusa_email_nao_verificado(api, comprador):
    assert _login(api, {**TOKEN_OK, "email_verified": False}).status_code == 403


@pytest.mark.django_db
@override_settings(**CONF)
def test_login_recusa_conta_google_diferente(api, comprador):
    assert _login(api, TOKEN_OK).status_code == 200
    api.logout()
    assert _login(api, {**TOKEN_OK, "sub": "outra"}).status_code == 403


@pytest.mark.django_db
@override_settings(DEBUG=False, LOGIN_DESENVOLVIMENTO=True)
def test_login_desenvolvimento_desligado_em_producao(api, comprador):
    r = api.post("/api/auth/dev-login/", {"email": comprador.email}, format="json")
    assert r.status_code == 404
