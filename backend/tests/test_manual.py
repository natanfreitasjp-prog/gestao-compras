"""Modo manual (sem Sankhya): cadastros básicos e pedidos digitados à mão."""

from datetime import timedelta

import pytest
from django.utils import timezone

from cadastros.models import Empresa, Fornecedor, ProdutoServico, ProjetoObra
from pedidos.models import PedidoCompra


@pytest.fixture
def base(db):
    return {
        "fornecedor": Fornecedor.objects.create(razao_social="Aço Forte Ltda"),
        "obra": ProjetoObra.objects.create(nome="Obra Norte"),
        "produto": ProdutoServico.objects.create(descricao="Cimento CP-II 50kg", unidade="SC", grupo="08.01"),
    }


@pytest.mark.django_db
def test_integracao_desligada_por_padrao(api, settings):
    from config.celery import app
    from sankhya import tasks

    assert settings.SANKHYA_ATIVO is False
    assert api.get("/api/auth/csrf/").data["sankhyaAtivo"] is False
    assert "sankhya-importar-pedidos" not in app.conf.beat_schedule
    assert tasks.importar_pedidos() == tasks.DESLIGADA


@pytest.mark.django_db
def test_cadastros_simples(api_como, comprador, perfis):
    api = api_como(comprador)
    r = api.post("/api/obras/", {"nome": "Galpão Sul", "abreviatura": "GSUL"}, format="json")
    assert r.status_code == 201, r.data
    assert r.data["origem"] == "MANUAL"
    r = api.patch(f"/api/obras/{r.data['id']}/", {"ativo": False}, format="json")
    assert r.status_code == 200 and r.data["ativo"] is False
    assert api.post("/api/empresas/", {"nome": " "}, format="json").status_code == 400
    for url in ("/api/empresas/", "/api/centros-custo/", "/api/condicoes-pagamento/"):
        assert api.post(url, {"nome": "Teste"}, format="json").status_code == 201
    assert [o["nome"] for o in api.get("/api/obras/", {"busca": "gsul"}).data] == ["Galpão Sul"]


@pytest.mark.django_db
def test_cadastro_vindo_do_sankhya_continua_bloqueado(api_como, coordenador):
    e = Empresa.objects.create(nome="TCE", origem="ERP", codigo_sankhya="1")
    r = api_como(coordenador).patch(f"/api/empresas/{e.pk}/", {"nome": "Outro"}, format="json")
    assert r.status_code == 400


@pytest.mark.django_db
def test_produto_manual(api_como, comprador):
    api = api_como(comprador)
    r = api.post("/api/produtos/", {"descricao": "Luva de vaqueta", "unidade": "PAR", "grupo": "05.01"}, format="json")
    assert r.status_code == 201, r.data
    r = api.patch(f"/api/produtos/{r.data['id']}/", {"descricao": "Luva de vaqueta cano longo"}, format="json")
    assert r.status_code == 200 and r.data["descricao"] == "Luva de vaqueta cano longo"


@pytest.mark.django_db
def test_consulta_nao_cadastra(api_como, criar_usuario):
    u = criar_usuario("consulta@empresa.com.br", "consulta")
    assert api_como(u).post("/api/obras/", {"nome": "X"}, format="json").status_code == 403


@pytest.mark.django_db
def test_ciclo_do_pedido_manual(api_como, comprador, coordenador, base):
    api = api_como(comprador)
    hoje = timezone.localdate()
    dados = {
        "fornecedor": base["fornecedor"].pk, "projeto": str(base["obra"].pk),
        "data_prevista_erp": str(hoje + timedelta(days=10)),
        "itens": [
            {"produto": base["produto"].pk, "quantidade_pedida": "10", "valor_unitario": "35.50"},
            {"descricao": "Frete", "unidade": "UN", "quantidade_pedida": "1", "valor_unitario": "200"},
        ],
    }
    r = api.post("/api/pedidos/", dados, format="json")
    assert r.status_code == 201, r.data
    p = r.data
    assert p["origem"] == "MANUAL" and p["numero"] == "1" and p["comprador"] == comprador.pk
    assert p["status_aprovacao"] == "AGUARDANDO" and p["valor_total"] == "555.00"
    assert p["fluxo"] == "OBRAS" and len(p["itens"]) == 2 and p["itens"][0]["descricao"] == "Cimento CP-II 50kg"

    # edita enquanto aguarda aprovação: tira o frete, muda a quantidade
    dados["itens"] = [{"id": p["itens"][0]["id"], "produto": base["produto"].pk, "quantidade_pedida": "20",
                       "valor_unitario": "35.50"}]
    r = api.put(f"/api/pedidos/{p['id']}/manual/", dados, format="json")
    assert r.status_code == 200, r.data
    assert r.data["valor_total"] == "710.00" and len([i for i in r.data["itens"] if not i["cancelado"]]) == 1

    # comprador não aprova; coordenador aprova
    assert api.post(f"/api/pedidos/{p['id']}/situacao/", {"acao": "aprovar"}, format="json").status_code == 403
    coord = api_como(coordenador)
    r = coord.post(f"/api/pedidos/{p['id']}/situacao/", {"acao": "aprovar"}, format="json")
    assert r.status_code == 200 and r.data["status_aprovacao"] == "APROVADO"
    assert coord.put(f"/api/pedidos/{p['id']}/manual/", dados, format="json").status_code == 400

    # nota parcial, depois o restante
    item = r.data["itens"][0]["id"]
    api = api_como(comprador)
    r = api.post(f"/api/pedidos/{p['id']}/notas/", {"numero": "123", "data_entrada": str(hoje),
                                                    "itens": [{"item": item, "quantidade": "5"}]}, format="json")
    assert r.status_code == 201, r.data
    assert r.data["status_nf"] == "LANCADA" and r.data["status_entrega"] == "PARCIAL"
    r = api.post(f"/api/pedidos/{p['id']}/notas/", {"numero": "124", "data_entrada": str(hoje),
                                                    "itens": [{"item": item, "quantidade": "16"}]}, format="json")
    assert r.status_code == 400  # passaria do pedido
    r = api.post(f"/api/pedidos/{p['id']}/notas/", {"numero": "124", "data_entrada": str(hoje),
                                                    "itens": [{"item": item, "quantidade": "15"}]}, format="json")
    assert r.status_code == 201 and r.data["status_entrega"] == "ENTREGUE"
    conf = api.get(f"/api/pedidos/{p['id']}/conferencia/").data
    assert len(conf["itens"][0]["notas"]) == 2


@pytest.mark.django_db
def test_pedido_do_sankhya_nao_muda_por_aqui(api_como, coordenador, base):
    p = PedidoCompra.objects.create(numero="9", origem="ERP", codigo_sankhya="9", fornecedor=base["fornecedor"])
    r = api_como(coordenador).post(f"/api/pedidos/{p.pk}/situacao/", {"acao": "aprovar"}, format="json")
    assert r.status_code == 400


@pytest.mark.django_db
def test_reprovar_exige_motivo(api_como, coordenador, base):
    api = api_como(coordenador)
    p = api.post("/api/pedidos/", {"fornecedor": base["fornecedor"].pk,
                                   "itens": [{"descricao": "Serviço", "quantidade_pedida": "1"}]}, format="json").data
    assert api.post(f"/api/pedidos/{p['id']}/situacao/", {"acao": "reprovar"}, format="json").status_code == 400
    r = api.post(f"/api/pedidos/{p['id']}/situacao/", {"acao": "reprovar", "motivo": "Preço alto"}, format="json")
    assert r.data["status_aprovacao"] == "REPROVADO"
