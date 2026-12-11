"""Base de testes separada: dados de exemplo só entram com AMBIENTE_TESTE=true."""

import pytest
from django.core.management import CommandError, call_command

from pedidos.models import PedidoCompra


@pytest.mark.django_db
def test_exemplo_recusado_na_base_real(settings, perfis):
    settings.DEBUG, settings.AMBIENTE_TESTE = True, False
    with pytest.raises(CommandError, match="base de TESTES"):
        call_command("carregar_exemplo", pedidos=2)
    assert not PedidoCompra.objects.exists()


@pytest.mark.django_db
def test_exemplo_na_base_de_testes(settings, perfis, api):
    settings.DEBUG, settings.AMBIENTE_TESTE = True, True
    call_command("carregar_exemplo", pedidos=3)
    assert PedidoCompra.objects.filter(exemplo=True).count() == 3
    assert api.get("/api/auth/csrf/").data["ambienteTeste"] is True
