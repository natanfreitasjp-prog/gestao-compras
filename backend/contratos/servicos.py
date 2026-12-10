"""Regras de contratos e locações: cadastro, itens locados, devolução,
eventos da linha do tempo, renovação, reajuste e encerramento."""

from __future__ import annotations

from datetime import date

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from core import contexto

from .models import Contrato, ContratoEvento, LocacaoItem

EV = ContratoEvento.Tipo


def pode_editar(c: Contrato, usuario) -> bool:
    """Coordenador (contratos.ver_todos) edita todos; comprador, os seus."""
    return usuario.tem_permissao("contratos.ver_todos") or c.responsavel_id == usuario.pk


def garantir_edicao(c: Contrato, usuario):
    if not pode_editar(c, usuario):
        raise PermissionDenied("Somente o responsável ou o coordenador pode alterar este contrato.")


def _validar_datas(inicio, fim, data_reajuste=None):
    if inicio and fim and fim < inicio:
        raise ValidationError({"fim": "O fim não pode ser antes do início."})
    if data_reajuste and inicio and data_reajuste < inicio:
        raise ValidationError({"data_reajuste": "O reajuste não pode ser antes do início."})


def criar(usuario, **dados) -> Contrato:
    responsavel = dados.get("responsavel") or usuario
    if responsavel.pk != usuario.pk and not usuario.tem_permissao("contratos.ver_todos"):
        raise PermissionDenied("Você só pode cadastrar contratos sob sua responsabilidade.")
    dados["responsavel"] = responsavel
    _validar_datas(dados.get("inicio"), dados.get("fim"), dados.get("data_reajuste"))
    c = Contrato(**dados)
    c.full_clean()
    c.save()
    return c


def editar(c: Contrato, usuario, motivo="", **dados) -> Contrato:
    garantir_edicao(c, usuario)
    if "responsavel" in dados and dados["responsavel"].pk != c.responsavel_id \
            and not usuario.tem_permissao("contratos.ver_todos"):
        raise PermissionDenied("Somente o coordenador troca o responsável do contrato.")
    for k, v in dados.items():
        setattr(c, k, v)
    _validar_datas(c.inicio, c.fim, c.data_reajuste)
    c.full_clean()
    with contexto.motivo(motivo):
        c.save()
    return c


def registrar_evento(c: Contrato, usuario, tipo: str, descricao="", valor=None, data: date | None = None,
                     item: LocacaoItem | None = None) -> ContratoEvento:
    garantir_edicao(c, usuario)
    if tipo not in EV.values:
        raise ValidationError({"tipo": "Tipo de evento inválido."})
    if tipo in (EV.OCORRENCIA, EV.MEDICAO) and not (descricao or "").strip() and valor is None:
        raise ValidationError({"descricao": "Descreva o evento ou informe o valor."})
    return ContratoEvento.objects.create(contrato=c, item=item, tipo=tipo, data=data or timezone.localdate(),
                                         valor=valor, descricao=(descricao or "").strip(), usuario=usuario)


def adicionar_item(c: Contrato, usuario, **dados) -> LocacaoItem:
    garantir_edicao(c, usuario)
    if c.status != Contrato.Status.ATIVO:
        raise ValidationError("O contrato não está ativo.")
    dados.setdefault("projeto", c.projeto)
    i = LocacaoItem(contrato=c, **dados)
    if i.entrada and i.devolucao_prevista and i.devolucao_prevista < i.entrada:
        raise ValidationError({"devolucao_prevista": "A devolução prevista não pode ser antes da chegada."})
    i.full_clean()
    i.save()
    return i


def editar_item(i: LocacaoItem, usuario, motivo="", **dados) -> LocacaoItem:
    garantir_edicao(i.contrato, usuario)
    if i.devolucao:
        raise ValidationError("Item já devolvido.")
    for k, v in dados.items():
        setattr(i, k, v)
    i.full_clean()
    with contexto.motivo(motivo):
        i.save()
    return i


