import re
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core import mail
from django.core.exceptions import ValidationError
from django.utils import timezone

from acompanhamento import alertas, servicos
from acompanhamento.models import Alerta, Divergencia, Followup, Notificacao, somar_dias_uteis
from cadastros.models import ProdutoServico
from pedidos.models import Criticidade, NotaFiscalEntrada, NotaFiscalItem, PedidoCompra, PedidoItem
from sankhya import importacao

hoje = timezone.localdate


def criar_pedido(comprador, numero="P1", prev_dias=10, aprovado=True, qtd=10, preco="5", essencial=False):
    prod = ProdutoServico.objects.create(codigo_sankhya=f"prod-{numero}", descricao="Cimento", unidade="SC",
                                         essencial_obra=essencial)
    p = PedidoCompra.objects.create(
        codigo_sankhya=numero, numero=numero, comprador=comprador,
        status_aprovacao="APROVADO" if aprovado else "AGUARDANDO",
        data_prevista_erp=hoje() + timedelta(days=prev_dias), data_emissao=hoje() - timedelta(days=1),
    )
    PedidoItem.objects.create(codigo_sankhya=f"{numero}-1", pedido=p, sequencia=1, produto=prod, descricao="Cimento",
                              unidade="SC", quantidade_pedida=Decimal(qtd), valor_unitario=Decimal(preco))
    return p


# ---------------- criticidade ----------------
@pytest.mark.django_db
def test_criticidade_por_prazo_e_material_essencial(comprador):
    normal = criar_pedido(comprador, "N1", prev_dias=30)
    vencendo = criar_pedido(comprador, "V1", prev_dias=1)
    atrasado = criar_pedido(comprador, "A1", prev_dias=-1)
    essencial_atrasado = criar_pedido(comprador, "E1", prev_dias=-1, essencial=True)
    assert servicos.calcular_criticidade(normal) == Criticidade.MEDIA
    assert servicos.calcular_criticidade(vencendo) == Criticidade.ALTA
    assert servicos.calcular_criticidade(atrasado) == Criticidade.ALTA
    assert servicos.calcular_criticidade(essencial_atrasado) == Criticidade.CRITICA


@pytest.mark.django_db
def test_criticidade_manual_exige_motivo_e_prevalece(comprador):
    p = criar_pedido(comprador)
    with pytest.raises(ValidationError):
        servicos.definir_criticidade_manual(p, "CRITICA", "")
    servicos.definir_criticidade_manual(p, "CRITICA", "Material para concretagem de sábado")
    p.refresh_from_db()
    assert p.criticidade_vigente == "CRITICA"


# ---------------- follow-up ----------------
@pytest.mark.django_db
def test_followup_agenda_proximo_pela_frequencia_da_criticidade(api_como, comprador):
    p = criar_pedido(comprador, prev_dias=1)  # ALTA -> 2 dias úteis
    servicos.atualizar_pedido(p)
    r = api_como(comprador).post(f"/api/pedidos/{p.pk}/followups/",
                                 {"canal": "TELEFONE", "retorno": "Fornecedor confirmou a entrega"}, format="json")
    assert r.status_code == 201, r.data
    p.refresh_from_db()
    assert p.proximo_followup == somar_dias_uteis(hoje(), 2)
    assert r.data["completo"] is True


@pytest.mark.django_db
def test_nova_previsao_no_followup_exige_justificativa_e_fica_no_historico(api_como, comprador):
    p = criar_pedido(comprador, prev_dias=-2)
    api = api_como(comprador)
    nova = (hoje() + timedelta(days=5)).isoformat()
    r = api.post(f"/api/pedidos/{p.pk}/followups/", {"canal": "EMAIL", "retorno": "Atrasou", "previsao_nova": nova},
                 format="json")
    assert r.status_code == 400 and "justificativa" in r.data
    r = api.post(f"/api/pedidos/{p.pk}/followups/", {"canal": "EMAIL", "retorno": "Atrasou", "previsao_nova": nova,
                                                      "justificativa": "Falta de matéria-prima"}, format="json")
    assert r.status_code == 201
    p.refresh_from_db()
    assert p.previsao_interna.isoformat() == nova and not p.atrasado
    f = Followup.objects.get()
    assert f.previsao_anterior == hoje() - timedelta(days=2) and f.mudou_previsao
    with pytest.raises(ValidationError):  # histórico imutável
        f.retorno = "editado"
        f.save()


