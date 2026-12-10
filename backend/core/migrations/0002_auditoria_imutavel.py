"""Torna a auditoria imutável no próprio banco: UPDATE e DELETE são recusados
por gatilho, mesmo que alguém acesse o PostgreSQL diretamente pela aplicação.

A função `bloquear_alteracao_historico()` é reutilizada pelas tabelas de
histórico dos próximos módulos (follow-up, alterações de prazo etc.).
"""

from django.db import migrations

SQL = """
CREATE OR REPLACE FUNCTION bloquear_alteracao_historico() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'Histórico imutável: % não permitido em %', TG_OP, TG_TABLE_NAME
        USING ERRCODE = 'insufficient_privilege';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER core_auditoria_imutavel
    BEFORE UPDATE OR DELETE ON core_auditoria
    FOR EACH ROW EXECUTE FUNCTION bloquear_alteracao_historico();

CREATE TRIGGER core_auditoria_sem_truncate
    BEFORE TRUNCATE ON core_auditoria
    FOR EACH STATEMENT EXECUTE FUNCTION bloquear_alteracao_historico();
"""

REVERSO = """
DROP TRIGGER IF EXISTS core_auditoria_sem_truncate ON core_auditoria;
DROP TRIGGER IF EXISTS core_auditoria_imutavel ON core_auditoria;
"""


class Migration(migrations.Migration):
    dependencies = [("core", "0001_initial")]
    operations = [migrations.RunSQL(SQL, REVERSO)]
