from celery import shared_task

from . import servicos


@shared_task(name="tarefas.gerar_recorrentes")
def gerar_recorrentes():
    return servicos.gerar_recorrentes()
