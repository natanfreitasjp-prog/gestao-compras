"""Saúde da integração: situação de cada entidade, avisos ao coordenador e sinais de vida."""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db import connection
from django.db.models import Avg, Count, F, Q
from django.utils import timezone

from .models import Conciliacao, Pulso, SyncExecucao

S = SyncExecucao.Situacao
OK = [S.SUCESSO, S.SUCESSO_COM_ERROS]
FALHAS_PARA_AVISAR = 3

# Intervalo esperado entre importações (minutos), como no Celery Beat.
ESPERADO = {
    "empresas": 60, "projetos": 60, "centros_custo": 60, "condicoes_pagamento": 60, "fornecedores": 60,
    "produtos": 60, "pedidos": 15, "notas_entrada": 15, "requisicoes": 15, "financeiro": 60,
}
NOMES = {
    "empresas": "Empresas", "projetos": "Projetos e obras", "centros_custo": "Centros de custo",
    "condicoes_pagamento": "Condições de pagamento", "fornecedores": "Fornecedores", "produtos": "Produtos",
    "pedidos": "Pedidos de compra", "notas_entrada": "Notas de entrada", "requisicoes": "Requisições",
    "financeiro": "Financeiro (TGFFIN)",
}


def horario_de_sincronizar(agora=None) -> bool:
    """As importações frequentes rodam de segunda a sábado, das 6h às 21h."""
    agora = timezone.localtime(agora or timezone.now())
    return agora.weekday() < 6 and 6 <= agora.hour <= 21


def falhas_seguidas(entidade: str) -> int:
    n = 0
    for situacao in SyncExecucao.objects.filter(entidade=entidade).exclude(situacao=S.EM_ANDAMENTO).values_list(
        "situacao", flat=True
    )[:20]:
        if situacao != S.FALHA:
            break
        n += 1
    return n


def entidades_ativas() -> list[str]:
    from .importacao import ordem_ativa

    return ordem_ativa()


def situacao_entidades(agora=None) -> list[dict]:
    agora = agora or timezone.now()
    dia = agora - timedelta(hours=24)
    linhas = []
    for nome in entidades_ativas():
        qs = SyncExecucao.objects.filter(entidade=nome)
        ultima = qs.exclude(situacao=S.EM_ANDAMENTO).first()
        sucesso = qs.filter(situacao__in=OK).first()
        agg = qs.filter(iniciado_em__gte=dia).aggregate(
            execucoes=Count("id"), falhas=Count("id", filter=Q(situacao=S.FALHA)),
            erros=Count("lista_erros"), lidos=Avg("lidos"),
            duracao=Avg(F("finalizado_em") - F("iniciado_em"), filter=Q(finalizado_em__isnull=False)),
        )
        seguidas = falhas_seguidas(nome)
        esperado = ESPERADO.get(nome, 60)
        idade = int((agora - sucesso.iniciado_em).total_seconds() // 60) if sucesso else None
        if sucesso is None:
            estado = "NUNCA"
        elif seguidas >= FALHAS_PARA_AVISAR:
            estado = "FALHANDO"
        elif horario_de_sincronizar(agora) and idade is not None and idade > esperado * 3:
            estado = "ATRASADA"
        elif ultima and ultima.situacao == S.SUCESSO_COM_ERROS:
            estado = "COM_ERROS"
        else:
            estado = "OK"
        linhas.append({
            "entidade": nome, "nome": NOMES.get(nome, nome), "estado": estado, "esperado_min": esperado,
            "ultima_execucao": ultima.iniciado_em if ultima else None,
            "ultima_situacao": ultima.situacao if ultima else None,
            "ultima_mensagem": ultima.mensagem if ultima else "",
            "ultimo_sucesso": sucesso.iniciado_em if sucesso else None, "minutos_desde_sucesso": idade,
            "falhas_seguidas": seguidas, "execucoes_24h": agg["execucoes"], "falhas_24h": agg["falhas"],
            "erros_24h": agg["erros"],
            "duracao_media_s": round(agg["duracao"].total_seconds(), 1) if agg["duracao"] else None,
        })
    return linhas


def saude(agora=None) -> dict:
    """Banco, fila (Redis) e processos agendados (beat + worker, pelo pulso)."""
    agora = agora or timezone.now()
    banco = True
    try:
        with connection.cursor() as c:
            c.execute("SELECT 1")
    except Exception:  # noqa: BLE001
        banco = False
    fila = True
    try:
        import redis

        redis.Redis.from_url(settings.CELERY_BROKER_URL, socket_connect_timeout=2).ping()
    except Exception:  # noqa: BLE001
        fila = False
    p = Pulso.objects.filter(nome="agendador").first()
    minutos = int((agora - p.em).total_seconds() // 60) if p else None
    return {
        "banco": banco, "fila": fila, "agendador_minutos": minutos,
        "agendador": minutos is not None and minutos <= 15,
        "ambiente_sankhya": settings.SANKHYA_ENV,
        "financeiro_ligado": settings.SANKHYA_LER_FINANCEIRO,
    }


def painel() -> dict:
    ultima = Conciliacao.objects.prefetch_related("itens").first()
    entidades = situacao_entidades()
    return {
        "saude": saude(),
        "entidades": entidades,
        "problemas": sum(1 for e in entidades if e["estado"] in ("FALHANDO", "ATRASADA", "NUNCA")),
        "conciliacao": ultima,
        "historico_conciliacao": list(
            Conciliacao.objects.exclude(situacao=Conciliacao.Situacao.EM_ANDAMENTO)
            .values("id", "iniciada_em", "situacao", "mensagem")[:14]
        ),
    }


# ---------------- avisos ao coordenador ----------------
def _ja_avisado(titulo: str, desde) -> bool:
    from acompanhamento.models import Notificacao

    qs = Notificacao.objects.filter(titulo=titulo[:200])
    if desde:
        qs = qs.filter(criada_em__gte=desde)
    return qs.exists()


def avisar_falha(ex: SyncExecucao):
    """Depois de 3 falhas seguidas da mesma entidade, avisa os coordenadores uma vez (até voltar a funcionar)."""
    from acompanhamento import alertas

    if ex.entidade not in ESPERADO or falhas_seguidas(ex.entidade) < FALHAS_PARA_AVISAR:
        return False
    sucesso = SyncExecucao.objects.filter(entidade=ex.entidade, situacao__in=OK).first()
    titulo = f"Sincronização com o Sankhya falhando: {NOMES.get(ex.entidade, ex.entidade)}"
    if _ja_avisado(titulo, sucesso.iniciado_em if sucesso else None):
        return False
    alertas._notificar_coordenadores(
        titulo, f"{FALHAS_PARA_AVISAR} tentativas seguidas falharam. Última mensagem: {ex.mensagem}",
        "/integracao", "VERMELHO",
    )
    return True


def avisar_conciliacao(c: Conciliacao):
    from acompanhamento import alertas

    titulo = ("Conciliação com o Sankhya falhou" if c.situacao == Conciliacao.Situacao.FALHA
              else "Conciliação com o Sankhya encontrou divergências")
    alertas._notificar_coordenadores(titulo, c.mensagem, "/integracao", "LARANJA")
