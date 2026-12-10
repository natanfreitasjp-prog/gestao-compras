"""Gestão de tarefas: o coordenador direciona tarefas a um comprador
específico e acompanha ciência, andamento e conclusão."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from cadastros.models import Fornecedor
from core.models import ModeloAuditado
from pedidos.models import Criticidade, PedidoCompra


class Tarefa(ModeloAuditado):
    modulo_auditoria = "tarefas"

    class Status(models.TextChoices):
        NAO_INICIADA = "NAO_INICIADA", "Não iniciada"
        EM_ANDAMENTO = "EM_ANDAMENTO", "Em andamento"
        AGUARDANDO_TERCEIROS = "AGUARDANDO_TERCEIROS", "Aguardando terceiros"
        AGUARDANDO_APROVACAO = "AGUARDANDO_APROVACAO", "Aguardando aprovação"
        CONCLUIDA = "CONCLUIDA", "Concluída"
        CANCELADA = "CANCELADA", "Cancelada"

    class Prioridade(models.TextChoices):
        URGENTE = "URGENTE", "Urgente"
        ALTA = "ALTA", "Alta"
        NORMAL = "NORMAL", "Normal"
        BAIXA = "BAIXA", "Baixa"

    class Categoria(models.TextChoices):
        ACOMPANHAMENTO = "ACOMPANHAMENTO", "Acompanhamento de pedido"
        COTACAO = "COTACAO", "Cotação / negociação"
        FORNECEDOR = "FORNECEDOR", "Cadastro de fornecedor"
        DOCUMENTO = "DOCUMENTO", "Documentação"
        ADMINISTRATIVA = "ADMINISTRATIVA", "Administrativa"
        OUTRA = "OUTRA", "Outra"

    ABERTAS = [Status.NAO_INICIADA, Status.EM_ANDAMENTO, Status.AGUARDANDO_TERCEIROS, Status.AGUARDANDO_APROVACAO]

    titulo = models.CharField(max_length=200)
    descricao = models.TextField(blank=True)
    responsavel = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="tarefas")
    solicitante = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="tarefas_solicitadas")
    prazo = models.DateField(db_index=True)
    prioridade = models.CharField(max_length=10, choices=Prioridade.choices, default=Prioridade.NORMAL)
    criticidade = models.CharField(max_length=10, choices=Criticidade.choices, default=Criticidade.MEDIA)
    status = models.CharField(max_length=22, choices=Status.choices, default=Status.NAO_INICIADA, db_index=True)
    categoria = models.CharField(max_length=15, choices=Categoria.choices, default=Categoria.OUTRA)
    pedido = models.ForeignKey(PedidoCompra, null=True, blank=True, on_delete=models.PROTECT, related_name="tarefas")
    fornecedor = models.ForeignKey(Fornecedor, null=True, blank=True, on_delete=models.PROTECT, related_name="tarefas")
    observacoes = models.TextField(blank=True)
    exige_aprovacao = models.BooleanField(default=False, help_text="Coordenador aprova antes de dar como concluída.")
    exige_followup = models.BooleanField(
        default=False, help_text="Só conclui com um follow-up registrado no pedido após a atribuição."
    )
    ciente_em = models.DateTimeField(null=True, blank=True)
    iniciada_em = models.DateTimeField(null=True, blank=True)
    concluida_em = models.DateTimeField(null=True, blank=True)
    atribuida_em = models.DateTimeField(default=timezone.now)
    followup_evidencia = models.ForeignKey(
        "acompanhamento.Followup", null=True, blank=True, on_delete=models.PROTECT, related_name="tarefas"
    )
    justificativa_conclusao = models.TextField(blank=True)

    class Meta:
        ordering = ["prazo", "-prioridade"]

    def __str__(self):
        return self.titulo

    @property
    def aberta(self):
        return self.status in self.ABERTAS

    @property
    def atrasada(self):
        return self.aberta and self.prazo < timezone.localdate()

    @property
    def concluida_no_prazo(self):
        return self.status == self.Status.CONCLUIDA and self.concluida_em and (
            timezone.localdate(self.concluida_em) <= self.prazo
        )

    def clean(self):
        if self.categoria == self.Categoria.ACOMPANHAMENTO and not self.pedido_id:
            raise ValidationError({"pedido": "Tarefa de acompanhamento precisa estar ligada a um pedido."})


class TarefaAtribuicao(models.Model):
    """Histórico de responsáveis (somente inclusão)."""

    tarefa = models.ForeignKey(Tarefa, on_delete=models.PROTECT, related_name="atribuicoes")
    responsavel_anterior = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+")
    responsavel_novo = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    motivo = models.TextField(blank=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    registrado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["registrado_em"]


class TarefaComentario(models.Model):
    tarefa = models.ForeignKey(Tarefa, on_delete=models.PROTECT, related_name="comentarios")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    texto = models.TextField()
    registrado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["registrado_em"]
