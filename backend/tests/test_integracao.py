"""Fase 6: liberações, financeiro, reimportação de um pedido, conciliação e monitoramento."""

import re
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from acompanhamento.models import Notificacao
from core import contexto
from core.models import OrigemDado
from pedidos.models import LiberacaoSankhya, ParcelaFinanceira, PedidoCompra
from sankhya import conciliacao, importacao, monitoramento
from sankhya.models import Conciliacao, Pulso, SyncExecucao


class Cliente:
    """Cliente falso que respeita os filtros IN (...) e = n usados pela integração."""

    def __init__(self, dados):
        self.dados = dados
        self.chamadas = []

    def carregar_todos(self, entidade, campos, criterio=None, parametros=None, **_):
        self.chamadas.append((entidade, criterio))
        regs = self.dados.get(entidade, [])
        for campo, valores in re.findall(r"this\.(\w+) IN \(([^)]*)\)", criterio or ""):
            vs = {v.strip() for v in valores.split(",")}
            regs = [r for r in regs if str(r.get(campo)) in vs]
        for campo, valor in re.findall(r"this\.(\w+) = (\d+)\b", criterio or ""):
            regs = [r for r in regs if str(r.get(campo)) == valor]
        if "this.ATIVO = 'S'" in (criterio or ""):
            regs = [r for r in regs if r.get("ATIVO", "S") == "S"]
        return iter([dict(r) for r in regs])


def br(d):
    return d.strftime("%d/%m/%Y")


def dados(**extra):
    hoje = timezone.localdate()
    d = {
        "Parceiro": [{"CODPARC": "50", "NOMEPARC": "Aço Forte", "ATIVO": "S", "FORNECEDOR": "S"}],
        "Produto": [{"CODPROD": "10", "DESCRPROD": "Cimento", "CODVOL": "SC", "ATIVO": "S"}],
        "CabecalhoNota": [
            {"NUNOTA": "9001", "NUMNOTA": "10", "CODPARC": "50", "CODTIPOPER": "110", "DTNEG": br(hoje - timedelta(days=5)),
             "VLRNOTA": "1000", "STATUSNOTA": "A"},
            {"NUNOTA": "9500", "NUMNOTA": "777", "CODPARC": "50", "CODTIPOPER": "201", "DTNEG": br(hoje - timedelta(days=2)),
             "VLRNOTA": "1000", "STATUSNOTA": "L"},
        ],
        "ItemNota": [
            {"NUNOTA": "9001", "SEQUENCIA": "1", "CODPROD": "10", "CODVOL": "SC", "QTDNEG": "100", "QTDENTREGUE": "100",
             "VLRUNIT": "10", "VLRTOT": "1000"},
            {"NUNOTA": "9500", "SEQUENCIA": "1", "CODPROD": "10", "CODVOL": "SC", "QTDNEG": "100", "VLRUNIT": "10",
             "VLRTOT": "1000"},
        ],
        "CompraVendavariosPedido": [
            {"NUNOTA": "9500", "SEQUENCIA": "1", "NUNOTAORIG": "9001", "SEQUENCIAORIG": "1", "QTDATENDIDA": "100"},
        ],
        "LiberacaoLimite": [
            {"NUCHAVE": "9001", "TABELA": "TGFCAB", "EVENTO": "18", "SEQUENCIA": "1", "CODUSUSOLICIT": "3",
             "DHSOLICIT": br(hoje - timedelta(days=4)) + " 10:00:00", "CODUSULIB": "12", "DHLIB": "", "VLRATUAL": "1000",
             "REPROVADO": "N"},
        ],
        "Usuario": [{"CODUSU": "12", "NOMEUSU": "DIRETOR OBRAS"}],
        "Financeiro": [
            {"NUFIN": "70001", "NUNOTA": "9001", "DESDOBRAMENTO": "1", "DTVENC": br(hoje + timedelta(days=20)),
             "VLRDESDOB": "500", "RECDESP": "-1", "PROVISAO": "S"},
            {"NUFIN": "70002", "NUNOTA": "9500", "DESDOBRAMENTO": "1", "DTVENC": br(hoje - timedelta(days=3)),
             "VLRDESDOB": "500", "RECDESP": "-1", "PROVISAO": "N"},
            {"NUFIN": "70003", "NUNOTA": "9500", "DESDOBRAMENTO": "2", "DTVENC": br(hoje - timedelta(days=10)),
             "VLRDESDOB": "500", "DHBAIXA": br(hoje - timedelta(days=9)), "VLRBAIXA": "500", "RECDESP": "-1"},
            {"NUFIN": "79999", "NUNOTA": "123", "DTVENC": br(hoje), "VLRDESDOB": "1", "RECDESP": "-1"},  # de outra nota
        ],
    }
    d.update(extra)
    return d


