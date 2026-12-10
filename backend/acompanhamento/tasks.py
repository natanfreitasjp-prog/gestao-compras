from celery import shared_task

from . import alertas


@shared_task(name="acompanhamento.gerar_alertas")
def gerar_alertas():
    r = alertas.gerar_alertas()
    r["emails"] = alertas.enviar_emails_imediatos()
    return r


@shared_task(name="acompanhamento.enviar_emails_imediatos")
def enviar_emails_imediatos():
    return alertas.enviar_emails_imediatos()


@shared_task(name="acompanhamento.resumo_diario")
def resumo_diario():
    return alertas.enviar_resumo_diario()
