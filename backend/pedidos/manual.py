"""Pedidos cadastrados à mão (origem MANUAL), para usar o sistema sem o Sankhya.

O pedido manual passa pelo mesmo acompanhamento do importado: criticidade,
fila de follow-up, entregas, conferência pedido × NF e avisos. Só o pedido
manual pode ser editado, aprovado ou receber nota por aqui; o que vem do
Sankhya continua somente leitura.
"""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from core import contexto
from core.models import OrigemDado

from .models import (
    NotaFiscalEntrada, NotaFiscalItem, PedidoCompra, PedidoItem, StatusAprovacao, StatusEntrega,
)

CAMPOS_CABECALHO = (
    "numero", "empresa", "fornecedor", "projeto", "centro_custo", "condicao_pagamento", "comprador",
    "data_emissao", "data_prevista_erp", "observacoes_erp",
)


def _garantir_manual(pedido: PedidoCompra):
    if pedido.origem != OrigemDado.MANUAL:
        raise ValidationError("Este pedido veio do Sankhya e não pode ser alterado por aqui.")


def proximo_numero() -> str:
    """Número sequencial para pedido manual quando o usuário não informa um."""
    maior = 0
    for n in PedidoCompra.objects.filter(origem=OrigemDado.MANUAL).values_list("numero", flat=True):
        if n.isdigit():
            maior = max(maior, int(n))
    return str(maior + 1)


def salvar_pedido(dados: dict, itens: list[dict], usuario, pedido: PedidoCompra | None = None) -> PedidoCompra:
    criando = pedido is None
    if not criando:
        _garantir_manual(pedido)
        if pedido.status_aprovacao != StatusAprovacao.AGUARDANDO:
            raise ValidationError("Só dá para editar o pedido enquanto ele aguarda aprovação.")
        if any(i.quantidade_atendida > 0 for i in pedido.itens.all()):
            raise ValidationError("Este pedido já tem recebimento ou nota; os itens não podem mais mudar.")
    if not dados.get("fornecedor"):
        raise ValidationError({"fornecedor": "Escolha o fornecedor."})
    with transaction.atomic():
        if criando:
            pedido = PedidoCompra(origem=OrigemDado.MANUAL, status_aprovacao=StatusAprovacao.AGUARDANDO)
        for campo in CAMPOS_CABECALHO:
            if campo in dados:
                setattr(pedido, campo, dados[campo])
        pedido.numero = (pedido.numero or "").strip() or proximo_numero()
        if not pedido.data_emissao:
            pedido.data_emissao = timezone.localdate()
        if criando and not pedido.comprador_id:
            pedido.comprador = usuario
        if "comprador" in dados and pedido.comprador_id != getattr(usuario, "pk", None):
            pedido.comprador_definido_manualmente = True
        pedido.save()

        anteriores = list(pedido.itens.all())
        for i, antigo in enumerate(anteriores, start=1):
            antigo.sequencia = 100000 + i  # libera as sequências 1..n (restrição única pedido + sequência)
            antigo.save()
        por_id = {str(i.pk): i for i in anteriores}
        if not itens:
            raise ValidationError({"itens": "Inclua ao menos um item."})
        mantidos = set()
        for seq, d in enumerate(itens, start=1):
            qtd = Decimal(d["quantidade_pedida"])
            if qtd <= 0:
                raise ValidationError({"itens": f"Item {seq}: a quantidade deve ser maior que zero."})
            unit = Decimal(d.get("valor_unitario") or 0)
            if unit < 0:
                raise ValidationError({"itens": f"Item {seq}: o valor unitário não pode ser negativo."})
            produto = d.get("produto")
            descricao = (d.get("descricao") or "").strip() or (produto.descricao if produto else "")
            if not descricao:
                raise ValidationError({"itens": f"Item {seq}: escolha um produto ou escreva a descrição."})
            item = por_id.get(str(d.get("id") or "")) or PedidoItem(pedido=pedido, origem=OrigemDado.MANUAL)
            item.sequencia = seq
            item.produto = produto
            item.descricao = descricao
            item.unidade = (d.get("unidade") or "").strip() or (produto.unidade if produto else "")
            item.quantidade_pedida = qtd
            item.valor_unitario = unit
            item.valor_total = (qtd * unit).quantize(Decimal("0.01"))
            item.previsao_interna = d.get("previsao_interna")
            item.cancelado = False
            item.save()
            mantidos.add(item.pk)
        for antigo in anteriores:
            if antigo.pk not in mantidos:
                # Registros não são apagados: o item retirado fica cancelado, fora da lista de entrega.
                antigo.cancelado = True
                antigo.save()
        pedido.valor_total = sum((i.valor_total for i in pedido.itens.filter(cancelado=False)), Decimal("0"))
        pedido.fluxo = pedido.calcular_fluxo()
        pedido.save()
    _acompanhar(pedido)
    pedido.refresh_from_db()
    return pedido


