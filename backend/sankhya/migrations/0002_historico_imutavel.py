from django.db import migrations

SQL = """
CREATE TRIGGER sankhya_syncregistro_imutavel
    BEFORE UPDATE OR DELETE ON sankhya_syncregistro
    FOR EACH ROW EXECUTE FUNCTION bloquear_alteracao_historico();
CREATE TRIGGER sankhya_syncerro_imutavel
    BEFORE UPDATE OR DELETE ON sankhya_syncerro
    FOR EACH ROW EXECUTE FUNCTION bloquear_alteracao_historico();
"""
REVERSO = """
DROP TRIGGER IF EXISTS sankhya_syncregistro_imutavel ON sankhya_syncregistro;
DROP TRIGGER IF EXISTS sankhya_syncerro_imutavel ON sankhya_syncerro;
"""


class Migration(migrations.Migration):
    dependencies = [("sankhya", "0001_initial"), ("core", "0002_auditoria_imutavel")]
    operations = [migrations.RunSQL(SQL, REVERSO)]
