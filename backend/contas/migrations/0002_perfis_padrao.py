from django.db import migrations


def criar_perfis(apps, schema_editor):
    from contas.permissoes import PERFIS_PADRAO

    Perfil = apps.get_model("contas", "Perfil")
    for codigo, dados in PERFIS_PADRAO.items():
        Perfil.objects.update_or_create(
            codigo=codigo.lower(),
            defaults={"nome": dados["nome"], "permissoes": dados["permissoes"], "padrao": True},
        )


class Migration(migrations.Migration):
    dependencies = [("contas", "0001_initial")]
    operations = [migrations.RunPython(criar_perfis, migrations.RunPython.noop)]