def mudar_situacao(pedido: PedidoCompra, acao: str, motivo: str = "") -> PedidoCompra:
    """Aprovação feita no próprio sistema (sem o Sankhya): aprovar, reprovar, cancelar ou reabrir."""
    _garantir_manual(pedido)
    S = StatusAprovacao
    motivo = (motivo or "").strip()
    destinos = {"aprovar": S.APROVADO, "reprovar": S.REPROVADO, "cancelar": S.CANCELADO, "reabrir": S.AGUARDANDO}
    if acao not in destinos:
        raise ValidationError("Ação inválida.")
    novo = destinos[acao]
    if acao == "aprovar" and pedido.status_aprovacao != S.AGUARDANDO:
        raise ValidationError("Só um pedido aguardando aprovação pode ser aprovado.")
    if acao in ("reprovar", "cancelar") and not motivo:
        raise ValidationError({"motivo": "Informe o motivo."})
    if acao == "reabrir" and pedido.status_aprovacao == S.AGUARDANDO:
        raise ValidationError("O pedido já está aguardando aprovação.")
    if acao in ("reprovar", "reabrir") and any(i.quantidade_atendida > 0 for i in pedido.itens.all()):
        raise ValidationError("O pedido já tem recebimento ou nota.")
    textos = {"aprovar": "Pedido aprovado", "reprovar": "Pedido reprovado", "cancelar": "Pedido cancelado",
              "reabrir": "Pedido reaberto para aprovação"}
    with transaction.atomic(), contexto.motivo(motivo or textos[acao]):
        pedido.status_aprovacao = novo
        pedido.data_aprovacao = timezone.now() if novo == S.APROVADO else None
        pedido.save()
    _acompanhar(pedido)
    pedido.refresh_from_db()
    return pedido


def lancar_nota(pedido: PedidoCompra, numero: str, data_entrada, itens: list[dict], usuario) -> NotaFiscalEntrada:
    """Nota fiscal de entrada digitada à mão: dá baixa nas quantidades dos itens do pedido."""
    _garantir_manual(pedido)
    if pedido.status_aprovacao != StatusAprovacao.APROVADO:
        raise ValidationError("Lance a nota só depois de o pedido ser aprovado.")
    numero = (numero or "").strip()
    if not numero:
        raise ValidationError({"numero": "Informe o número da nota."})
    if data_entrada > timezone.localdate():
        raise ValidationError({"data_entrada": "A data de entrada não pode ser futura."})
    linhas = [l for l in itens if Decimal(l.get("quantidade") or 0) > 0]
    if not linhas:
        raise ValidationError({"itens": "Informe a quantidade de ao menos um item."})
    with transaction.atomic():
        nota = NotaFiscalEntrada.objects.create(
            origem=OrigemDado.MANUAL, numero=numero, fornecedor=pedido.fornecedor, data_entrada=data_entrada,
            confirmada=True,
        )
        total = Decimal("0")
        for seq, l in enumerate(linhas, start=1):
            item = pedido.itens.select_for_update().filter(pk=l["item"], cancelado=False).first()
            if item is None:
                raise ValidationError({"itens": "Item não pertence a este pedido."})
            qtd = Decimal(l["quantidade"])
            if item.quantidade_entregue + qtd > item.quantidade_pedida:
                raise ValidationError(
                    {"itens": f"{item.descricao}: a nota ({item.quantidade_entregue + qtd}) passaria do "
                              f"pedido ({item.quantidade_pedida})."}
                )
            unit = Decimal(l.get("valor_unitario") if l.get("valor_unitario") not in (None, "") else item.valor_unitario)
            NotaFiscalItem.objects.create(
                origem=OrigemDado.MANUAL, nota=nota, sequencia=seq, produto=item.produto, unidade=item.unidade,
                quantidade=qtd, valor_unitario=unit, pedido_item=item, pedido=pedido, quantidade_atendida=qtd,
            )
            with contexto.motivo(f"NF {numero} lançada"):
                item.quantidade_entregue += qtd
                item.save()
            total += (qtd * unit).quantize(Decimal("0.01"))
        nota.valor_total = total
        nota.save()
    _acompanhar(pedido)
    return nota


def _acompanhar(pedido: PedidoCompra):
    from sankhya.importacao import acompanhar

    acompanhar([pedido])
    p = PedidoCompra.objects.prefetch_related("itens").get(pk=pedido.pk)
    entrega = p.calcular_status_entrega()
    if entrega != p.status_entrega:
        p.status_entrega = entrega
        if entrega == StatusEntrega.ENTREGUE and not p.data_entrega_efetiva:
            p.data_entrega_efetiva = timezone.localdate()
        p.save()
