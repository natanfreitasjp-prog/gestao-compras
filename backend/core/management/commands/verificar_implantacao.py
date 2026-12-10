"""Confere se o ambiente está pronto para produção, antes da virada.

    python manage.py verificar_implantacao              # só configuração e banco
    python manage.py verificar_implantacao --sankhya    # também testa a conexão com o Sankhya

Sai com código 1 se houver algum item bloqueante (✖). Avisos (⚠) não bloqueiam.
Nunca mostra o valor de senhas ou chaves, só se estão preenchidas.
"""

from django.conf import settings
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Confere configuração, banco, dados e integrações antes de ir para produção."

    def add_arguments(self, parser):
        parser.add_argument("--sankhya", action="store_true", help="Testa a conexão com o Sankhya (somente leitura).")

    def handle(self, sankhya=False, **_):
        self.erros = self.avisos = 0
        self.secao("Configuração")
        self.item(not settings.DEBUG, "DEBUG desligado", "DEBUG=true: desligue em produção.")
        chave = settings.SECRET_KEY
        self.item(len(chave) >= 40 and not chave.startswith("dev-") and "troque" not in chave,
                  "DJANGO_SECRET_KEY forte", "DJANGO_SECRET_KEY fraca ou de exemplo: gere uma nova no Secret Manager.")
        self.item(not settings.LOGIN_DESENVOLVIMENTO, "Login só por Google", "LOGIN_DESENVOLVIMENTO=true: desligue.")
        hosts = [h for h in settings.ALLOWED_HOSTS if h not in ("localhost", "127.0.0.1", "api")]
        self.item(bool(hosts), f"ALLOWED_HOSTS: {', '.join(hosts)}", "ALLOWED_HOSTS sem o domínio do sistema.")
        https = [o for o in settings.CSRF_TRUSTED_ORIGINS if o.startswith("https://")]
        self.item(bool(https), "CSRF_TRUSTED_ORIGINS com o endereço https", "CSRF_TRUSTED_ORIGINS sem endereço https.")
        self.item(settings.FRONTEND_URL.startswith("https://"), "FRONTEND_URL em https (links dos e-mails)",
                  "FRONTEND_URL não é https: os links dos e-mails vão apontar para o lugar errado.", aviso=True)
        self.item(bool(settings.GOOGLE_CLIENT_ID), "GOOGLE_CLIENT_ID preenchido", "GOOGLE_CLIENT_ID vazio: ninguém consegue entrar.")
        self.item(bool(settings.GOOGLE_ALLOWED_DOMAINS), f"Domínios permitidos: {', '.join(settings.GOOGLE_ALLOWED_DOMAINS)}",
                  "GOOGLE_ALLOWED_DOMAINS vazio.")
        self.item(bool(settings.EMAIL_HOST), "E-mail (SMTP) configurado",
                  "EMAIL_HOST vazio: avisos por e-mail não saem (só aparecem no sino).", aviso=True)
        self.item(bool(settings.GS_BUCKET_NAME), f"Arquivos no Cloud Storage ({settings.GS_BUCKET_NAME})",
                  "GS_BUCKET_NAME vazio: documentos de fornecedores ficam no disco do contêiner e se perdem.", aviso=True)
        self.item((settings.FRONTEND_DIST / "index.html").exists(), "Front-end compilado presente",
                  f"Front-end não encontrado em {settings.FRONTEND_DIST} (use a imagem de produção).")

        self.secao("Banco e fila")
        from django.db import connection
        from django.db.migrations.executor import MigrationExecutor

        try:
            pendentes = MigrationExecutor(connection).migration_plan(MigrationExecutor(connection).loader.graph.leaf_nodes())
            self.item(not pendentes, "Banco acessível e migrações aplicadas",
                      f"{len(pendentes)} migração(ões) pendente(s): rode python manage.py migrate.")
        except Exception as e:  # noqa: BLE001
            self.item(False, "", f"Banco inacessível: {e}")
            return self.fim()
        from sankhya.monitoramento import saude

        self.item(saude()["fila"], "Redis acessível", "Redis (REDIS_URL) inacessível: rotinas e e-mails param.")

        self.secao("Dados")
        from cadastros.models import TopSankhya
        from contas.models import Usuario
        from pedidos.models import PedidoCompra

        exemplo = PedidoCompra.objects.filter(exemplo=True).count() + Usuario.objects.filter(email__endswith="@exemplo.com.br").count()
        self.item(exemplo == 0, "Nenhum dado de EXEMPLO", f"{exemplo} registro(s) de EXEMPLO no banco: produção deve começar limpa.")
        coord = Usuario.objects.filter(perfil__codigo="coordenador", is_active=True).count()
        self.item(coord > 0, f"{coord} coordenador(es) ativo(s)", "Nenhum coordenador: rode python manage.py criar_coordenador.")
        for tipo in (TopSankhya.Tipo.PEDIDO_COMPRA, TopSankhya.Tipo.NOTA_ENTRADA, TopSankhya.Tipo.REQUISICAO):
            n = len(TopSankhya.codigos(tipo))
            self.item(n > 0, f"TOPs de {tipo.label.lower()}: {n}", f"Nenhuma TOP ativa de {tipo.label.lower()}.")

        self.secao("Sankhya")
        self.item(settings.SANKHYA_ENV == "producao", "SANKHYA_ENV=producao",
                  f"SANKHYA_ENV={settings.SANKHYA_ENV}: em produção use producao.", aviso=True)
        faltando = [n for n in ("SANKHYA_CLIENT_ID", "SANKHYA_CLIENT_SECRET", "SANKHYA_X_TOKEN") if not getattr(settings, n)]
        self.item(not faltando, "Credenciais do Sankhya preenchidas", f"Faltam: {', '.join(faltando)}.")
        self.item(True, f"Leitura do financeiro {'ligada' if settings.SANKHYA_LER_FINANCEIRO else 'desligada'}", "")
        if sankhya and not faltando:
            from sankhya import servicos

            ex = servicos.testar_conexao()
            self.item(ex.situacao == "SUCESSO", f"Conexão com o Sankhya: {ex.mensagem}", f"Conexão com o Sankhya falhou: {ex.mensagem}")
        return self.fim()

    # ---------------------------------------------------------------
    def secao(self, titulo):
        self.stdout.write(self.style.MIGRATE_HEADING(f"\n{titulo}"))

    def item(self, ok, texto_ok, texto_erro, aviso=False):
        if ok:
            self.stdout.write(f"  ✔ {texto_ok}")
        elif aviso:
            self.avisos += 1
            self.stdout.write(self.style.WARNING(f"  ⚠ {texto_erro}"))
        else:
            self.erros += 1
            self.stdout.write(self.style.ERROR(f"  ✖ {texto_erro}"))

    def fim(self):
        self.stdout.write("")
        if self.erros:
            self.stdout.write(self.style.ERROR(f"{self.erros} item(ns) bloqueante(s) e {self.avisos} aviso(s)."))
            raise SystemExit(1)
        self.stdout.write(self.style.SUCCESS(f"Pronto para produção ({self.avisos} aviso(s))."))