@pytest.mark.django_db
def test_followup_por_item_atualiza_previsao_do_item(api_como, comprador):
    p = criar_pedido(comprador)
    item = p.itens.get()
    nova = (hoje() + timedelta(days=20)).isoformat()
    r = api_como(comprador).post(f"/api/pedidos/{p.pk}/followups/", {
        "canal": "WHATSAPP", "retorno": "Item 1 vai atrasar", "previsao_nova": nova, "justificativa": "Transporte",
        "itens": [str(item.pk)]}, format="json")
    assert r.status_code == 201, r.data
    item.refresh_from_db()
    assert item.previsao_interna.isoformat() == nova


@pytest.mark.django_db
def test_comprador_nao_registra_followup_em_pedido_de_outro(api_como, comprador, criar_usuario):
    p = criar_pedido(criar_usuario("maria@empresa.com.br"))
    r = api_como(comprador).post(f"/api/pedidos/{p.pk}/followups/", {"canal": "EMAIL", "retorno": "x"}, format="json")
    assert r.status_code == 403


# ---------------- recebimento e conferência ----------------
@pytest.mark.django_db
def test_recebimento_fisico_marca_entrega_sem_nf(api_como, comprador, criar_usuario):
    p = criar_pedido(comprador)
    item = p.itens.get()
    api = api_como(comprador)
    r = api.post(f"/api/pedidos/{p.pk}/recebimentos/", {"item": str(item.pk), "quantidade": "10",
                                                         "data_recebimento": hoje().isoformat()}, format="json")
    assert r.status_code == 201, r.data
    p.refresh_from_db()
    assert p.status_entrega == "ENTREGUE" and p.status_nf == "NAO_LANCADA"
    r = api.post(f"/api/pedidos/{p.pk}/recebimentos/", {"item": str(item.pk), "quantidade": "1",
                                                         "data_recebimento": hoje().isoformat()}, format="json")
    assert r.status_code == 400  # ultrapassaria o pedido


def _nota(p, qtd="10", preco="5", unidade="SC", confirmada=True, numero="NF1"):
    n = NotaFiscalEntrada.objects.create(codigo_sankhya=f"nf-{numero}", numero=numero, confirmada=confirmada,
                                         data_entrada=hoje())
    item = p.itens.get()
    return NotaFiscalItem.objects.create(codigo_sankhya=f"nf-{numero}-1", nota=n, sequencia=1, produto=item.produto,
                                         unidade=unidade, quantidade=Decimal(qtd), valor_unitario=Decimal(preco),
                                         pedido_item=item, pedido=p, quantidade_atendida=Decimal(qtd))


@pytest.mark.django_db
def test_conferencia_detecta_preco_quantidade_e_unidade(comprador):
    p = criar_pedido(comprador)
    _nota(p, qtd="12", preco="5.50", unidade="UN")
    tipos = {c.split(":")[0] for c in servicos.conferir_pedido(p)}
    assert tipos == {"QTD_NF_MAIOR", "PRECO_DIFERENTE", "UNIDADE_DIFERENTE"}
    assert Divergencia.objects.filter(status="ABERTA").count() == 3
    servicos.conferir_pedido(p)  # rodar de novo não duplica
    assert Divergencia.objects.filter(status="ABERTA").count() == 3


@pytest.mark.django_db
def test_divergencia_corrigida_no_erp_e_resolvida_e_justificada_nao_reabre(comprador):
    p = criar_pedido(comprador)
    nfi = _nota(p, preco="6")
    servicos.conferir_pedido(p)
    d = Divergencia.objects.get()
    servicos.justificar_divergencia(d, comprador, "Reajuste acordado por e-mail")
    servicos.conferir_pedido(p)
    assert Divergencia.objects.filter(status="ABERTA").count() == 0
    NotaFiscalItem.objects.filter(pk=nfi.pk).update(valor_unitario=Decimal("9"))
    servicos.conferir_pedido(p)
    assert Divergencia.objects.filter(status="ABERTA").count() == 0  # mesma chave já justificada


@pytest.mark.django_db
def test_nf_confirmada_muda_status_nf(comprador):
    p = criar_pedido(comprador)
    _nota(p)
    servicos.atualizar_pedido(p)
    p.refresh_from_db()
    assert p.status_nf == "LANCADA" and p.data_lancamento_nf == hoje()


# ---------------- avisos ----------------
@pytest.mark.django_db
def test_aviso_vai_para_o_comprador_e_resolve_com_followup(api_como, comprador, coordenador):
    p = criar_pedido(comprador, prev_dias=-3)
    servicos.atualizar_pedido(p)
    alertas.gerar_alertas()
    a = Alerta.objects.get(tipo="PEDIDO_ATRASADO")
    assert a.responsavel == comprador and a.critico
    n = Notificacao.objects.get(usuario=comprador, alerta=a)
    assert n.imediata
    nova = (hoje() + timedelta(days=4)).isoformat()
    api_como(comprador).post(f"/api/pedidos/{p.pk}/followups/", {"canal": "TELEFONE", "retorno": "Nova data",
                             "previsao_nova": nova, "justificativa": "Greve"}, format="json")
    a.refresh_from_db()
    assert a.estado == "RESOLVIDO"


