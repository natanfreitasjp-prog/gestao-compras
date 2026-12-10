from celery import shared_task

from . import servicos


@shared_task(name="indicadores.gravar_semana")
def gravar_semana():
    return servicos.gravar_semana_encerrada()
