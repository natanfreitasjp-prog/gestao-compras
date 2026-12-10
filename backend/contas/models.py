from django.contrib.auth.models import AbstractUser, UserManager
from django.core.exceptions import ValidationError
from django.db import models

from core.models import Auditoria
from . import permissoes as catalogo


class Perfil(models.Model):
    codigo = models.SlugField(max_length=30, unique=True)
    nome = models.CharField(max_length=60)
    descricao = models.CharField(max_length=200, blank=True)
    permissoes = models.JSONField(default=list)
    padrao = models.BooleanField(default=False, help_text="Perfil criado pelo sistema.")

    class Meta:
        ordering = ["nome"]
        verbose_name_plural = "perfis"

    def __str__(self):
        return self.nome

    def clean(self):
        try:
            catalogo.validar(self.permissoes)
        except ValueError as e:
            raise ValidationError(str(e)) from e

    def save(self, *args, **kwargs):
        self.clean()
        anterior = None if self._state.adding else Perfil.objects.filter(pk=self.pk).first()
        super().save(*args, **kwargs)
        if anterior and sorted(anterior.permissoes) != sorted(self.permissoes):
            Auditoria.registrar(
                modulo="admin", entidade="perfil", registro_id=self.pk,
                acao=Auditoria.Acao.ALTERACAO, campo="permissoes",
                anterior=sorted(anterior.permissoes), novo=sorted(self.permissoes),
                descricao=self.nome,
            )


class UsuarioManager(UserManager):
    def get_by_natural_key(self, username):
        return self.get(**{f"{self.model.USERNAME_FIELD}__iexact": username})


class Usuario(AbstractUser):
    """Usuário do sistema. O login é feito pela conta Google do Workspace;
    o perfil (Coordenador, Comprador, Consulta) é definido aqui."""

    username = None
    email = models.EmailField("e-mail", unique=True)
    perfil = models.ForeignKey(Perfil, on_delete=models.PROTECT, null=True, related_name="usuarios")
    codigo_sankhya = models.CharField(
        "código do usuário/comprador no Sankhya", max_length=20, blank=True,
        help_text="Liga o usuário ao comprador dos pedidos importados do ERP.",
    )
    google_sub = models.CharField(max_length=64, blank=True, editable=False)
    foto_url = models.URLField(blank=True)
    ultimo_acesso_ip = models.GenericIPAddressField(null=True, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UsuarioManager()

    campos_auditados = ("first_name", "last_name", "email", "perfil", "codigo_sankhya", "is_active")

    class Meta:
        ordering = ["first_name", "last_name"]
        verbose_name = "usuário"

    def __str__(self):
        return self.get_full_name() or self.email

    @property
    def codigo_perfil(self):
        return self.perfil.codigo if self.perfil_id else None

    def tem_permissao(self, permissao: str) -> bool:
        if not self.is_active:
            return False
        if self.is_superuser:
            return True
        return bool(self.perfil_id) and permissao in self.perfil.permissoes

    def lista_permissoes(self):
        if self.is_superuser:
            return sorted(f"{m}.{a}" for m in catalogo.MODULOS for a in catalogo.ACOES)
        return sorted(self.perfil.permissoes) if self.perfil_id else []

    def save(self, *args, **kwargs):
        self.email = (self.email or "").strip().lower()
        criando = self._state.adding
        anterior = None if criando else Usuario.objects.filter(pk=self.pk).first()
        super().save(*args, **kwargs)
        if criando:
            Auditoria.registrar(
                modulo="admin", entidade="usuario", registro_id=self.pk,
                acao=Auditoria.Acao.CRIACAO, descricao=str(self),
            )
            return
        if anterior is None:
            return
        for campo in self.campos_auditados:
            f = self._meta.get_field(campo)
            antes, depois = f.value_from_object(anterior), f.value_from_object(self)
            if antes != depois:
                Auditoria.registrar(
                    modulo="admin", entidade="usuario", registro_id=self.pk,
                    acao=Auditoria.Acao.ALTERACAO, campo=campo, anterior=antes,
                    novo=depois, descricao=str(self),
                )

    def delete(self, *args, **kwargs):
        raise ValidationError("Usuários não são apagados; desative o acesso (is_active=False).")
