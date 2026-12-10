from django.db import migrations

TABELAS = [
    "acompanhamento_followup",
    "acompanhamento_recebimentofisico",
    "acompanhamento_alertaevento",
    "tarefas_tarefaatribuicao",
    "tarefas_tarefacomentario",
]

SQL = "\n".join(
    f"CREATE TRIGGER {t}_imutavel BEFORE UPDATE OR DELETE ON {t} "
    f"FOR EACH ROW EXECUTE FUNCTION bloquear_alteracao_historico();"
    for t in TABELAS
)
REVERSO = "\n".join(f"DROP TRIGGER IF EXISTS {t}_imutavel ON {t};" for t in TABELAS)


def padroes(apps, schema_editor):
    Regra = apps.get_model("acompanhamento", "RegraFrequencia")
    for nivel, dias in {"CRITICA": 1, "ALTA": 2, "MEDIA": 5, "BAIXA": 10}.items():
        Regra.objects.get_or_create(nivel=nivel, defaults={"frequencia_dias": dias})
    apps.get_model("acompanhamento", "Configuracao").objects.get_or_create(pk=1)


class Migration(migrations.Migration):
    dependencies = [
        ("acompanhamento", "0002_initial"),
        ("tarefas", "0001_initial"),
        ("core", "0002_auditoria_imutavel"),
    ]
    operations = [migrations.RunSQL(SQL, REVERSO), migrations.RunPython(padroes, migrations.RunPython.noop)]