def importar_base(cliente, financeiro=False):
    nomes = ["fornecedores", "produtos", "pedidos", "notas_entrada"] + (["financeiro"] if financeiro else [])
    exs = importacao.importar_varios(nomes, cliente=cliente)
    assert all(e.situacao == "SUCESSO" for e in exs), [(e.entidade, e.mensagem) for e in exs]
    return exs


@pytest.mark.django_db
def test_liberacoes_do_pedido_com_quem_libera(api_como, coordenador):
    importar_base(Cliente(dados()))
    p = PedidoCompra.objects.get(codigo_sankhya="9001")
    lib = LiberacaoSankhya.objects.get()
    assert lib.pedido == p and lib.liberador_nome == "DIRETOR OBRAS" and lib.situacao == "PENDENTE"
    assert p.status_aprovacao == "AGUARDANDO"
    d = api_como(coordenador).get(f"/api/pedidos/{p.pk}/sankhya/").data
    assert d["liberacoes"][0]["liberador"] == "DIRETOR OBRAS" and d["liberacoes"][0]["dias_esperando"] == 4
    assert d["financeiro_ligado"] is False and d["parcelas"] == []
    # liberou no Sankhya: a mesma linha é atualizada, sem duplicar
    novos = dados()
    novos["LiberacaoLimite"][0]["DHLIB"] = br(timezone.localdate()) + " 08:00:00"
    importacao.importar("pedidos", cliente=Cliente(novos), completo=True)
    assert LiberacaoSankhya.objects.count() == 1 and LiberacaoSankhya.objects.get().situacao == "LIBERADA"
    assert PedidoCompra.objects.get(pk=p.pk).status_aprovacao == "APROVADO"


@pytest.mark.django_db
def test_financeiro_so_quando_liberado(settings, api_como, coordenador):
    ex = importacao.importar("financeiro", cliente=Cliente(dados()))
    assert ex.situacao == "FALHA" and "SANKHYA_LER_FINANCEIRO" in ex.mensagem
    assert "financeiro" not in importacao.ordem_ativa()

    settings.SANKHYA_LER_FINANCEIRO = True
    assert "financeiro" in importacao.ordem_ativa()
    importar_base(Cliente(dados()), financeiro=True)
    assert set(ParcelaFinanceira.objects.values_list("codigo_sankhya", flat=True)) == {"70001", "70002", "70003"}
    p = PedidoCompra.objects.get(codigo_sankhya="9001")
    d = api_como(coordenador).get(f"/api/pedidos/{p.pk}/sankhya/").data
    assert {x["situacao"] for x in d["parcelas"]} == {"A_VENCER", "VENCIDA", "PAGA"}
    assert d["resumo_financeiro"] == {"pago": Decimal("500.00"), "a_vencer": Decimal("500.00"), "vencido": Decimal("500.00")}
    # incremental: só o que mudou e só de pedidos/notas conhecidos
    c = Cliente(dados())
    importacao.importar("financeiro", cliente=c)
    assert any("DTALTER" in (cr or "") for ent, cr in c.chamadas if ent == "Financeiro")
    assert not ParcelaFinanceira.objects.filter(codigo_sankhya="79999").exists()


@pytest.mark.django_db
def test_reimportar_um_pedido_traz_notas_ligadas(api_como, coordenador, comprador):
    c = Cliente(dados())
    importacao.importar_varios(["fornecedores", "produtos"], cliente=c)
    ex = importacao.importar_pedido(9001, usuario=coordenador, cliente=c)
    assert ex.situacao == "SUCESSO", ex.mensagem
    assert "1 nota(s)" in ex.mensagem
    assert PedidoCompra.objects.get(codigo_sankhya="9001").status_nf == "LANCADA"
    assert any("this.NUNOTA IN (9001)" in (cr or "") for ent, cr in c.chamadas if ent == "CabecalhoNota")
    # não existe nas TOPs de pedido: falha clara
    assert importacao.importar_pedido(5555, cliente=c).situacao == "FALHA"
    # pela API: só quem sincroniza
    p = PedidoCompra.objects.get(codigo_sankhya="9001")
    assert api_como(comprador).post(f"/api/pedidos/{p.pk}/reimportar/").status_code == 403


