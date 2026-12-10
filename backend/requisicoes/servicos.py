"""Situação e tempo por etapa das requisições."""

from __future__ import annotations

from datetime import date

from django.utils import timezone

from acompanhamento.models import dias_uteis_entre
from core import contexto
from pedidos.models import StatusAprovacao, StatusEntrega

from .models import Requisicao, SituacaoRequisicao as S


def calcular(r: Requisicao) -> dict:
    """Situação e datas de cada etapa a partir dos pedidos ligados."""
    itens = [i for i in r.itens.prefetch_related("itens_pedido__pedido").all() if not i.cancelado]
    pedidos = {pi.pedido for i in itens for pi in i.itens_pedido.all()}
    pedidos = {p for p in pedidos if p.status_aprovacao not in (StatusAprovacao.CANCELADO, StatusAprovacao.REPROVADO)}
    datas_pedido = [p.data_emissao for p in pedidos if p.data_emissao]
    todos_comprados = bool(itens) and all(i.itens_pedido.exists() for i in itens)
    entregue = todos_comprados and pedidos and all(p.status_entrega == StatusEntrega.ENTREGUE for p in pedidos)
    out = {
        "data_primeiro_pedido": min(datas_pedido) if datas_pedido else None,
        "data_comprada": max(datas_pedido) if todos_comprados and datas_pedido else None,
        "data_entregue": max((p.data_entrega_efetiva for p in pedidos if p.data_entrega_efetiva), default=None)
        if entregue else None,
    }
    if r.status_aprovacao == StatusAprovacao.REPROVADO:
        situacao = S.REPROVADA
    elif r.status_aprovacao == StatusAprovacao.CANCELADO:
        situacao = S.CANCELADA
    elif entregue:
        situacao = S.ENTREGUE
    elif todos_comprados and pedidos:
        situacao = S.COMPRADA
    elif pedidos:
        situacao = S.EM_COMPRA
    elif r.status_aprovacao == StatusAprovacao.APROVADO:
        situacao = S.APROVADA
    else:
        situacao = S.AGUARDANDO_APROVACAO
    out["situacao"] = situacao
    if not r.comprador_id:  # assume o comprador dos pedidos gerados
        compradores = [p.comprador_id for p in pedidos if p.comprador_id]
        if compradores:
            out["comprador_id"] = max(set(compradores), key=compradores.count)
    return out


def atualizar(r: Requisicao) -> bool:
    novo = calcular(r)
    if all(getattr(r, k) == v for k, v in novo.items()):
        return False
    with contexto.contexto_sistema("Regras do sistema"):
        Requisicao.objects.filter(pk=r.pk).update(**novo)
    for k, v in novo.items():
        setattr(r, k, v)
    return True


def visiveis_para(usuario, qs=None):
    """Coordenador vê todas. Comprador vê as suas e as das obras em que compra
    (obras dos pedidos em que é o comprador). Quem só consulta vê todas."""
    from pedidos.models import PedidoCompra

    qs = qs if qs is not None else Requisicao.objects.all()
    if usuario.tem_permissao("requisicoes.ver_todos") or not usuario.tem_permissao("pedidos.editar"):
        return qs
    obras = PedidoCompra.objects.filter(comprador=usuario, projeto__isnull=False).values("projeto_id")
    from django.db.models import Q

    return qs.filter(Q(comprador=usuario) | Q(projeto_id__in=obras))


def resumo_etapas(qs, hoje: date | None = None) -> list[dict]:
    """Tempo médio (dias úteis) por etapa nas requisições concluídas e
    abertas do conjunto, para comparar obras e compradores."""
    hoje = hoje or timezone.localdate()
    soma: dict[str, list[int]] = {}
    nomes = {e["etapa"]: e["nome"] for e in etapas(Requisicao(), hoje)}
    for r in qs:
        for e in etapas(r, hoje):
            nomes[e["etapa"]] = e["nome"]
            if e["dias"] is not None and not e["em_andamento"]:
                soma.setdefault(e["etapa"], []).append(e["dias"])
    return [{"etapa": k, "nome": nomes[k], "media_dias": round(sum(v) / len(v), 1) if v else None,
             "quantidade": len(v)} for k, v in ((k, soma.get(k, [])) for k in nomes)]


def etapas(r: Requisicao, hoje: date | None = None) -> list[dict]:
    """Tempo (dias úteis) em cada etapa. A etapa em andamento conta até hoje."""
    hoje = hoje or timezone.localdate()
    aprov = timezone.localdate(r.data_aprovacao) if r.data_aprovacao else None
    marcos = [
        ("APROVACAO", "Aprovação", r.data_emissao, aprov),
        ("COMPRA", "Compra (até o primeiro pedido)", aprov or r.data_emissao, r.data_primeiro_pedido),
        ("COMPRA_TOTAL", "Compra de todos os itens", r.data_primeiro_pedido, r.data_comprada),
        ("ENTREGA", "Entrega", r.data_comprada, r.data_entregue),
    ]
    out = []
    for chave, nome, inicio, fim in marcos:
        if not inicio:
            out.append({"etapa": chave, "nome": nome, "inicio": None, "fim": None, "dias": None, "em_andamento": False})
            continue
        em_andamento = fim is None and r.situacao not in (S.REPROVADA, S.CANCELADA)
        dias = dias_uteis_entre(inicio, fim or hoje) if (fim or em_andamento) else None
        out.append({"etapa": chave, "nome": nome, "inicio": inicio, "fim": fim, "dias": dias, "em_andamento": em_andamento})
        if em_andamento:
            # as etapas seguintes ainda não começaram
            out += [{"etapa": c, "nome": n, "inicio": None, "fim": None, "dias": None, "em_andamento": False}
                    for c, n, _, _ in marcos[len(out):]]
            break
    return out
