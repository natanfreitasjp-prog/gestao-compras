import pytest
from rest_framework.test import APIClient

from contas.models import Perfil, Usuario


@pytest.fixture
def perfis(db):
    return {p.codigo: p for p in Perfil.objects.all()}


@pytest.fixture
def criar_usuario(perfis):
    def _criar(email, perfil="comprador", **kw):
        return Usuario.objects.create(email=email, perfil=perfis[perfil], **kw)

    return _criar


@pytest.fixture
def coordenador(criar_usuario):
    return criar_usuario("coord@empresa.com.br", "coordenador", first_name="Coord")


@pytest.fixture
def comprador(criar_usuario):
    return criar_usuario("joao@empresa.com.br", "comprador", first_name="João")


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def api_como(api):
    def _como(usuario):
        api.force_authenticate(usuario)
        return api

    return _como
