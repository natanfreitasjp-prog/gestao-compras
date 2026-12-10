from django.core.management.base import BaseCommand, CommandError

from contas.models import Perfil, Usuario


class Command(BaseCommand):
    help = "Cadastra (ou promove) o primeiro coordenador pelo e-mail Google da empresa."

    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument("--nome", default="")
        parser.add_argument("--sobrenome", default="")

    def handle(self, email, nome, sobrenome, **_):
        perfil = Perfil.objects.filter(codigo="coordenador").first()
        if perfil is None:
            raise CommandError("Perfil Coordenador não encontrado. Rode as migrações primeiro.")
        usuario, criado = Usuario.objects.get_or_create(
            email=email.strip().lower(), defaults={"first_name": nome, "last_name": sobrenome}
        )
        usuario.perfil = perfil
        usuario.is_active = True
        usuario.is_staff = True
        usuario.set_unusable_password()
        usuario.save()
        acao = "cadastrado" if criado else "atualizado"
        self.stdout.write(self.style.SUCCESS(f"Coordenador {acao}: {usuario.email}"))
