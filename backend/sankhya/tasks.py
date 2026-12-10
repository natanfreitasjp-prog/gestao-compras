from celery import shared_task

from . import importacao, servicos
from .models import SyncExecucao


@shared_task(name="sankhya.testar_conexao")
def testar_conexao_agendada():
    ex = servicos.testar_conexao(gatilho=SyncExecucao.Gatilho.AGENDADO)
    return {"situacao": ex.situacao, "mensagem": ex.mensagem}


def _resumo(execucoes):
    return [{"entidade": e.entidade, "situacao": e.situacao, "lidos": e.lidos, "erros": e.erros} for e in execucoes]


@shared_task(name="sankhya.importar_cadastros")
def importar_cadastros():
    return _resumo(importacao.importar_varios(importacao.CADASTROS))


@shared_task(name="sankhya.importar_pedidos")
def importar_pedidos():
    return _resumo(importacao.importar_varios(["pedidos", "notas_entrada", "requisicoes"]))


@shared_task(name="sankhya.importar_manual")
def importar_manual(nomes, usuario_id=None, completo=False):
    from contas.models import Usuario

    usuario = Usuario.objects.filter(pk=usuario_id).first()
    return _resumo(
        importacao.importar_varios(nomes, gatilho=SyncExecucao.Gatilho.MANUAL, usuario=usuario, completo=completo)
    )
