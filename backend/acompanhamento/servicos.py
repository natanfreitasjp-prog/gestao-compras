"""Regras de acompanhamento: criticidade, follow-up, recebimento físico,
conferência pedido × recebimento × NF."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from core import contexto
from pedidos.models import (
    Criticidade, PedidoCompra, PedidoItem, StatusAprovacao, StatusEntrega, StatusNF,
)

from .models import (
    Configuracao, Divergencia, Followup, RecebimentoFisico, RegraFrequencia, dias_uteis_entre, somar_dias_uteis,
)

ORDEM_NIVEL = [Criticidade.BAIXA, Criticidade.MEDIA, Criticidade.ALTA, Criticidade.CRITICA]


def _subir(nivel, minimo):
    return max(nivel, minimo, key=ORDEM_NIVEL.index)


# ---------------- criticidade ----------------
def calcular_criticidade(p: PedidoCompra, cfg: Configuracao | None = None, hoje: date | None = None) -> str:
    """Considera prazo, status, impacto (material essencial para obra) e urgência
    (fornecedor sem retorno). O coordenador pode sobrescrever manualmente."""
    cfg = cfg or Configuracao.atual()
    hoje = hoje or timezone.localdate()
    if p.encerrado:
        return Criticidade.BAIXA
    prev = p.previsao_vigente
    itens = list(p.itens.all())
    essencial = any(i.produto_id and i.produto.essencial_obra and i.saldo > 0 for i in itens)

    nivel = Criticidade.MEDIA
    if prev and prev < hoje:
        atraso = dias_uteis_entre(prev, hoje)
        nivel = Criticidade.CRITICA if (essencial or atraso >= cfg.dias_atraso_critico) else Criticidade.ALTA
    elif prev and dias_uteis_entre(hoje, prev) <= cfg.dias_aviso_vencimento:
        nivel = Criticidade.ALTA
    elif essencial and p.status_aprovacao == StatusAprovacao.APROVADO and not prev:
        nivel = Criticidade.CRITICA  # material essencial sem previsão de entrega

    if p.status_aprovacao == StatusAprovacao.AGUARDANDO and p.data_emissao:
        if dias_uteis_entre(p.data_emissao, hoje) > cfg.dias_aprovacao_parada:
            nivel = _subir(nivel, Criticidade.ALTA)

    # Fornecedor sem retorno nos dois últimos contatos
    ultimos = list(p.followups.order_by("-registrado_em").values_list("fornecedor_retornou", flat=True)[:2])
    if len(ultimos) == 2 and not any(ultimos):
        nivel = _subir(nivel, Criticidade.CRITICA if prev and prev < hoje else Criticidade.ALTA)
    return nivel


def atualizar_pedido(p: PedidoCompra, cfg: Configuracao | None = None) -> bool:
    """Recalcula entrega, NF e criticidade. Retorna True se algo mudou."""
    p = PedidoCompra.objects.prefetch_related("itens__produto").get(pk=p.pk)
    mudou = False
    entrega = p.calcular_status_entrega()
    if entrega != p.status_entrega:
        p.status_entrega, mudou = entrega, True
        if entrega == StatusEntrega.ENTREGUE and not p.data_entrega_efetiva:
            p.data_entrega_efetiva = timezone.localdate()
    notas = p.itens_nf.filter(nota__confirmada=True).select_related("nota")
    nf = StatusNF.LANCADA if notas.exists() else StatusNF.NAO_LANCADA
    if nf != p.status_nf:
        p.status_nf, mudou = nf, True
        p.data_lancamento_nf = min((n.nota.data_entrada for n in notas if n.nota.data_entrada), default=None)
    crit = calcular_criticidade(p, cfg)
    if crit != p.criticidade:
        p.criticidade, mudou = crit, True
    if p.proximo_followup is None and not p.encerrado:
        p.proximo_followup, mudou = timezone.localdate(), True  # nunca acompanhado: entra na fila hoje
    if mudou:
        with contexto.contexto_sistema("Regras do sistema", sincronizacao_erp=True):
            p.save()
    return mudou


def definir_criticidade_manual(p: PedidoCompra, nivel: str, motivo: str):
    if nivel and nivel not in Criticidade.values:
        raise ValidationError("Nível de criticidade inválido.")
    if not motivo.strip():
        raise ValidationError("Informe o motivo da alteração de criticidade.")
    with transaction.atomic(), contexto.motivo(motivo):
        p.criticidade_manual = nivel
        p.save()


# ---------------- follow-up ----------------
def registrar_followup(p: PedidoCompra, usuario, *, canal, retorno, fornecedor_retornou=True, dificuldade="",
                       previsao_nova=None, justificativa="", proxima_data=None, itens=()) -> Followup:
    if not retorno.strip():
        raise ValidationError({"retorno": "Descreva o contato/retorno."})
    previsao_anterior = p.previsao_vigente
    if previsao_nova and previsao_nova != previsao_anterior and not justificativa.strip():
        raise ValidationError({"justificativa": "Informe a justificativa da nova previsão de entrega."})
    hoje = timezone.localdate()
    if proxima_data and proxima_data < hoje:
        raise ValidationError({"proxima_data": "A próxima data de acompanhamento não pode estar no passado."})
    nivel = p.criticidade_vigente or Criticidade.MEDIA
    if not proxima_data and not p.encerrado:
        proxima_data = somar_dias_uteis(hoje, RegraFrequencia.dias(nivel))

    with transaction.atomic():
        f = Followup.objects.create(
            pedido=p, usuario=usuario, canal=canal, retorno=retorno.strip(), fornecedor_retornou=fornecedor_retornou,
            dificuldade=dificuldade.strip(), previsao_anterior=previsao_anterior,
            previsao_nova=previsao_nova if previsao_nova != previsao_anterior else None,
            justificativa=justificativa.strip(), proxima_data=proxima_data, criticidade_no_registro=nivel,
        )
        if itens:
            validos = list(p.itens.filter(pk__in=itens))
            f.itens.set(validos)
            if previsao_nova:
                for item in validos:
                    PedidoItem.objects.filter(pk=item.pk).update(previsao_interna=previsao_nova)
        with contexto.motivo(justificativa.strip() or "Follow-up registrado"):
            if previsao_nova and previsao_nova != previsao_anterior and not itens:
                p.previsao_interna = previsao_nova
            elif previsao_nova and itens:
                # previsão do pedido = a mais tardia entre os itens com saldo
                datas = [i.previsao_interna for i in p.itens.all() if i.saldo > 0 and i.previsao_interna]
                p.previsao_interna = max(datas + [previsao_nova])
            p.proximo_followup = proxima_data
            p.ultimo_followup_em = timezone.now()
            p.save()
    atualizar_pedido(p)
    from .alertas import resolver_alertas_do_pedido

    resolver_alertas_do_pedido(p)
    return f


# ---------------- recebimento físico ----------------
def registrar_recebimento(item: PedidoItem, usuario, quantidade: Decimal, data_recebimento: date, observacao=""):
    if quantidade <= 0:
        raise ValidationError({"quantidade": "Informe uma quantidade maior que zero."})
    if data_recebimento > timezone.localdate():
        raise ValidationError({"data_recebimento": "A data de recebimento não pode ser futura."})
    total = item.quantidade_recebida_fisica + quantidade
    if total > item.quantidade_pedida:
        raise ValidationError({"quantidade": f"Recebido ({total}) ultrapassaria o pedido ({item.quantidade_pedida})."})
    with transaction.atomic():
        r = RecebimentoFisico.objects.create(
            item=item, quantidade=quantidade, data_recebimento=data_recebimento, usuario=usuario, observacao=observacao
        )
        with contexto.motivo(observacao or "Recebimento físico registrado"):
            item.quantidade_recebida_fisica = total
            item.save()
    atualizar_pedido(item.pedido)
    conferir_pedido(item.pedido)
    return r


# ---------------- conferência pedido × recebimento × NF ----------------
def _abrir(tipo, pedido, chave, esperado="", encontrado="", item=None, nota=None):
    if Divergencia.objects.filter(chave=chave, status=Divergencia.Status.ABERTA).exists():
        return None
    if Divergencia.objects.filter(chave=chave, status=Divergencia.Status.JUSTIFICADA).exists():
        return None  # já justificada: não reabre a mesma situação
    return Divergencia.objects.create(
        tipo=tipo, pedido=pedido, item=item, nota=nota, chave=chave[:120], esperado=str(esperado)[:120],
        encontrado=str(encontrado)[:120], responsavel_id=pedido.comprador_id,
    )


def conferir_pedido(p: PedidoCompra, cfg: Configuracao | None = None) -> list[str]:
    """Gera divergências abertas e encerra (RESOLVIDA) as que deixaram de existir."""
    cfg = cfg or Configuracao.atual()
    T = Divergencia.Tipo
    ativas: set[str] = set()
    tol = Decimal(cfg.tolerancia_preco_pct) / Decimal(100)

    for item in p.itens.prefetch_related("itens_nf__nota").all():
        nf_itens = [n for n in item.itens_nf.all() if n.nota.confirmada]
        qtd_nf = sum((n.quantidade_atendida or n.quantidade for n in nf_itens), Decimal("0"))
        if qtd_nf > item.quantidade_pedida:
            ch = f"{T.QTD_NF_MAIOR}:{item.pk}"
            ativas.add(ch)
            _abrir(T.QTD_NF_MAIOR, p, ch, item.quantidade_pedida, qtd_nf, item=item)
        for n in nf_itens:
            if item.valor_unitario and abs(n.valor_unitario - item.valor_unitario) > item.valor_unitario * tol:
                ch = f"{T.PRECO_DIFERENTE}:{n.pk}"
                ativas.add(ch)
                _abrir(T.PRECO_DIFERENTE, p, ch, item.valor_unitario, n.valor_unitario, item=item, nota=n.nota)
            if n.unidade and item.unidade and n.unidade != item.unidade:
                ch = f"{T.UNIDADE_DIFERENTE}:{n.pk}"
                ativas.add(ch)
                _abrir(T.UNIDADE_DIFERENTE, p, ch, item.unidade, n.unidade, item=item, nota=n.nota)
        # recebido fisicamente, sem NF há mais de N dias úteis
        if item.quantidade_recebida_fisica > item.quantidade_entregue:
            ultimo = item.recebimentos.order_by("-data_recebimento").first()
            if ultimo and dias_uteis_entre(ultimo.data_recebimento, timezone.localdate()) > cfg.dias_nf_pendente:
                ch = f"{T.RECEBIDO_SEM_NF}:{item.pk}"
                ativas.add(ch)
                _abrir(T.RECEBIDO_SEM_NF, p, ch, item.quantidade_recebida_fisica, item.quantidade_entregue, item=item)

    # produto na NF vinculada ao pedido que não existe no pedido
    from pedidos.models import NotaFiscalItem

    notas_do_pedido = NotaFiscalItem.objects.filter(pedido=p).values_list("nota_id", flat=True)
    for n in NotaFiscalItem.objects.filter(nota_id__in=notas_do_pedido, pedido_item__isnull=True).select_related("produto", "nota"):
        produtos_pedido = set(p.itens.values_list("produto_id", flat=True))
        if n.produto_id not in produtos_pedido:
            ch = f"{T.PRODUTO_NAO_PEDIDO}:{n.pk}:{p.pk}"
            ativas.add(ch)
            _abrir(T.PRODUTO_NAO_PEDIDO, p, ch, "", str(n.produto or "?"), nota=n.nota)

    # o que estava aberto e não existe mais foi corrigido no ERP
    for d in p.divergencias.filter(status=Divergencia.Status.ABERTA).exclude(chave__in=ativas):
        d.status, d.encerrada_em = Divergencia.Status.RESOLVIDA, timezone.now()
        d.justificativa = "Corrigida no Sankhya (detectado na sincronização)."
        d.save()
    return sorted(ativas)


def justificar_divergencia(d: Divergencia, usuario, justificativa: str):
    if not justificativa.strip():
        raise ValidationError({"justificativa": "Informe a justificativa."})
    if d.status != Divergencia.Status.ABERTA:
        raise ValidationError("Esta divergência já foi encerrada.")
    d.status, d.justificativa = Divergencia.Status.JUSTIFICADA, justificativa.strip()
    d.encerrada_em, d.encerrada_por = timezone.now(), usuario
    d.save()
    from core.models import Auditoria

    Auditoria.registrar(
        modulo="pedidos", entidade="divergencia", registro_id=d.pk, acao=Auditoria.Acao.ALTERACAO,
        campo="status", anterior="ABERTA", novo="JUSTIFICADA", descricao=f"{d.get_tipo_display()} · pedido {d.pedido.numero}",
        motivo=justificativa.strip(),
    )
