from celery import shared_task

from .models import SyncExecucao
from . import servicos


@shared_task(name="sankhya.testar_conexao")
def testar_conexao_agendada():
    ex = servicos.testar_conexao(gatilho=SyncExecucao.Gatilho.AGENDADO)
    return {"situacao": ex.situacao, "mensagem": ex.mensagem}