@pytest.mark.django_db
def test_followup_vencido_gera_aviso(comprador):
    p = criar_pedido(comprador)
    PedidoCompra.objects.filter(pk=p.pk).update(proximo_followup=hoje() - timedelta(days=1))
    alertas.gerar_alertas()
    assert Alerta.objects.filter(tipo="FOLLOWUP_VENCIDO", responsavel=comprador, estado="ABERTO").exists()
    alertas.gerar_alertas()  # não duplica
    assert Alerta.objects.filter(tipo="FOLLOWUP_VENCIDO").count() == 1


@pytest.mark.django_db
def test_pedido_sem_comprador_avisa_coordenador(coordenador):
    p = criar_pedido(None, prev_dias=-1)
    alertas.gerar_alertas()
    assert Notificacao.objects.filter(usuario=coordenador, titulo__startswith="[Sem responsável]").exists()


@pytest.mark.django_db
def test_lembrete_e_escalonamento_em_dias_uteis(comprador, coordenador):
    p = criar_pedido(comprador, prev_dias=-1)
    alertas.gerar_alertas()
    a = Alerta.objects.get(tipo="PEDIDO_ATRASADO")
    criado = hoje()
    alertas.lembrar_e_escalonar(hoje=somar_dias_uteis(criado, 1))
    a.refresh_from_db()
    assert a.estado == "ABERTO" and a.ultimo_lembrete_em
    assert Notificacao.objects.filter(usuario=comprador, titulo__startswith="Lembrete").exists()
    alertas.lembrar_e_escalonar(hoje=somar_dias_uteis(criado, 2))
    a.refresh_from_db()
    assert a.estado == "ESCALADO"
    assert Notificacao.objects.filter(usuario=coordenador, titulo__startswith="[Escalado]").exists()
    assert p.pk == a.pedido_id


@pytest.mark.django_db
def test_ciente_para_lembrete_e_adiar_exige_motivo(api_como, comprador):
    criar_pedido(comprador, prev_dias=-1)
    alertas.gerar_alertas()
    a = Alerta.objects.get(tipo="PEDIDO_ATRASADO")
    api = api_como(comprador)
    assert api.post(f"/api/avisos/{a.pk}/ciente/").data["estado"] == "CIENTE"
    amanha = (hoje() + timedelta(days=3)).isoformat()
    assert api.post(f"/api/avisos/{a.pk}/adiar/", {"ate": amanha, "motivo": ""}, format="json").status_code == 400
    r = api.post(f"/api/avisos/{a.pk}/adiar/", {"ate": amanha, "motivo": "Aguardando retorno da obra"}, format="json")
    assert r.status_code == 200 and [e["tipo"] for e in r.data["eventos"]] == ["DISPARO", "CIENTE", "ADIAMENTO"]


@pytest.mark.django_db
def test_comprador_so_ve_os_proprios_avisos(api_como, comprador, criar_usuario):
    criar_pedido(criar_usuario("maria@empresa.com.br"), prev_dias=-1)
    alertas.gerar_alertas()
    assert api_como(comprador).get("/api/avisos/").data["count"] == 0


