"""Rastreamento da integração com o Sankhya.

- SyncExecucao: cada execução (agendada ou manual), com contagens e situação.
- SyncErro: falhas por registro ou gerais, para o coordenador analisar.
- SyncRegistro: cópia bruta do que veio do ERP (histórico de importações).
"""

import uuid

from django.conf import settings
from django.db import models


class SyncExecucao(models.Model):
    class Situacao(models.TextChoices):
        EM_ANDAMENTO = "EM_ANDAMENTO", "Em andamento"
        SUCESSO = "SUCESSO", "Sucesso"
        SUCESSO_COM_ERROS = "SUCESSO_COM_ERROS", "Concluída com erros"
        FALHA = "FALHA", "Falha"

    class Gatilho(models.TextChoices):
        AGENDADO = "AGENDADO", "Agendado"
        MANUAL = "MANUAL", "Manual"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    entidade = models.CharField(max_length=60, db_index=True, help_text="Ex.: conexao, pedidos, produtos")
    gatilho = models.CharField(max_length=10, choices=Gatilho.choices)
    disparado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    ambiente = models.CharField(max_length=10)
    iniciado_em = models.DateTimeField(auto_now_add=True, db_index=True)
    finalizado_em = models.DateTimeField(null=True, blank=True)
    situacao = models.CharField(max_length=20, choices=Situacao.choices, default=Situacao.EM_ANDAMENTO)
    lidos = models.PositiveIntegerField(default=0)
    novos = models.PositiveIntegerField(default=0)
    alterados = models.PositiveIntegerField(default=0)
    erros = models.PositiveIntegerField(default=0)
    mensagem = models.TextField(blank=True)

    class Meta:
        ordering = ["-iniciado_em"]
        verbose_name = "execução de sincronização"
        verbose_name_plural = "execuções de sincronização"

    @property
    def duracao_ms(self):
        if not self.finalizado_em:
            return None
        return int((self.finalizado_em - self.iniciado_em).total_seconds() * 1000)


class SyncErro(models.Model):
    execucao = models.ForeignKey(SyncExecucao, on_delete=models.PROTECT, related_name="lista_erros")
    registrado_em = models.DateTimeField(auto_now_add=True)
    entidade = models.CharField(max_length=60)
    codigo_sankhya = models.CharField(max_length=40, blank=True)
    mensagem = models.TextField()
    dados = models.JSONField(null=True, blank=True)

    class Meta:
        ordering = ["-registrado_em"]


class SyncRegistro(models.Model):
    execucao = models.ForeignKey(SyncExecucao, on_delete=models.PROTECT, related_name="registros")
    recebido_em = models.DateTimeField(auto_now_add=True)
    entidade = models.CharField(max_length=60, db_index=True)
    codigo_sankhya = models.CharField(max_length=40, db_index=True)
    dados = models.JSONField()

    class Meta:
        ordering = ["-recebido_em"]
        indexes = [models.Index(fields=["entidade", "codigo_sankhya", "recebido_em"])]
