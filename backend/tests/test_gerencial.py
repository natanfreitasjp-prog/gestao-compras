"""Fase 5: indicadores, nota e ranking, metas, foto semanal e os 13 relatórios."""

from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO

import pytest
from django.db import connection, transaction
from django.db.utils import DatabaseError
from django.utils import timezone

from acompanhamento import servicos as acomp
from indicadores import servicos
from indicadores.models import ConfiguracaoIndicadores, IndicadorSemanal, MetaIndicador
from pedidos.models import PedidoCompra
from relatorios.definicoes import catalogo
from tarefas.models import Tarefa

from .test_acompanhamento import criar_pedido

hoje = timezone.localdate


def test_nota_ignora_indicador_sem_base_e_redistribui_pesos():
    pesos = {"followups_em_dia_pct": 50, "tarefas_no_prazo_pct": 50}
    assert servicos.nota({"followups_em_dia_pct": 80, "tarefas_no_prazo_pct": 60}, pesos) == 70.0
    assert servicos.nota({"followups_em_dia_pct": 80, "tarefas_no_prazo_pct": None}, pesos) == 80.0
    assert servicos.nota({}, pesos) is None


@pytest.mark.django_db
def test_indicadores_e_ranking(api_como, coordenador, comprador, criar_usuario):
    maria = criar_usuario("maria@empresa.com.br", first_name="Maria")
    p = criar_pedido(comprador)
    acomp.registrar_followup(p, comprador, canal="TELEFONE", retorno="ok", proxima_data=hoje() + timedelta(days=2))
    q = criar_pedido(maria, numero="P2")
    PedidoCompra.objects.filter(pk=q.pk).update(proximo_followup=hoje() - timedelta(days=3))
    v = servicos.calcular(comprador, hoje() - timedelta(days=30), hoje())
    assert v["followups_registrados"] == 1 and v["pedidos_acompanhados"] == 1
    assert v["qualidade_followup_pct"] == 100.0 and v["followups_em_dia_pct"] == 100.0
    d = api_como(coordenador).get("/api/indicadores/painel/").data
    linhas = {x["usuario"]: x for x in d["compradores"]}
    assert linhas[comprador.pk]["posicao"] == 1 and linhas[comprador.pk]["nota"] == 100.0
    assert linhas[maria.pk]["followups_em_dia_pct"] == 0.0 and linhas[maria.pk]["posicao"] == 2
    # o comprador vê só a própria linha, com a posição
    proprio = api_como(maria).get("/api/indicadores/painel/").data
    assert [x["usuario"] for x in proprio["compradores"]] == [maria.pk] and proprio["compradores"][0]["posicao"] == 2
    assert api_como(maria).get(f"/api/indicadores/comprador/{comprador.pk}/").status_code == 403
    det = api_como(maria).get(f"/api/indicadores/comprador/{maria.pk}/").data
    assert [x["numero"] for x in det["pedidos_sem_followup"]] == ["P2"] and len(det["evolucao"]) == 8
    # o relatório de desempenho usa a mesma posição da equipe
    rel = api_como(maria).get("/api/relatorios/desempenho/").data
    assert [(x["usuario"], x["posicao"]) for x in rel["linhas"]] == [(maria.pk, 2)]
    rel = api_como(coordenador).get(f"/api/relatorios/desempenho/?usuario={maria.pk}").data
    assert [x["posicao"] for x in rel["linhas"]] == [2]
    # compatibilidade com o endpoint antigo
    assert api_como(coordenador).get("/api/indicadores/desempenho/").status_code == 200


@pytest.mark.django_db
def test_pesos_configuraveis(api_como, coordenador, comprador):
    r = api_como(comprador).patch("/api/indicadores/configuracao/", {"pesos": {"followups_em_dia_pct": 1}}, format="json")
    assert r.status_code == 403
    r = api_como(coordenador).patch("/api/indicadores/configuracao/", {"pesos": {"inventado": 1}}, format="json")
    assert r.status_code == 400
    r = api_como(coordenador).patch("/api/indicadores/configuracao/",
                                    {"pesos": {"followups_em_dia_pct": 3, "tarefas_no_prazo_pct": 1}}, format="json")
    assert r.status_code == 200 and ConfiguracaoIndicadores.atual().pesos["followups_em_dia_pct"] == 3