@pytest.mark.django_db
def test_emails_imediatos_e_resumo_diario(comprador, settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    criar_pedido(comprador, prev_dias=-1)
    criar_pedido(comprador, "V2", prev_dias=1)
    alertas.gerar_alertas()
    assert alertas.enviar_emails_imediatos() == 1  # só o atrasado é crítico
    assert alertas.enviar_emails_imediatos() == 0
    assert alertas.enviar_resumo_diario() == 1
    assert "Resumo diário" in mail.outbox[-1].subject and "V2" in mail.outbox[-1].body


@pytest.mark.django_db
def test_sino_de_notificacoes(api_como, comprador):
    alertas.notificar(comprador.pk, "Teste")
    api = api_como(comprador)
    assert api.get("/api/notificacoes/contagem/").data["nao_lidas"] == 1
    api.post("/api/notificacoes/ler_todas/")
    assert api.get("/api/notificacoes/contagem/").data["nao_lidas"] == 0


# ---------------- Minha fila e configuração ----------------
@pytest.mark.django_db
def test_minha_fila_ordena_por_criticidade(api_como, comprador):
    a = criar_pedido(comprador, "M1", prev_dias=30)
    b = criar_pedido(comprador, "C1", prev_dias=-10)
    for p in (a, b):
        servicos.atualizar_pedido(p)
    d = api_como(comprador).get("/api/minha-fila/").data
    assert [p["numero"] for p in d["followups_hoje"]] == ["C1", "M1"]


@pytest.mark.django_db
def test_comprador_nao_ve_fila_de_outro_nem_altera_regras(api_como, comprador, coordenador):
    api = api_como(comprador)
    assert api.get("/api/minha-fila/", {"comprador": coordenador.pk}).status_code == 403
    assert api.patch("/api/acompanhamento/configuracao/", {"dias_lembrete": 3}, format="json").status_code == 403
    r = api_como(coordenador).patch("/api/acompanhamento/configuracao/", {"dias_lembrete": 3}, format="json")
    assert r.status_code == 200 and r.data["configuracao"]["dias_lembrete"] == 3


@pytest.mark.django_db
def test_painel_de_desempenho(api_como, comprador, coordenador):
    p = criar_pedido(comprador)
    servicos.registrar_followup(p, comprador, canal="TELEFONE", retorno="ok")
    d = api_como(coordenador).get("/api/indicadores/desempenho/").data
    linha = next(x for x in d["compradores"] if x["usuario"] == comprador.pk)
    assert linha["followups_registrados"] == 1 and linha["qualidade_followup_pct"] == 100.0
    assert linha["followups_em_dia_pct"] == 100.0
    proprio = api_como(comprador).get("/api/indicadores/desempenho/").data
    assert [x["usuario"] for x in proprio["compradores"]] == [comprador.pk]


# ---------------- importação de notas de entrada ----------------
class ClienteFiltro:
    """Cliente falso que respeita os filtros CODTIPOPER IN (...) e NUNOTA IN (...)."""

    def __init__(self, dados):
        self.dados = dados

    def carregar_todos(self, entidade, campos, criterio=None, parametros=None, **_):
        regs = self.dados.get(entidade, [])
        for campo in ("CODTIPOPER", "NUNOTA"):
            m = re.search(rf"this\.{campo} IN \(([^)]*)\)", criterio or "")
            if m:
                valores = {v.strip() for v in m.group(1).split(",")}
                regs = [r for r in regs if r.get(campo) in valores]
        return iter(regs)


@pytest.mark.django_db
def test_importa_nota_de_entrada_ligada_ao_pedido_e_confere(criar_usuario):
    criar_usuario("joao@empresa.com.br", codigo_sankhya="7")
    dados = {
        "Parceiro": [{"CODPARC": "50", "NOMEPARC": "Aço Forte", "ATIVO": "S"}],
        "Produto": [{"CODPROD": "10", "DESCRPROD": "Cimento", "CODVOL": "SC", "ATIVO": "S"}],
        "CabecalhoNota": [
            {"NUNOTA": "9001", "NUMNOTA": "10", "CODPARC": "50", "CODTIPOPER": "110", "DTNEG": "01/12/2026",
             "VLRNOTA": "1000", "CODVEND": "7", "STATUSNOTA": "L"},
            {"NUNOTA": "9500", "NUMNOTA": "777", "CODPARC": "50", "CODTIPOPER": "201", "DTNEG": "05/12/2026",
             "VLRNOTA": "1100", "STATUSNOTA": "L"},
        ],
        "ItemNota": [
            {"NUNOTA": "9001", "SEQUENCIA": "1", "CODPROD": "10", "CODVOL": "SC", "QTDNEG": "100", "QTDENTREGUE": "100",
             "VLRUNIT": "10", "VLRTOT": "1000"},
            {"NUNOTA": "9500", "SEQUENCIA": "1", "CODPROD": "10", "CODVOL": "SC", "QTDNEG": "100", "VLRUNIT": "11",
             "VLRTOT": "1100"},
        ],
        "CompraVendavariosPedido": [
            {"NUNOTA": "9500", "SEQUENCIA": "1", "NUNOTAORIG": "9001", "SEQUENCIAORIG": "1", "QTDATENDIDA": "100"},
        ],
    }
    exs = importacao.importar_varios(["fornecedores", "produtos", "pedidos", "notas_entrada"], cliente=ClienteFiltro(dados))
    assert all(e.situacao == "SUCESSO" for e in exs), [(e.entidade, e.mensagem) for e in exs]
    assert PedidoCompra.objects.count() == 1  # a nota não vira pedido
    p = PedidoCompra.objects.get()
    assert p.status_entrega == "ENTREGUE" and p.status_nf == "LANCADA"
    nfi = NotaFiscalItem.objects.get()
    assert nfi.pedido == p and nfi.pedido_item.sequencia == 1
    d = Divergencia.objects.get()
    assert d.tipo == "PRECO_DIFERENTE" and d.responsavel.email == "joao@empresa.com.br"
    assert Alerta.objects.filter(tipo="DIVERGENCIA", responsavel=d.responsavel).exists()
