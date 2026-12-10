"""Modelos base compartilhados por todos os módulos.

- `ModeloBase`: id UUID e carimbos de criação/atualização com o usuário.
- `ModeloAuditado`: além disso, grava na auditoria cada campo alterado
  (valor anterior e novo), na mesma transação da alteração.
- `ModeloSincronizado`: registros que podem vir do Sankhya. Campos de origem
  ERP só podem ser alterados pela sincronização, nunca manualmente.
- `Auditoria`: log imutável. Um gatilho no PostgreSQL recusa UPDATE e DELETE
  (ver migração 0002).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction

from . import contexto


class Auditoria(models.Model):
    class Acao(models.TextChoices):
        CRIACAO = "CRIACAO", "Criação"
        ALTERACAO = "ALTERACAO", "Alteração"
        INATIVACAO = "INATIVACAO", "Inativação"
        LOGIN = "LOGIN", "Login"
        LOGIN_NEGADO = "LOGIN_NEGADO", "Login negado"
        SINCRONIZACAO = "SINCRONIZACAO", "Sincronização"

    id = models.BigAutoField(primary_key=True)
    registrado_em = models.DateTimeField(auto_now_add=True, db_index=True)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    ator_sistema = models.CharField(
        max_length=50, blank=True, help_text="Preenchido quando a ação é automática (ex.: Sankhya)."
    )
    ip = models.GenericIPAddressField(null=True, blank=True)
    modulo = models.CharField(max_length=50, db_index=True)
    entidade = models.CharField(max_length=80, db_index=True)
    registro_id = models.CharField(max_length=64, db_index=True)
    registro_descricao = models.CharField(max_length=200, blank=True)
    acao = models.CharField(max_length=20, choices=Acao.choices)
    campo = models.CharField(max_length=80, blank=True)
    valor_anterior = models.JSONField(null=True, blank=True)
    valor_novo = models.JSONField(null=True, blank=True)
    motivo = models.TextField(blank=True)

    class Meta:
        ordering = ["-registrado_em", "-id"]
        indexes = [models.Index(fields=["entidade", "registro_id", "registrado_em"])]
        verbose_name = "registro de auditoria"
        verbose_name_plural = "auditoria"

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("A auditoria é imutável: registros não podem ser alterados.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("A auditoria é imutável: registros não podem ser apagados.")

    @classmethod
    def registrar(cls, *, modulo, entidade, registro_id, acao, campo="", anterior=None,
                  novo=None, descricao="", motivo=None):
        ctx = contexto.atual()
        return cls.objects.create(
            usuario_id=ctx.usuario_id,
            ator_sistema=ctx.ator_sistema,
            ip=ctx.ip,
            modulo=modulo,
            entidade=entidade,
            registro_id=str(registro_id),
            registro_descricao=descricao[:200],
            acao=acao,
            campo=campo,
            valor_anterior=_serializar(anterior),
            valor_novo=_serializar(novo),
            motivo=ctx.motivo if motivo is None else motivo,
        )


def _serializar(valor):
    if valor is None or isinstance(valor, (str, int, float, bool)):
        return valor
    if isinstance(valor, (datetime, date)):
        return valor.isoformat()
    if isinstance(valor, (Decimal, uuid.UUID)):
        return str(valor)
    if isinstance(valor, models.Model):
        return str(valor.pk)
    return str(valor)


class ModeloBase(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, editable=False,
        on_delete=models.PROTECT, related_name="+",
    )
    atualizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, editable=False,
        on_delete=models.PROTECT, related_name="+",
    )

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        usuario_id = contexto.atual().usuario_id
        if self._state.adding and usuario_id and not self.criado_por_id:
            self.criado_por_id = usuario_id
        if usuario_id:
            self.atualizado_por_id = usuario_id
        super().save(*args, **kwargs)


class ModeloAuditado(ModeloBase):
    """Grava cada alteração de campo na auditoria.

    Subclasses definem `modulo_auditoria` e podem listar em
    `campos_nao_auditados` campos técnicos que não precisam de histórico.
    Registros não são apagados: use `inativar()`.
    """

    modulo_auditoria = "geral"
    campos_nao_auditados = ("atualizado_em", "atualizado_por", "criado_em", "criado_por")

    class Meta:
        abstract = True

    def _campos_auditaveis(self):
        for f in self._meta.concrete_fields:
            if f.primary_key or f.name in self.campos_nao_auditados:
                continue
            yield f

    def save(self, *args, **kwargs):
        with transaction.atomic():
            criando = self._state.adding
            anterior = None
            if not criando:
                anterior = type(self).objects.filter(pk=self.pk).first()
            self.validar_alteracao(anterior)
            super().save(*args, **kwargs)
            entidade = self._meta.model_name
            descricao = str(self)
            if criando or anterior is None:
                Auditoria.registrar(
                    modulo=self.modulo_auditoria, entidade=entidade, registro_id=self.pk,
                    acao=Auditoria.Acao.CRIACAO, descricao=descricao,
                )
                return
            for f in self._campos_auditaveis():
                antes, depois = f.value_from_object(anterior), f.value_from_object(self)
                if antes != depois:
                    Auditoria.registrar(
                        modulo=self.modulo_auditoria, entidade=entidade, registro_id=self.pk,
                        acao=Auditoria.Acao.ALTERACAO, campo=f.name, anterior=antes,
                        novo=depois, descricao=descricao,
                    )

    def validar_alteracao(self, anterior):
        """Gancho para regras que impedem certas alterações."""

    def delete(self, *args, **kwargs):
        raise ValidationError("Registros não são apagados. Use inativar() ou cancele o registro.")


class OrigemDado(models.TextChoices):
    ERP = "ERP", "Sankhya"
    MANUAL = "MANUAL", "Manual"


class ModeloSincronizado(ModeloAuditado):
    """Registro que pode vir do Sankhya.

    `campos_erp` lista os campos que pertencem ao ERP. Quando `origem` é ERP,
    só a sincronização (contexto_sistema) pode alterá-los; um usuário que
    tentar mudar recebe erro, para que dado manual nunca sobrescreva o oficial.
    """

    campos_erp: tuple[str, ...] = ()

    origem = models.CharField(max_length=10, choices=OrigemDado.choices, default=OrigemDado.MANUAL)
    codigo_sankhya = models.CharField(max_length=40, null=True, blank=True, unique=True)
    sincronizado_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True

    def validar_alteracao(self, anterior):
        super().validar_alteracao(anterior)
        if anterior is None or anterior.origem != OrigemDado.ERP:
            return
        if contexto.atual().sincronizacao_erp:
            return
        alterados = [
            c for c in ("origem", "codigo_sankhya", *self.campos_erp)
            if getattr(anterior, c) != getattr(self, c)
        ]
        if alterados:
            raise ValidationError(
                "Campos de origem Sankhya não podem ser alterados manualmente: "
                + ", ".join(alterados)
            )
