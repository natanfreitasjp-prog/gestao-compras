"""A integração com o Sankhya saiu do sistema: tira dos perfis as permissões
do módulo "sankhya" e a ação "sincronizar", que deixaram de existir."""

from django.db import migrations


def limpar(apps, schema_editor):
    Perfil = apps.get_model("contas", "Perfil")
    for perfil in Perfil.objects.all():
        novas = [p for p in perfil.permissoes if not p.startswith("sankhya.") and not p.endswith(".sincronizar")]
        if novas != perfil.permissoes:
            Perfil.objects.filter(pk=perfil.pk).update(permissoes=novas)


class Migration(migrations.Migration):
    dependencies = [("contas", "0002_perfis_padrao")]

    operations = [migrations.RunPython(limpar, migrations.RunPython.noop)]
