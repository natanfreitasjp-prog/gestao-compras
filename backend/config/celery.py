import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("compras")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

# Rotinas que leem o Sankhya: só entram na agenda com SANKHYA_ATIVO=true.
ROTINAS_SANKHYA = {
    "sankhya-importar-cadastros", "sankhya-importar-pedidos", "sankhya-importar-financeiro", "sankhya-conciliar",
}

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
    # Avisos (prazos, follow-up, tarefas, divergências) com lembrete e escalonamento.
    "sankhya-importar-financeiro": {
        "task": "sankhya.importar_financeiro",
        "schedule": crontab(minute=35, hour="6-21", day_of_week="1-6"),
    },
    "sankhya-conciliar": {
        "task": "sankhya.conciliar",
        "schedule": crontab(minute=30, hour=2),
    },
    "sankhya-pulso": {
        "task": "sankhya.pulso",
        "schedule": crontab(minute="*/5"),
    },
    "acompanhamento-gerar-alertas": {
        "task": "acompanhamento.gerar_alertas",
        "schedule": crontab(minute=20, hour="7-19", day_of_week="1-6"),
    },
    # E-mails imediatos (avisos críticos, tarefas novas) a cada 5 minutos.
    "acompanhamento-emails-imediatos": {
        "task": "acompanhamento.enviar_emails_imediatos",
        "schedule": crontab(minute="*/5"),
    },
    # Resumo diário por e-mail às 8h, dias úteis.
    "acompanhamento-resumo-diario": {
        "task": "acompanhamento.resumo_diario",
        "schedule": crontab(minute=0, hour=8, day_of_week="1-5"),
    },
    # Tarefas recorrentes do dia: 6h30, dias úteis.
    "tarefas-gerar-recorrentes": {
        "task": "tarefas.gerar_recorrentes",
        "schedule": crontab(minute=30, hour=6, day_of_week="1-5"),
    },
    # Foto semanal dos indicadores (semana encerrada): segunda, 1h.
    "indicadores-gravar-semana": {
        "task": "indicadores.gravar_semana",
        "schedule": crontab(minute=0, hour=1, day_of_week="1"),
    },
}


def _sankhya_ativo():
    from django.conf import settings

    return settings.SANKHYA_ATIVO


if not _sankhya_ativo():
    for _nome in ROTINAS_SANKHYA:
        app.conf.beat_schedule.pop(_nome, None)
