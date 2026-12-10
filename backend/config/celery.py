import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("compras")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

# Rotinas agendadas. As importações de pedidos entram na Fase 1.
app.conf.beat_schedule = {
    "sankhya-verificar-conexao": {
        "task": "sankhya.testar_conexao",
        "schedule": crontab(minute=0),  # a cada hora
    },
}