@pytest.mark.django_db
def test_metas_individuais_e_coletivas(api_como, coordenador, comprador, criar_usuario):
    maria = criar_usuario("maria@empresa.com.br")
    mes = hoje().replace(day=1)
    for u in (comprador, maria):
        Tarefa.objects.create(titulo="t", responsavel=u, solicitante=coordenador, prazo=hoje(),
                              status="CONCLUIDA", concluida_em=timezone.now())
    base = {"indicador": "tarefas_concluidas", "mes": str(mes), "alvo": "1"}
    assert api_como(comprador).post("/api/metas-indicadores/", {**base, "usuario": comprador.pk}).status_code == 403
    assert api_como(coordenador).post("/api/metas-indicadores/", {**base, "usuario": comprador.pk}).status_code == 201
    assert api_como(coordenador).post("/api/metas-indicadores/", {**base, "usuario": comprador.pk}).status_code == 400
    assert api_como(coordenador).post("/api/metas-indicadores/", {**base, "alvo": "3"}).status_code == 201  # coletiva
    r = api_como(coordenador).post("/api/metas-indicadores/", {"indicador": "pedidos_abertos", "mes": str(mes), "alvo": "5"})
    assert r.status_code == 400  # indicador neutro não vira meta
    r = api_como(coordenador).post("/api/metas-indicadores/", {"indicador": "followups_em_dia_pct", "mes": str(mes),
                                                               "alvo": "120", "usuario": maria.pk})
    assert r.status_code == 400
    metas = {(m["usuario"], m["indicador"]): m for m in servicos.progresso_metas(hoje())}
    assert metas[(comprador.pk, "tarefas_concluidas")]["atingida"] is True
    equipe = metas[(None, "tarefas_concluidas")]
    assert equipe["valor"] == 2 and equipe["atingida"] is False and equipe["pct"] == 67
    # o comprador vê as suas e as da equipe, não as dos colegas
    MetaIndicador.objects.create(usuario=maria, indicador="tarefas_concluidas", mes=mes, alvo=Decimal("1"))
    vistas = api_como(comprador).get("/api/metas-indicadores/").data["results"]
    assert {m["usuario"] for m in vistas} == {comprador.pk, None}


@pytest.mark.django_db
def test_foto_semanal_gravada_e_imutavel(comprador):
    segunda = hoje() - timedelta(days=hoje().weekday())
    assert servicos.gravar_semana_encerrada(segunda) >= 1
    foto = IndicadorSemanal.objects.get(usuario=comprador, semana=segunda - timedelta(weeks=1))
    assert servicos.gravar_semana_encerrada(segunda) == 0
    with pytest.raises(DatabaseError), transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("UPDATE indicadores_indicadorsemanal SET nota = 1 WHERE id = %s", [foto.pk])
    evol = servicos.evolucao(comprador)
    assert evol[-2]["gravada"] is True and evol[-1]["semana"] == segunda


# ---------------- relatórios ----------------
@pytest.mark.django_db
def test_treze_relatorios_em_json_excel_e_pdf(api_como, coordenador, comprador):
    from openpyxl import load_workbook

    criar_pedido(comprador)
    atrasado = criar_pedido(comprador, numero="P9", prev_dias=-5)
    lista = api_como(coordenador).get("/api/relatorios/").data
    assert len(lista) == 13 and len(catalogo()) == 13
    for r in lista:
        j = api_como(coordenador).get(f"/api/relatorios/{r['chave']}/")
        assert j.status_code == 200, r["chave"]
        x = api_como(coordenador).get(f"/api/relatorios/{r['chave']}/?formato=xlsx")
        assert x.status_code == 200 and x["Content-Disposition"].endswith('.xlsx"')
        wb = load_workbook(BytesIO(x.content))
        assert wb.active["A1"].value == r["titulo"]
        p = api_como(coordenador).get(f"/api/relatorios/{r['chave']}/?formato=pdf")
        assert p.status_code == 200 and p.content[:4] == b"%PDF", r["chave"]
    d = api_como(coordenador).get("/api/relatorios/pedidos-atrasados/").data
    assert [l["numero"] for l in d["linhas"]] == [atrasado.numero] and d["linhas"][0]["atraso"] == 5


@pytest.mark.django_db
def test_relatorios_filtros_e_permissoes(api_como, coordenador, comprador, criar_usuario):
    maria = criar_usuario("maria@empresa.com.br")
    consulta = criar_usuario("ana@empresa.com.br", "consulta")
    criar_pedido(comprador, numero="A1")
    criar_pedido(maria, numero="B1", aprovado=False)
    d = api_como(coordenador).get(f"/api/relatorios/pedidos-aprovacao/?usuario={comprador.pk}").data
    assert [l["numero"] for l in d["linhas"]] == ["A1"] and "Responsável" in d["filtros"]
    d = api_como(coordenador).get("/api/relatorios/pedidos-aprovacao/?status=AGUARDANDO").data
    assert [l["numero"] for l in d["linhas"]] == ["B1"]
    amanha = hoje() + timedelta(days=1)
    assert api_como(coordenador).get(f"/api/relatorios/pedidos-aprovacao/?de={amanha}").data["total"] == 0
    assert api_como(coordenador).get("/api/relatorios/pedidos-aprovacao/?de=x").status_code == 400
    assert api_como(coordenador).get("/api/relatorios/pedidos-aprovacao/?projeto=nao-e-uuid").status_code == 400
    assert api_como(coordenador).get("/api/relatorios/inexistente/").status_code == 404
    # consulta: vê a prévia, não exporta
    assert api_como(consulta).get("/api/relatorios/pedidos-aprovacao/").status_code == 200
    assert api_como(consulta).get("/api/relatorios/pedidos-aprovacao/?formato=xlsx").status_code == 403
    # consulta não tem indicadores: o relatório de desempenho não aparece nem abre
    assert "desempenho" not in [r["chave"] for r in api_como(consulta).get("/api/relatorios/").data]
    assert api_como(consulta).get("/api/relatorios/desempenho/").status_code == 403
    # comprador: desempenho só dele
    d = api_como(maria).get("/api/relatorios/desempenho/").data
    assert [l["usuario"] for l in d["linhas"]] == [maria.pk]
