"""Cálculo dos indicadores por comprador, nota de desempenho, ranking, metas e
foto semanal."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from dateutil.relativedelta import relativedelta
from django.db.models import Avg, F, Q
from django.utils import timezone

from acompanhamento.models import Alerta, Followup, dias_uteis_entre
from pedidos.models import PedidoCompra, StatusAprovacao, StatusEntrega

from .models import CATALOGO, ConfiguracaoIndicadores, IndicadorSemanal, MetaIndicador


def _pct(parte, total):
    return round(100 * parte / total, 1) if total else None


def _abertos(qs):
    return qs.exclude(status_entrega=StatusEntrega.ENTREGUE).exclude(
        status_aprovacao__in=[StatusAprovacao.CANCELADO, StatusAprovacao.REPROVADO])


def compradores():
    from contas.models import Usuario

    return Usuario.objects.filter(is_active=True).filter(
        Q(perfil__codigo="comprador") | Q(pedidos__isnull=False) | Q(tarefas__isnull=False)).distinct() \
        .order_by("first_name", "email")


def calcular(u, de: date, ate: date, hoje: date | None = None) -> dict:
    """Indicadores de um comprador no período [de, ate]. Os de situação atual
    (abertos, vencidos, atrasados) usam o dia de hoje (ou `ate`, se passado)."""
    from cadastros.models import Fornecedor
    from fornecedores.models import Oportunidade
    from tarefas.models import Tarefa

    hoje = min(hoje or timezone.localdate(), ate) if ate < timezone.localdate() else (hoje or timezone.localdate())
    pedidos = PedidoCompra.objects.filter(comprador=u)
    abertos = _abertos(pedidos)
    n_abertos = abertos.count()
    vencidos = abertos.filter(proximo_followup__lt=hoje).count()
    fus = Followup.objects.filter(usuario=u, registrado_em__date__gte=de, registrado_em__date__lte=ate)
    lista_fus = list(fus.only("pedido_id", "fornecedor_retornou", "proxima_data", "previsao_nova",
                              "previsao_anterior", "justificativa"))
    n_fus = len(lista_fus)
    completos = sum(1 for f in lista_fus if f.completo)
    acompanhados = len({f.pedido_id for f in lista_fus})
    atrasados = sum(1 for p in abertos.only("previsao_interna", "data_prevista_erp", "status_entrega",
                                            "status_aprovacao") if p.atrasado)
    entregues = list(pedidos.filter(status_entrega=StatusEntrega.ENTREGUE, data_entrega_efetiva__gte=de,
                                    data_entrega_efetiva__lte=ate))
    n_entregues = len(entregues)
    no_prazo = sum(1 for p in entregues if p.previsao_vigente is None or p.data_entrega_efetiva <= p.previsao_vigente)
    com_previsao = [p for p in entregues if p.previsao_interna]
    confiavel = sum(1 for p in com_previsao if p.data_entrega_efetiva <= p.previsao_interna)
    mudancas = Followup.objects.filter(pedido__in=[p.pk for p in entregues], previsao_nova__isnull=False) \
        .exclude(previsao_nova=F("previsao_anterior")).count()
    # atrasos: avisos de pedido atrasado abertos no período; tratado = follow-up do comprador em até 1 dia útil
    atrasos = list(Alerta.objects.filter(responsavel=u, tipo=Alerta.Tipo.PEDIDO_ATRASADO, pedido__isnull=False,
                                         criado_em__date__gte=de, criado_em__date__lte=ate))
    tratados = 0
    for a in atrasos:
        inicio = timezone.localdate(a.criado_em)
        primeiro = Followup.objects.filter(pedido_id=a.pedido_id, usuario=u, registrado_em__gte=a.criado_em) \
            .order_by("registrado_em").values_list("registrado_em", flat=True).first()
        if primeiro and dias_uteis_entre(inicio, timezone.localdate(primeiro)) <= 1:
            tratados += 1
    tarefas = Tarefa.objects.filter(responsavel=u)
    concl = tarefas.filter(concluida_em__date__gte=de, concluida_em__date__lte=ate,
                           status__in=[Tarefa.Status.CONCLUIDA, Tarefa.Status.AGUARDANDO_APROVACAO])
    n_concl = concl.count()
    concl_prazo = concl.filter(concluida_em__date__lte=F("prazo")).count()
    t_atrasadas = tarefas.filter(status__in=Tarefa.ABERTAS, prazo__lt=hoje).count()
    periodo = tarefas.filter(atribuida_em__date__gte=de, atribuida_em__date__lte=ate)
    ciencia = periodo.filter(ciente_em__isnull=False).aggregate(m=Avg(F("ciente_em") - F("atribuida_em")))["m"]
    conclusao = periodo.filter(concluida_em__isnull=False).aggregate(m=Avg(F("concluida_em") - F("atribuida_em")))["m"]
    return {
        "pedidos_abertos": n_abertos,
        "pedidos_acompanhados": acompanhados,
        "followups_registrados": n_fus,
        "followups_em_dia_pct": _pct(n_abertos - vencidos, n_abertos),
        "followups_vencidos": vencidos,
        "qualidade_followup_pct": _pct(completos, n_fus),
        "pedidos_atrasados": atrasados,
        "pedidos_entregues": n_entregues,
        "entregas_no_prazo_pct": _pct(no_prazo, n_entregues),
        "previsao_confiavel_pct": _pct(confiavel, len(com_previsao)),
        "mudancas_prazo_por_pedido": round(mudancas / n_entregues, 2) if n_entregues else None,
        "atrasos_no_periodo": len(atrasos),
        "atrasos_tratados_pct": _pct(tratados, len(atrasos)),
        "tarefas_concluidas": n_concl,
        "tarefas_no_prazo_pct": _pct(concl_prazo, n_concl),
        "tarefas_atrasadas": t_atrasadas,
        "horas_ate_ciencia": round(ciencia.total_seconds() / 3600, 1) if ciencia else None,
        "horas_ate_conclusao": round(conclusao.total_seconds() / 3600, 1) if conclusao else None,
        "fornecedores_prospectados": Oportunidade.objects.filter(responsavel=u, criado_em__date__gte=de,
                                                                 criado_em__date__lte=ate).count(),
        "cadastros_completos": Fornecedor.objects.filter(responsavel=u, homologado_em__gte=de,
                                                         homologado_em__lte=ate).count(),
        "avisos_escalados": Alerta.objects.filter(responsavel=u, escalado_em__date__gte=de,
                                                  escalado_em__date__lte=ate).count(),
    }


def nota(valores: dict, pesos: dict | None = None) -> float | None:
    """Média ponderada (0 a 100) dos indicadores percentuais. Indicador sem
    base no período (ex.: nenhuma entrega) fica de fora e os pesos dos demais
    são redistribuídos."""
    pesos = pesos if pesos is not None else ConfiguracaoIndicadores.atual().pesos
    soma = total = 0.0
    for k, p in pesos.items():
        v = valores.get(k)
        if v is None or not p:
            continue
        soma += float(v) * p
        total += p
    return round(soma / total, 1) if total else None


def painel(usuarios, de: date, ate: date) -> list[dict]:
    """Uma linha por comprador com indicadores, nota e posição no ranking."""
    pesos = ConfiguracaoIndicadores.atual().pesos
    linhas = []
    for u in usuarios:
        v = calcular(u, de, ate)
        linhas.append({"usuario": u.pk, "nome": str(u), **v, "nota": nota(v, pesos)})
    ordenadas = sorted(linhas, key=lambda x: (x["nota"] is None, -(x["nota"] or 0), x["nome"]))
    for i, x in enumerate(ordenadas, start=1):
        x["posicao"] = i if x["nota"] is not None else None
    return ordenadas


# ---------------- metas ----------------
def _mes(d: date):
    inicio = d.replace(day=1)
    fim = min(inicio + relativedelta(months=1) - timedelta(days=1), timezone.localdate())
    return inicio, fim


def atingida(indicador: str, valor, alvo) -> bool | None:
    if valor is None:
        return None
    sentido = CATALOGO[indicador][2]
    return Decimal(str(valor)) >= alvo if sentido > 0 else Decimal(str(valor)) <= alvo


def progresso_metas(mes: date, usuario=None, cache: dict | None = None) -> list[dict]:
    """Metas do mês com o valor realizado até hoje. Meta coletiva: soma das
    quantidades ou média dos percentuais dos compradores."""
    inicio, fim = _mes(mes)
    metas = MetaIndicador.objects.filter(mes=inicio, ativo=True).select_related("usuario")
    if usuario is not None:
        metas = metas.filter(Q(usuario=usuario) | Q(usuario__isnull=True))
    cache = cache if cache is not None else {}

    def valores(u):
        if u.pk not in cache:
            cache[u.pk] = calcular(u, inicio, fim)
        return cache[u.pk]

    out = []
    equipe = None
    for m in metas:
        tipo = CATALOGO[m.indicador][1]
        if m.usuario_id:
            valor = valores(m.usuario)[m.indicador]
        else:
            equipe = equipe if equipe is not None else list(compradores())
            vals = [valores(u)[m.indicador] for u in equipe]
            vals = [v for v in vals if v is not None]
            if tipo == "qtd":
                valor = sum(vals)
            else:
                valor = round(sum(vals) / len(vals), 1) if vals else None
        sentido = CATALOGO[m.indicador][2]
        if valor is None or not m.alvo:
            pct = None
        elif sentido > 0:
            pct = min(100, round(100 * float(valor) / float(m.alvo)))
        else:
            pct = 100 if float(valor) <= float(m.alvo) else max(0, round(100 * float(m.alvo) / float(valor)))
        out.append({
            "id": m.pk, "usuario": m.usuario_id, "nome": str(m.usuario) if m.usuario_id else "Equipe",
            "indicador": m.indicador, "indicador_nome": CATALOGO[m.indicador][0], "tipo": tipo,
            "sentido": sentido, "alvo": m.alvo, "valor": valor, "pct": pct,
            "atingida": atingida(m.indicador, valor, m.alvo), "observacao": m.observacao,
        })
    return out


# ---------------- evolução semanal ----------------
def semana_de(d: date) -> date:
    return d - timedelta(days=d.weekday())


def evolucao(u, semanas: int = 8, hoje: date | None = None) -> list[dict]:
    """Indicadores por semana. Semanas encerradas ficam gravadas (não mudam
    depois); a semana atual é calculada na hora."""
    hoje = hoje or timezone.localdate()
    atual = semana_de(hoje)
    pesos = ConfiguracaoIndicadores.atual().pesos
    gravadas = {s.semana: s for s in IndicadorSemanal.objects.filter(
        usuario=u, semana__gte=atual - timedelta(weeks=semanas - 1))}
    out = []
    for i in range(semanas - 1, -1, -1):
        ini = atual - timedelta(weeks=i)
        fim = ini + timedelta(days=6)
        if ini in gravadas:
            g = gravadas[ini]
            out.append({"semana": ini, "valores": g.valores, "nota": float(g.nota) if g.nota is not None else None,
                        "gravada": True})
            continue
        v = calcular(u, ini, min(fim, hoje))
        n = nota(v, pesos)
        if fim < hoje:
            IndicadorSemanal.objects.get_or_create(usuario=u, semana=ini, defaults={"valores": v, "nota": n})
        out.append({"semana": ini, "valores": v, "nota": n, "gravada": fim < hoje})
    return out


def gravar_semana_encerrada(hoje: date | None = None) -> int:
    """Grava a foto da semana que acabou para todos os compradores (agendado às segundas)."""
    hoje = hoje or timezone.localdate()
    ini = semana_de(hoje) - timedelta(weeks=1)
    pesos = ConfiguracaoIndicadores.atual().pesos
    n = 0
    for u in compradores():
        if IndicadorSemanal.objects.filter(usuario=u, semana=ini).exists():
            continue
        v = calcular(u, ini, ini + timedelta(days=6))
        IndicadorSemanal.objects.create(usuario=u, semana=ini, valores=v, nota=nota(v, pesos))
        n += 1
    return n
