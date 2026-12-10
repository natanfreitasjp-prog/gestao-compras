from datetime import timedelta

from django.db.models import Q
from django.db.models.functions import Coalesce
from django.utils import timezone

from .models import StatusAprovacao, StatusEntrega

ENCERRADOS = [StatusAprovacao.CANCELADO, StatusAprovacao.REPROVADO]


def com_previsao(qs):
    return qs.annotate(previsao=Coalesce("previsao_interna", "data_prevista_erp"))


def atrasados(qs):
    hoje = timezone.localdate()
    return com_previsao(qs).filter(previsao__lt=hoje).exclude(status_entrega=StatusEntrega.ENTREGUE).exclude(
        status_aprovacao__in=ENCERRADOS
    )


def vencendo(qs, dias=3):
    hoje = timezone.localdate()
    return com_previsao(qs).filter(previsao__gte=hoje, previsao__lte=hoje + timedelta(days=dias)).exclude(
        status_entrega=StatusEntrega.ENTREGUE
    ).exclude(status_aprovacao__in=ENCERRADOS)


def aplicar(qs, params, usuario):
    p = params
    if p.get("busca"):
        b = p["busca"].strip()
        qs = qs.filter(
            Q(numero__icontains=b) | Q(codigo_sankhya=b) | Q(fornecedor__razao_social__icontains=b)
            | Q(fornecedor__nome_fantasia__icontains=b) | Q(fornecedor__cnpj__icontains=b)
            | Q(itens__descricao__icontains=b)
        ).distinct()
    for campo in ("status_aprovacao", "status_entrega", "status_nf"):
        if p.get(campo):
            qs = qs.filter(**{f"{campo}__in": p[campo].split(",")})
    comprador = p.get("comprador")
    if comprador == "meus":
        qs = qs.filter(comprador=usuario)
    elif comprador == "sem":
        qs = qs.filter(comprador__isnull=True)
    elif comprador:
        qs = qs.filter(comprador_id=comprador)
    for campo, chave in (("fornecedor_id", "fornecedor"), ("projeto_id", "projeto"), ("top_codigo", "top"), ("fluxo", "fluxo")):
        if p.get(chave):
            qs = qs.filter(**{campo: p[chave]})
    if p.get("de"):
        qs = qs.filter(data_emissao__gte=p["de"])
    if p.get("ate"):
        qs = qs.filter(data_emissao__lte=p["ate"])
    if p.get("situacao") == "atrasados":
        qs = atrasados(qs)
    elif p.get("situacao") == "vencendo":
        qs = vencendo(qs)
    elif p.get("situacao") == "aguardando_nf":
        qs = qs.filter(status_entrega=StatusEntrega.ENTREGUE, status_nf="NAO_LANCADA")
    elif p.get("situacao") == "em_andamento":
        qs = qs.filter(status_aprovacao=StatusAprovacao.APROVADO).exclude(status_entrega=StatusEntrega.ENTREGUE)
    elif p.get("situacao") == "abertos":
        qs = qs.exclude(status_entrega=StatusEntrega.ENTREGUE).exclude(status_aprovacao__in=ENCERRADOS)
    return qs
