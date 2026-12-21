"""Fase 4: requisições, contratos e locações, entregas, calendário e tarefas recorrentes."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.db import connection, transaction
from django.db.utils import DatabaseError
from django.utils import timezone

from acompanhamento import alertas
from acompanhamento.models import Alerta, Feriado
from cadastros.models import Fornecedor, ProjetoObra
from contratos import servicos as cs
from contratos.models import Contrato, ContratoEvento
from pedidos.models import PedidoCompra, PedidoItem
from requisicoes.models import Requisicao
from tarefas import servicos as ts
from tarefas.models import Tarefa, TarefaRecorrente

hoje = timezone.localdate


@pytest.fixture
def obra(db):
    return ProjetoObra.objects.create(codigo_sankhya="P1", nome="Obra Norte")


@pytest.fixture
def forn(db):
    return Fornecedor.objects.create(razao_social="Locadora Alfa Ltda", cnpj="11.222.333/0001-44")


@pytest.mark.django_db
def test_requisicoes_visiveis_comprador_suas_e_da_obra(api_como, coordenador, comprador, criar_usuario, obra):
    outra = ProjetoObra.objects.create(codigo_sankhya="P2", nome="Obra Sul")
    maria = criar_usuario("maria@empresa.com.br")
    PedidoCompra.objects.create(codigo_sankhya="1", numero="1", projeto=obra, comprador=comprador)
    r1 = Requisicao.objects.create(codigo_sankhya="R1", numero="R1", projeto=obra, status_aprovacao="APROVADO",
                                   situacao="APROVADA")
    r2 = Requisicao.objects.create(codigo_sankhya="R2", numero="R2", projeto=outra, comprador=comprador)
    r3 = Requisicao.objects.create(codigo_sankhya="R3", numero="R3", projeto=outra, comprador=maria)
    ids = {x["id"] for x in api_como(comprador).get("/api/requisicoes/").json()["results"]}
    assert ids == {str(r1.pk), str(r2.pk)}
    assert api_como(comprador).get(f"/api/requisicoes/{r3.pk}/").status_code == 404
    ids = {x["id"] for x in api_como(coordenador).get("/api/requisicoes/").json()["results"]}
    assert ids == {str(r1.pk), str(r2.pk), str(r3.pk)}
    # só o coordenador atribui
    assert api_como(comprador).post(f"/api/requisicoes/{r1.pk}/atribuir/", {"comprador": comprador.pk}).status_code == 403
    resp = api_como(coordenador).post(f"/api/requisicoes/{r1.pk}/atribuir/", {"comprador": maria.pk}, format="json")
    assert resp.status_code == 200 and resp.json()["comprador"] == maria.pk
    painel = api_como(coordenador).get("/api/requisicoes-painel/").json()
    assert {e["etapa"] for e in painel["etapas"]} == {"APROVACAO", "COMPRA", "COMPRA_TOTAL", "ENTREGA"}


# ---------------- contratos e locações ----------------
def contrato(coordenador, comprador, forn, obra, **kw):
    dados = dict(numero="L-01", objeto="Locação de escavadeira", tipo="LOCACAO", fornecedor=forn, projeto=obra,
                 responsavel=comprador, inicio=hoje() - timedelta(days=100), fim=hoje() + timedelta(days=20),
                 valor_mensal=Decimal("28000"), indice_reajuste="IPCA", data_reajuste=hoje() + timedelta(days=90))
    dados.update(kw)
    return cs.criar(coordenador, **dados)


@pytest.mark.django_db
def test_contrato_alertas_vencimento_reajuste_e_devolucao(coordenador, comprador, forn, obra):
    c = contrato(coordenador, comprador, forn, obra)
    i = cs.adicionar_item(c, comprador, descricao="Escavadeira 20t", identificacao="ABC1D23",
                          devolucao_prevista=hoje() - timedelta(days=2), entrada=hoje() - timedelta(days=90))
    alertas.gerar_alertas()
    tipos = set(Alerta.objects.filter(contrato=c, estado="ABERTO").values_list("tipo", flat=True))
    assert tipos == {"CONTRATO_VENCENDO", "DEVOLUCAO_ATRASADA"}
    a = Alerta.objects.get(tipo="DEVOLUCAO_ATRASADA")
    assert a.responsavel == comprador and a.critico and a.link == f"/contratos/{c.pk}"

    cs.devolver_item(i, comprador, hoje(), "Retirada pela locadora")
    cs.renovar(c, comprador, hoje() + timedelta(days=200), Decimal("29500"), "Aditivo 1")
    alertas.resolver_alertas_do_contrato(c)
    assert not Alerta.objects.filter(contrato=c, estado__in=alertas.ATIVOS).exists()
    c.refresh_from_db()
    assert c.valor_mensal == Decimal("29500")
    assert list(c.eventos.values_list("tipo", flat=True)) and {"DEVOLUCAO", "RENOVACAO"} <= set(
        c.eventos.values_list("tipo", flat=True))

    # reajuste vencendo e contrato vencido
    Contrato.objects.filter(pk=c.pk).update(fim=hoje() - timedelta(days=1), data_reajuste=hoje() + timedelta(days=5))
    alertas.gerar_alertas()
    tipos = set(Alerta.objects.filter(contrato=c, estado="ABERTO").values_list("tipo", flat=True))
    assert tipos == {"CONTRATO_VENCIDO", "REAJUSTE_PROXIMO"}


@pytest.mark.django_db
def test_contrato_regras_de_encerramento_e_eventos_imutaveis(coordenador, comprador, forn, obra):
    c = contrato(coordenador, comprador, forn, obra)
    i = cs.adicionar_item(c, comprador, descricao="Rolo compactador")
    with pytest.raises(Exception, match="não devolvidos"):
        cs.encerrar(c, comprador, "Fim da obra")
    cs.devolver_item(i, comprador)
    cs.encerrar(c, comprador, "Fim da obra")
    assert c.status == "ENCERRADO"
    ev = ContratoEvento.objects.filter(contrato=c).first()
    with pytest.raises(DatabaseError), transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("UPDATE contratos_contratoevento SET descricao = 'x' WHERE id = %s", [ev.pk])


@pytest.mark.django_db
def test_contratos_api_permissoes(api_como, coordenador, comprador, criar_usuario, forn, obra):
    maria = criar_usuario("maria@empresa.com.br")
    consulta = criar_usuario("ana@empresa.com.br", "consulta")
    base = {"objeto": "Andaimes", "tipo": "LOCACAO", "fornecedor": forn.pk, "inicio": str(hoje()),
            "fim": str(hoje() + timedelta(days=60)), "valor_mensal": "1000"}
    r = api_como(comprador).post("/api/contratos/", base, format="json")
    assert r.status_code == 201, r.json()
    assert r.json()["responsavel"] == comprador.pk and r.json()["pode_editar"] is True
    cid = r.json()["id"]
    # comprador não cria contrato em nome de outro
    assert api_como(comprador).post("/api/contratos/", {**base, "responsavel": maria.pk},
                                    format="json").status_code == 403
    # outro comprador vê, mas não altera
    assert api_como(maria).get(f"/api/contratos/{cid}/").json()["pode_editar"] is False
    assert api_como(maria).patch(f"/api/contratos/{cid}/editar/", {"objeto": "X"}, format="json").status_code == 403
    assert api_como(consulta).post("/api/contratos/", base, format="json").status_code == 403
    # item, devolução e fim antes do início
    r = api_como(comprador).post(f"/api/contratos/{cid}/itens/", {"descricao": "Andaime", "quantidade": "40",
                                                                  "valor_unitario": "35"}, format="json")
    assert r.status_code == 201 and r.json()["custo"]["custo_mensal_estimado"] == "1400.00"
    item = r.json()["itens"][0]["id"]
    assert api_como(comprador).post(f"/api/locacoes/{item}/devolver/", {}, format="json").status_code == 200
    r = api_como(coordenador).patch(f"/api/contratos/{cid}/editar/", {"fim": str(hoje() - timedelta(days=10))},
                                    format="json")
    assert r.status_code == 400
    assert api_como(coordenador).get("/api/contratos/resumo/").json()["ativos"] == 1


# ---------------- entregas e calendário ----------------
@pytest.mark.django_db
def test_entregas_por_previsao_e_obra(api_como, comprador, obra):
    p = PedidoCompra.objects.create(codigo_sankhya="1", numero="P1", projeto=obra, comprador=comprador,
                                    status_aprovacao="APROVADO", data_prevista_erp=hoje() - timedelta(days=3))
    PedidoItem.objects.create(codigo_sankhya="1-1", pedido=p, sequencia=1, descricao="Cimento",
                              quantidade_pedida=Decimal("10"))
    PedidoItem.objects.create(codigo_sankhya="1-2", pedido=p, sequencia=2, descricao="Areia",
                              quantidade_pedida=Decimal("5"), previsao_interna=hoje() + timedelta(days=4))
    PedidoItem.objects.create(codigo_sankhya="1-3", pedido=p, sequencia=3, descricao="Brita",
                              quantidade_pedida=Decimal("5"), quantidade_entregue=Decimal("5"))
    r = api_como(comprador).get("/api/entregas/?janela=7").json()
    assert [i["descricao"] for i in r["itens"]] == ["Cimento", "Areia"]
    assert r["itens"][0]["atrasado"] and r["itens"][0]["dias_atraso"] == 3
    assert r["contagem"]["atrasadas"] == 1 and r["contagem"]["proximos_7"] == 1
    assert r["por_obra"] == [{"obra": "Obra Norte", "projeto": str(obra.pk), "itens": 2, "atrasados": 1}]
    assert len(api_como(comprador).get("/api/entregas/?janela=atrasadas").json()["itens"]) == 1


@pytest.mark.django_db
def test_calendario_agrega_prazos(api_como, coordenador, comprador, criar_usuario, forn, obra):
    d = hoje().replace(day=15)
    p = PedidoCompra.objects.create(codigo_sankhya="1", numero="P1", projeto=obra, comprador=comprador,
                                    status_aprovacao="APROVADO", data_prevista_erp=d, proximo_followup=d)
    Tarefa.objects.create(titulo="Cotar aço", responsavel=comprador, solicitante=coordenador, prazo=d)
    c = contrato(coordenador, comprador, forn, obra, fim=d, data_reajuste=d)
    cs.adicionar_item(c, comprador, descricao="Gerador", devolucao_prevista=d)
    mes = d.strftime("%Y-%m")
    ev = api_como(comprador).get(f"/api/calendario/?mes={mes}").json()["eventos"]
    assert {e["tipo"] for e in ev} == {"ENTREGA", "FOLLOWUP", "TAREFA", "CONTRATO_FIM", "REAJUSTE", "DEVOLUCAO"}
    assert any(e["link"] == f"/pedidos/{p.pk}" for e in ev)
    # outro comprador não vê nada; e não pode ver o calendário de todos
    maria = criar_usuario("maria@empresa.com.br")
    assert api_como(maria).get(f"/api/calendario/?mes={mes}").json()["eventos"] == []
    assert api_como(maria).get(f"/api/calendario/?mes={mes}&escopo=todos").status_code == 403
    assert len(api_como(coordenador).get(f"/api/calendario/?mes={mes}&escopo=todos").json()["eventos"]) == 6


# ---------------- tarefas recorrentes ----------------
@pytest.mark.django_db
def test_tarefas_recorrentes_geradas_uma_vez_e_em_dia_util(coordenador, comprador):
    seg = date(2026, 12, 7)  # segunda
    semanal = TarefaRecorrente.objects.create(titulo="Planilha de saldo", responsavel=comprador,
                                              solicitante=coordenador, frequencia="SEMANAL", dia_semana=0,
                                              prazo_dias=2)
    TarefaRecorrente.objects.create(titulo="Diária", responsavel=comprador, solicitante=coordenador,
                                    frequencia="DIARIA")
    assert ts.gerar_recorrentes(seg) == 2
    assert ts.gerar_recorrentes(seg) == 0  # idempotente
    t = Tarefa.objects.get(recorrencia=semanal)
    assert t.prazo == date(2026, 12, 9) and t.responsavel == comprador and t.solicitante == coordenador
    assert ts.gerar_recorrentes(date(2026, 12, 8)) == 1  # só a diária
    # mensal no dia 25 (feriado de Natal) sai no próximo dia útil
    TarefaRecorrente.objects.create(titulo="Medições", responsavel=comprador, solicitante=coordenador,
                                    frequencia="MENSAL", dia_mes=25, ultima_geracao=date(2026, 12, 24))
    Feriado.objects.get_or_create(data=date(2026, 12, 25), defaults={"descricao": "Natal"})
    assert ts.gerar_recorrentes(date(2026, 12, 25)) == 0
    ts.gerar_recorrentes(date(2026, 12, 28))
    assert Tarefa.objects.filter(titulo="Medições", prazo=date(2026, 12, 28)).exists()


@pytest.mark.django_db
def test_tarefas_recorrentes_api(api_como, coordenador, comprador):
    dados = {"titulo": "Rotina", "responsavel": comprador.pk, "frequencia": "SEMANAL"}
    assert api_como(comprador).post("/api/tarefas-recorrentes/", dados, format="json").status_code == 403
    r = api_como(coordenador).post("/api/tarefas-recorrentes/", dados, format="json")
    assert r.status_code == 400 and "dia_semana" in r.json()
    r = api_como(coordenador).post("/api/tarefas-recorrentes/", {**dados, "dia_semana": 2}, format="json")
    assert r.status_code == 201 and r.json()["solicitante"] == coordenador.pk
    assert len(api_como(comprador).get("/api/tarefas-recorrentes/").json()["results"]) == 1
