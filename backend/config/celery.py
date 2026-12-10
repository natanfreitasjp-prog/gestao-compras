import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("compras")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

# Rotinas agendadas (horário de Brasília).
app.conf.beat_schedule = {
    # Cadastros (empresas, obras, centros de custo, fornecedores, produtos): a cada hora.
    "sankhya-importar-cadastros": {
        "task": "sankhya.importar_cadastros",
        "schedule": crontab(minute=5),
    },
    # Pedidos de compra com itens e aprovações: a cada 15 minutos, das 6h às 21h, seg a sáb.
    "sankhya-importar-pedidos": {
        "task": "sankhya.importar_pedidos",
        "schedule": crontab(minute="*/15", hour="6-21", day_of_week="1-6"),
    },
}