@pytest.mark.django_db
def test_conciliacao_corrige_faltantes_e_aponta_sobras(coordenador):
    base = dados()
    importar_base(Cliente(base))
    hoje = timezone.localdate()
    # No Sankhya: um pedido novo que o sistema ainda não tem e um valor alterado.
    erp = dados()
    erp["CabecalhoNota"][0]["VLRNOTA"] = "1200"
    erp["CabecalhoNota"].append({"NUNOTA": "9002", "NUMNOTA": "11", "CODPARC": "50", "CODTIPOPER": "110",
                                 "DTNEG": br(hoje - timedelta(days=1)), "VLRNOTA": "300", "STATUSNOTA": "A"})
    c = conciliacao.conciliar(cliente=Cliente(erp))
    assert c.situacao == "CORRIGIDA", c.mensagem
    ped = c.itens.get(verificacao="pedidos")
    assert ped.faltando == ["9002"] and ped.total_diferentes == 1 and ped.corrigidos == 2 and ped.pendentes == 0
    assert PedidoCompra.objects.get(codigo_sankhya="9001").valor_total == Decimal("1200.00")
    assert PedidoCompra.objects.filter(codigo_sankhya="9002").exists()
    assert not Notificacao.objects.filter(usuario=coordenador).exists()

    # Pedido que sumiu do Sankhya: só aponta (nada é apagado) e avisa o coordenador.
    erp["CabecalhoNota"] = [r for r in erp["CabecalhoNota"] if r["NUNOTA"] != "9002"]
    c = conciliacao.conciliar(cliente=Cliente(erp))
    assert c.situacao == "DIVERGENTE"
    assert c.itens.get(verificacao="pedidos").sobrando == ["9002"]
    assert PedidoCompra.objects.filter(codigo_sankhya="9002").exists()
    assert Notificacao.objects.filter(usuario=coordenador, titulo__contains="divergências").exists()


@pytest.mark.django_db
def test_conciliacao_sem_credenciais_registra_falha(coordenador):
    c = conciliacao.conciliar()
    assert c.situacao == "FALHA"
    assert Notificacao.objects.filter(usuario=coordenador, titulo__contains="falhou").exists()


@pytest.mark.django_db
def test_monitoramento_avisa_falhas_seguidas_uma_vez(api_como, coordenador, comprador):
    for _ in range(3):
        importacao.importar("pedidos")  # sem credenciais: falha
    assert monitoramento.falhas_seguidas("pedidos") == 3
    avisos = Notificacao.objects.filter(usuario=coordenador, titulo__contains="Pedidos de compra")
    assert avisos.count() == 1
    importacao.importar("pedidos")
    assert avisos.count() == 1  # não repete até voltar a funcionar

    Pulso.bater("agendador")
    d = api_como(comprador).get("/api/sankhya/monitoramento/").data
    pedidos = next(e for e in d["entidades"] if e["entidade"] == "pedidos")
    assert pedidos["estado"] == "NUNCA" and pedidos["falhas_seguidas"] == 4
    assert d["saude"]["banco"] is True and d["saude"]["agendador"] is True
    assert "financeiro" not in [e["entidade"] for e in d["entidades"]]
    assert api_como(comprador).post("/api/sankhya/conciliar/").status_code == 403


@pytest.mark.django_db
def test_estado_atrasado_e_ok(db):
    agora = timezone.now()
    ex = SyncExecucao.objects.create(entidade="pedidos", gatilho="AGENDADO", ambiente="sandbox", situacao="SUCESSO",
                                     finalizado_em=agora)
    estados = {e["entidade"]: e["estado"] for e in monitoramento.situacao_entidades(agora)}
    assert estados["pedidos"] == "OK"
    quarta_10h = timezone.make_aware(timezone.datetime(2026, 12, 9, 10, 0))
    SyncExecucao.objects.filter(pk=ex.pk).update(iniciado_em=quarta_10h - timedelta(hours=3))
    assert {e["entidade"]: e["estado"] for e in monitoramento.situacao_entidades(quarta_10h)}["pedidos"] == "ATRASADA"
    domingo = timezone.make_aware(timezone.datetime(2026, 12, 13, 10, 0))
    assert {e["entidade"]: e["estado"] for e in monitoramento.situacao_entidades(domingo)}["pedidos"] != "ATRASADA"


@pytest.mark.django_db
def test_saude_publica(api):
    r = api.get("/api/saude/")
    assert r.status_code == 200 and r.json()["status"] == "ok"


@pytest.mark.django_db
def test_pedido_manual_nao_entra_na_conciliacao(db):
    with contexto.contexto_sistema("teste"):
        PedidoCompra.objects.create(numero="M1", origem=OrigemDado.MANUAL, data_emissao=timezone.localdate(),
                                    top_codigo=110)
    c = conciliacao.conciliar(cliente=Cliente({"Parceiro": []}))
    assert c.situacao == "OK", [(i.verificacao, i.sobrando) for i in c.itens.all()]


@pytest.mark.django_db
def test_verificar_implantacao_bloqueia_ambiente_de_desenvolvimento(settings, capsys):
    from django.core.management import call_command

    settings.DEBUG = True
    with pytest.raises(SystemExit) as fim:
        call_command("verificar_implantacao")
    assert fim.value.code == 1
    saida = capsys.readouterr().out
    assert "DEBUG=true" in saida and "SANKHYA_CLIENT_SECRET" in saida
    assert "segredo" not in saida.lower()  # nunca mostra valores de chaves


@pytest.mark.django_db
def test_rotas_do_front_devolvem_index(settings, tmp_path, client):
    (tmp_path / "index.html").write_text("<html>app</html>")
    settings.FRONTEND_DIST = tmp_path
    r = client.get("/pedidos/123")
    assert r.status_code == 200 and b"app" in b"".join(r.streaming_content)
    assert client.get("/api/nao-existe/").status_code == 404
