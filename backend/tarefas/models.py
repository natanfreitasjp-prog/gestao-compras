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
    recorrencia = models.ForeignKey("tarefas.TarefaRecorrente", null=True, blank=True, on_delete=models.PROTECT,
                                    related_name="tarefas")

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


class TarefaRecorrente(ModeloAuditado):
    """Modelo que gera tarefas automaticamente (ex.: toda segunda, conferir
    locações da obra; todo dia 5, cobrar certidões vencidas)."""

    modulo_auditoria = "tarefas"

    class Frequencia(models.TextChoices):
        DIARIA = "DIARIA", "Todo dia útil"
        SEMANAL = "SEMANAL", "Semanal"
        MENSAL = "MENSAL", "Mensal"

    titulo = models.CharField(max_length=200)
    descricao = models.TextField(blank=True)
    responsavel = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="recorrencias")
    solicitante = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    frequencia = models.CharField(max_length=8, choices=Frequencia.choices)
    dia_semana = models.PositiveSmallIntegerField(null=True, blank=True, help_text="0 = segunda ... 4 = sexta.")
    dia_mes = models.PositiveSmallIntegerField(null=True, blank=True, help_text="1 a 28.")
    prazo_dias = models.PositiveSmallIntegerField(default=0, help_text="Dias úteis para concluir após gerada.")
    prioridade = models.CharField(max_length=10, choices=Tarefa.Prioridade.choices, default=Tarefa.Prioridade.NORMAL)
    categoria = models.CharField(max_length=15, choices=Tarefa.Categoria.choices, default=Tarefa.Categoria.ADMINISTRATIVA)
    exige_aprovacao = models.BooleanField(default=False)
    ativo = models.BooleanField(default=True)
    ultima_geracao = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["titulo"]

    def __str__(self):
        return self.titulo

    def clean(self):
        if self.frequencia == self.Frequencia.SEMANAL and self.dia_semana not in range(0, 5):
            raise ValidationError({"dia_semana": "Escolha o dia da semana (segunda a sexta)."})
        if self.frequencia == self.Frequencia.MENSAL and not (self.dia_mes and 1 <= self.dia_mes <= 28):
            raise ValidationError({"dia_mes": "Escolha um dia do mês entre 1 e 28."})

    def vence_em(self, d):
        if self.frequencia == self.Frequencia.DIARIA:
            return d.weekday() < 5
        if self.frequencia == self.Frequencia.SEMANAL:
            return d.weekday() == self.dia_semana
        return d.day == self.dia_mes
