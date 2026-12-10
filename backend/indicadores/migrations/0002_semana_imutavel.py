from django.db import migrations

T = "indicadores_indicadorsemanal"


class Migration(migrations.Migration):
    dependencies = [("indicadores", "0001_initial"), ("core", "0002_auditoria_imutavel")]

    operations = [
        migrations.RunSQL(
            f"CREATE TRIGGER {T}_imutavel BEFORE UPDATE OR DELETE ON {T} "
            f"FOR EACH ROW EXECUTE FUNCTION bloquear_alteracao_historico();",
            f"DROP TRIGGER IF EXISTS {T}_imutavel ON {T};",
        )
    ]
