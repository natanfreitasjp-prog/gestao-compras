from datetime import timedelta

import pytest
from django.utils import timezone

from pedidos.models import PedidoCompra
from core.models import Auditoria


@pytest.fixture
def pedidos(comprador, criar_usuario):
    outro = criar_usuario("maria@empresa.com.br")
    hoje = timezone.localdate()
    a = PedidoCompra.objects.create(codigo_sankhya="1", numero="A1", comprador=comprador, status_aprovacao="APROVADO",
                                    data_prevista_erp=hoje - timedelta(days=5))
    b = PedidoCompra.objects.create(codigo_sankhya="2", numero="B2", comprador=outro, status_aprovacao="AGUARDANDO",
                                    data_prevista_erp=hoje + timedelta(days=2))
    c = PedidoCompra.objects.create(codigo_sankhya="3", numero="C3", comprador=outro, status_aprovacao="APROVADO",
                                    status_entrega="ENTREGUE", status_nf="NAO_LANCADA", data_prevista_erp=hoje - timedelta(days=9))
    return a, b, c


@pytest.mark.django_db
def test_filtros_de_situacao(api_como, comprador, pedidos):
    api = api_como(comprador)
    numeros = lambda q: sorted(p["numero"] for p in api.get("/api/pedidos/", q).data["results"])  # noqa: E731
    assert numeros({"situacao": "atrasados"}) == ["A1"]  # C3 já entregue não conta
    assert numeros({"situacao": "vencendo"}) == ["B2"]
    assert numeros({"situacao": "aguardando_nf"}) == ["C3"]
    assert numeros({"comprador": "meus"}) == ["A1"]
    assert numeros({"status_aprovacao": "AGUARDANDO"}) == ["B2"]


@pytest.mark.django_db
def test_dashboard(api_como, coordenador, pedidos):
    d = api_como(coordenador).get("/api/dashboard/pedidos/").data
    ind = d["indicadores"]
    assert ind["total"] == 3 and ind["atrasados"] == 1 and ind["aguardando_nf"] == 1
    assert ind["aguardando_aprovacao"] == 1 and ind["vencendo_3_dias"] == 1
    assert [p["numero"] for p in d["mais_atrasados"]] == ["A1"]


@pytest.mark.django_db
def test_mudar_previsao_exige_justificativa_e_vai_para_historico(api_como, comprador, pedidos):
    a = pedidos[0]
    api = api_como(comprador)
    nova = (timezone.localdate() + timedelta(days=10)).isoformat()
    assert api.patch(f"/api/pedidos/{a.pk}/interno/", {"previsao_interna": nova}, format="json").status_code == 400
    r = api.patch(f"/api/pedidos/{a.pk}/interno/", {"previsao_interna": nova, "justificativa": "Atraso na fabricação"}, format="json")
    assert r.status_code == 200 and r.data["atrasado"] is False
    h = Auditoria.objects.get(entidade="pedidocompra", campo="previsao_interna")
    assert h.motivo == "Atraso na fabricação" and h.usuario_id == comprador.pk


@pytest.mark.django_db
def test_comprador_nao_edita_pedido_de_outro(api_como, comprador, pedidos):
    b = pedidos[1]
    r = api_como(comprador).patch(f"/api/pedidos/{b.pk}/interno/", {"observacoes_internas": "x"}, format="json")
    assert r.status_code == 403


@pytest.mark.django_db
def test_campo_do_erp_nao_editavel_pela_api(api_como, comprador, pedidos):
    a = pedidos[0]
    r = api_como(comprador).patch(f"/api/pedidos/{a.pk}/interno/", {"valor_total": "1"}, format="json")
    assert r.status_code == 400


@pytest.mark.django_db
def test_somente_coordenador_reatribui(api_como, comprador, pedidos):
    a = pedidos[0]
    r = api_como(comprador).post(f"/api/pedidos/{a.pk}/reatribuir/", {"comprador": comprador.pk, "motivo": "x"}, format="json")
    assert r.status_code == 403


@pytest.mark.django_db
def test_sincronizacao_manual_so_coordenador(api_como, comprador, coordenador, settings):
    settings.CELERY_TASK_ALWAYS_EAGER = True
    assert api_como(comprador).post("/api/sankhya/sincronizar/", {}, format="json").status_code == 403
