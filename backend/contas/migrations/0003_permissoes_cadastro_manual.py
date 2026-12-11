"""Cadastro manual (sem Sankhya): módulo "cadastros" e criação de pedidos.

Acrescenta as permissões novas aos perfis padrão já existentes, sem tirar
nenhuma que o coordenador tenha ajustado.
"""

from django.db import migrations

NOVAS = {
    "coordenador": ["cadastros.ver", "cadastros.criar", "cadastros.editar", "cadastros.aprovar",
                    "cadastros.atribuir", "cadastros.exportar", "cadastros.configurar", "cadastros.sincronizar",
                    "cadastros.ver_todos"],
    "comprador": ["pedidos.criar", "cadastros.ver", "cadastros.criar", "cadastros.editar"],
    "consulta": ["cadastros.ver"],
}


def acrescentar(apps, schema_editor):
    Perfil = apps.get_model("contas", "Perfil")
    for codigo, novas in NOVAS.items():
        for perfil in Perfil.objects.filter(codigo=codigo):
            perfil.permissoes = sorted(set(perfil.permissoes) | set(novas))
            perfil.save(update_fields=["permissoes"])


class Migration(migrations.Migration):
    dependencies = [("contas", "0002_perfis_padrao")]
    operations = [migrations.RunPython(acrescentar, migrations.RunPython.noop)]