def devolver_item(i: LocacaoItem, usuario, data: date | None = None, observacao="") -> LocacaoItem:
    garantir_edicao(i.contrato, usuario)
    if i.devolucao:
        raise ValidationError("Este item já foi devolvido.")
    data = data or timezone.localdate()
    if data > timezone.localdate():
        raise ValidationError({"data": "A devolução não pode ser no futuro."})
    if i.entrada and data < i.entrada:
        raise ValidationError({"data": "A devolução não pode ser antes da chegada."})
    with transaction.atomic():
        i.devolucao = data
        i.save()
        texto = f"{i.descricao}{' (' + i.identificacao + ')' if i.identificacao else ''} devolvido."
        if observacao.strip():
            texto += f" {observacao.strip()}"
        ContratoEvento.objects.create(contrato=i.contrato, item=i, tipo=EV.DEVOLUCAO, data=data, descricao=texto,
                                      usuario=usuario)
    return i


def renovar(c: Contrato, usuario, novo_fim: date, novo_valor_mensal=None, descricao="") -> Contrato:
    garantir_edicao(c, usuario)
    if c.status != Contrato.Status.ATIVO:
        raise ValidationError("Só contratos ativos podem ser renovados.")
    if c.fim and novo_fim <= c.fim:
        raise ValidationError({"fim": "O novo fim precisa ser depois do atual."})
    anterior = c.fim
    with transaction.atomic(), contexto.motivo(descricao or "Renovação"):
        c.fim = novo_fim
        if novo_valor_mensal is not None:
            c.valor_mensal = novo_valor_mensal
        c.save()
        ContratoEvento.objects.create(
            contrato=c, tipo=EV.RENOVACAO, valor=novo_valor_mensal, usuario=usuario,
            descricao=f"Vigência {anterior:%d/%m/%Y} → {novo_fim:%d/%m/%Y}. {descricao}".strip()
            if anterior else f"Vigência até {novo_fim:%d/%m/%Y}. {descricao}".strip(),
        )
    return c


def reajustar(c: Contrato, usuario, novo_valor_mensal, proximo_reajuste: date | None = None, descricao="") -> Contrato:
    garantir_edicao(c, usuario)
    if novo_valor_mensal is None:
        raise ValidationError({"valor_mensal": "Informe o novo valor mensal."})
    anterior = c.valor_mensal
    with transaction.atomic(), contexto.motivo(descricao or "Reajuste"):
        c.valor_mensal = novo_valor_mensal
        c.data_reajuste = proximo_reajuste
        c.save()
        ContratoEvento.objects.create(
            contrato=c, tipo=EV.REAJUSTE, valor=novo_valor_mensal, usuario=usuario,
            descricao=f"{c.indice_reajuste or 'Reajuste'}: {anterior} → {novo_valor_mensal}. {descricao}".strip(),
        )
    return c


def encerrar(c: Contrato, usuario, motivo: str, cancelar=False) -> Contrato:
    garantir_edicao(c, usuario)
    if c.status != Contrato.Status.ATIVO:
        raise ValidationError("O contrato já foi encerrado.")
    if not motivo.strip():
        raise ValidationError({"motivo": "Informe o motivo do encerramento."})
    if not cancelar and c.itens.filter(devolucao__isnull=True).exists():
        raise ValidationError("Há itens locados ainda não devolvidos. Registre a devolução antes de encerrar.")
    with transaction.atomic(), contexto.motivo(motivo):
        c.status = Contrato.Status.CANCELADO if cancelar else Contrato.Status.ENCERRADO
        c.save()
        ContratoEvento.objects.create(contrato=c, tipo=EV.ENCERRAMENTO, usuario=usuario,
                                      descricao=("Cancelado: " if cancelar else "") + motivo.strip())
    return c


def custo_mensal_locacao(c: Contrato) -> dict:
    """Custo mensal estimado dos itens em uso (diária × 22 dias úteis, semanal × 4,33)."""
    from decimal import Decimal

    fator = {"DIA": Decimal("22"), "SEMANA": Decimal("4.33"), "MES": Decimal("1")}
    em_uso = [i for i in c.itens.all() if i.devolucao is None]
    total = sum((i.quantidade * i.valor_unitario * fator[i.periodicidade] for i in em_uso), Decimal("0"))
    return {"itens_em_uso": len(em_uso), "custo_mensal_estimado": str(total.quantize(Decimal("0.01")))}
