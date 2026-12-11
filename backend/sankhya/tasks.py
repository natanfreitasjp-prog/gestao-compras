from celery import shared_task

from . import importacao, servicos
from .models import SyncExecucao


@shared_task(name="sankhya.testar_conexao")
def testar_conexao_agendada():
    ex = servicos.testar_conexao(gatilho=SyncExecucao.Gatilho.AGENDADO)
    return {"situacao": ex.situacao, "mensagem": ex.mensagem}


DESLIGADA = "integração com o Sankhya desligada (SANKHYA_ATIVO=false)"


def _ativo():
    from django.conf import settings

    return settings.SANKHYA_ATIVO


def _resumo(execucoes):
    return [{"entidade": e.entidade, "situacao": e.situacao, "lidos": e.lidos, "erros": e.erros} for e in execucoes]


@shared_task(name="sankhya.importar_cadastros")
def importar_cadastros():
    if not _ativo():
        return DESLIGADA
    return _resumo(importacao.importar_varios(importacao.CADASTROS))


@shared_task(name="sankhya.importar_pedidos")
def importar_pedidos():
    if not _ativo():
        return DESLIGADA
    return _resumo(importacao.importar_varios(["pedidos", "notas_entrada", "requisicoes"]))


@shared_task(name="sankhya.importar_manual")
def importar_manual(nomes, usuario_id=None, completo=False):
    from contas.models import Usuario

    usuario = Usuario.objects.filter(pk=usuario_id).first()
    return _resumo(
        importacao.importar_varios(nomes, gatilho=SyncExecucao.Gatilho.MANUAL, usuario=usuario, completo=completo)
    )


@shared_task(name="sankhya.importar_financeiro")
def importar_financeiro():
    from django.conf import settings

    if not _ativo():
        return DESLIGADA
    if not settings.SANKHYA_LER_FINANCEIRO:
        return "leitura do financeiro desligada"
    return _resumo(importacao.importar_varios(["financeiro"]))


@shared_task(name="sankhya.conciliar")
def conciliar(usuario_id=None):
    from contas.models import Usuario

    from . import conciliacao

    if not _ativo():
        return DESLIGADA
    usuario = Usuario.objects.filter(pk=usuario_id).first() if usuario_id else None
    gatilho = SyncExecucao.Gatilho.MANUAL if usuario else SyncExecucao.Gatilho.AGENDADO
    c = conciliacao.conciliar(gatilho=gatilho, usuario=usuario)
    return {"situacao": c.situacao, "mensagem": c.mensagem}


@shared_task(name="sankhya.pulso")
def pulso():
    """Prova de vida: o beat agendou e o worker executou."""
    from .models import Pulso

    Pulso.bater("agendador")
    return "ok"
