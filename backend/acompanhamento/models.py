"""Acompanhamento: follow-up, recebimento físico, divergências, avisos e
notificações.

Tabelas de histórico (Followup, RecebimentoFisico, AlertaEvento) são somente
inclusão: o banco recusa UPDATE e DELETE (migração 0002).
"""

from datetime import date, timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from pedidos.models import Criticidade, NotaFiscalEntrada, PedidoCompra, PedidoItem


class SomenteInclusao(models.Model):
    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Histórico imutável: registros não podem ser alterados.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Histórico imutável: registros não podem ser apagados.")


# ---------------- configuração ----------------
class Configuracao(models.Model):
    """Parâmetros de prazos e avisos, ajustáveis pelo coordenador (registro único)."""

    dias_aviso_vencimento = models.PositiveSmallIntegerField(
        default=3, help_text="Avisar quando a entrega vencer em até N dias úteis."
    )
    dias_atraso_critico = models.PositiveSmallIntegerField(
        default=5, help_text="Pedido atrasado há mais de N dias úteis vira crítico."
    )
    dias_aprovacao_parada = models.PositiveSmallIntegerField(
        default=3, help_text="Aprovação pendente há mais de N dias úteis vira prioridade alta."
    )
    dias_nf_pendente = models.PositiveSmallIntegerField(
        default=3, help_text="Recebido sem NF lançada há mais de N dias úteis gera divergência."
    )
    dias_lembrete = models.PositiveSmallIntegerField(default=1, help_text="Lembrete após N dias úteis sem tratamento.")
    dias_escalonamento = models.PositiveSmallIntegerField(
        default=2, help_text="Escalonar ao coordenador após N dias úteis sem tratamento."
    )
    tolerancia_preco_pct = models.DecimalField(
        max_digits=5, decimal_places=2, default=0.5, help_text="Diferença de preço tolerada entre pedido e NF (%)."
    )
    hora_resumo_diario = models.PositiveSmallIntegerField(default=8)

    class Meta:
        verbose_name = "configuração de acompanhamento"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def atual(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class RegraFrequencia(models.Model):
    """Frequência de follow-up por nível de criticidade."""

    nivel = models.CharField(max_length=10, choices=Criticidade.choices, unique=True)
    frequencia_dias = models.PositiveSmallIntegerField(help_text="Dias úteis entre acompanhamentos.")

    class Meta:
        verbose_name = "frequência de follow-up"

    PADRAO = {"CRITICA": 1, "ALTA": 2, "MEDIA": 5, "BAIXA": 10}

    @classmethod
    def dias(cls, nivel):
        r = cls.objects.filter(nivel=nivel).values_list("frequencia_dias", flat=True).first()
        return r if r is not None else cls.PADRAO.get(nivel or "MEDIA", 5)


class Feriado(models.Model):
    data = models.DateField(unique=True)
    descricao = models.CharField(max_length=100)

    class Meta:
        ordering = ["data"]


def eh_dia_util(d: date, feriados: set[date]) -> bool:
    return d.weekday() < 5 and d not in feriados


def somar_dias_uteis(inicio: date, dias: int) -> date:
    feriados = set(Feriado.objects.values_list("data", flat=True))
    d, n = inicio, 0
    while n < dias:
        d += timedelta(days=1)
        if eh_dia_util(d, feriados):
            n += 1
    return d


def dias_uteis_entre(inicio: date, fim: date) -> int:
    """Dias úteis decorridos de `inicio` (exclusive) até `fim` (inclusive)."""
    if fim <= inicio:
        return 0
    feriados = set(Feriado.objects.values_list("data", flat=True))
    n, d = 0, inicio
    while d < fim:
        d += timedelta(days=1)
        if eh_dia_util(d, feriados):
            n += 1
    return n


# ---------------- follow-up ----------------
class Followup(SomenteInclusao):
    class Canal(models.TextChoices):
        TELEFONE = "TELEFONE", "Telefone"
        EMAIL = "EMAIL", "E-mail"
        WHATSAPP = "WHATSAPP", "WhatsApp"
        PRESENCIAL = "PRESENCIAL", "Presencial / visita"
        OUTRO = "OUTRO", "Outro"

    pedido = models.ForeignKey(PedidoCompra, on_delete=models.PROTECT, related_name="followups")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="followups")
    registrado_em = models.DateTimeField(auto_now_add=True, db_index=True)
    canal = models.CharField(max_length=12, choices=Canal.choices)
    fornecedor_retornou = models.BooleanField(default=True)
    retorno = models.TextField("retorno recebido / descrição do contato")
    dificuldade = models.TextField(blank=True)
    previsao_anterior = models.DateField(null=True, blank=True)
    previsao_nova = models.DateField(null=True, blank=True)
    justificativa = models.TextField(blank=True, help_text="Obrigatória quando a previsão muda.")
    proxima_data = models.DateField("próximo acompanhamento", null=True, blank=True)
    criticidade_no_registro = models.CharField(max_length=10, blank=True)
    itens = models.ManyToManyField(PedidoItem, blank=True, related_name="followups")

    class Meta:
        ordering = ["-registrado_em"]

    @property
    def mudou_previsao(self):
        return self.previsao_nova is not None and self.previsao_nova != self.previsao_anterior

    @property
    def completo(self):
        """Qualidade: retorno do fornecedor, próxima data e justificativa (se mudou prazo)."""
        return bool(
            self.fornecedor_retornou and self.proxima_data and (not self.mudou_previsao or self.justificativa.strip())
        )


class RecebimentoFisico(SomenteInclusao):
    """Registro interno de que o material chegou (antes ou independente da NF)."""

    item = models.ForeignKey(PedidoItem, on_delete=models.PROTECT, related_name="recebimentos")
    quantidade = models.DecimalField(max_digits=16, decimal_places=4)
    data_recebimento = models.DateField()
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    registrado_em = models.DateTimeField(auto_now_add=True)
    observacao = models.TextField(blank=True)

    class Meta:
        ordering = ["-registrado_em"]


# ---------------- divergências ----------------
class Divergencia(models.Model):
    class Tipo(models.TextChoices):
        QTD_NF_MAIOR = "QTD_NF_MAIOR", "Quantidade na NF maior que a pedida"
        PRECO_DIFERENTE = "PRECO_DIFERENTE", "Preço unitário diferente do pedido"
        PRODUTO_NAO_PEDIDO = "PRODUTO_NAO_PEDIDO", "Produto na NF que não está no pedido"
        UNIDADE_DIFERENTE = "UNIDADE_DIFERENTE", "Unidade diferente do pedido"
        RECEBIDO_SEM_NF = "RECEBIDO_SEM_NF", "Recebido sem NF lançada"

    class Status(models.TextChoices):
        ABERTA = "ABERTA", "Aberta"
        JUSTIFICADA = "JUSTIFICADA", "Justificada"
        RESOLVIDA = "RESOLVIDA", "Resolvida (corrigida no ERP)"

    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    pedido = models.ForeignKey(PedidoCompra, on_delete=models.PROTECT, related_name="divergencias")
    item = models.ForeignKey(PedidoItem, null=True, blank=True, on_delete=models.PROTECT, related_name="divergencias")
    nota = models.ForeignKey(NotaFiscalEntrada, null=True, blank=True, on_delete=models.PROTECT, related_name="divergencias")
    chave = models.CharField(max_length=120, help_text="Identifica a divergência para não duplicar.")
    esperado = models.CharField(max_length=120, blank=True)
    encontrado = models.CharField(max_length=120, blank=True)
    responsavel = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="divergencias")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ABERTA, db_index=True)
    criada_em = models.DateTimeField(auto_now_add=True)
    encerrada_em = models.DateTimeField(null=True, blank=True)
    encerrada_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    justificativa = models.TextField(blank=True)

    class Meta:
        ordering = ["-criada_em"]
        constraints = [
            models.UniqueConstraint(fields=["chave"], condition=models.Q(status="ABERTA"), name="divergencia_aberta_unica")
        ]


# ---------------- avisos e notificações ----------------
class Alerta(models.Model):
    class Tipo(models.TextChoices):
        PEDIDO_VENCENDO = "PEDIDO_VENCENDO", "Entrega se aproximando"
        PEDIDO_ATRASADO = "PEDIDO_ATRASADO", "Pedido extrapolou o prazo"
        FOLLOWUP_VENCIDO = "FOLLOWUP_VENCIDO", "Follow-up vencido"
        TAREFA_VENCENDO = "TAREFA_VENCENDO", "Tarefa perto do prazo"
        TAREFA_ATRASADA = "TAREFA_ATRASADA", "Tarefa atrasada"
        RECEBIDO_SEM_NF = "RECEBIDO_SEM_NF", "Recebido sem NF lançada"
        DIVERGENCIA = "DIVERGENCIA", "Divergência pedido × NF"
        DOCUMENTO_VENCENDO = "DOCUMENTO_VENCENDO", "Documento de fornecedor vencendo"
        DOCUMENTO_VENCIDO = "DOCUMENTO_VENCIDO", "Documento de fornecedor vencido"
        CONTRATO_VENCENDO = "CONTRATO_VENCENDO", "Contrato perto do fim"
        CONTRATO_VENCIDO = "CONTRATO_VENCIDO", "Contrato vencido sem renovação"
        REAJUSTE_PROXIMO = "REAJUSTE_PROXIMO", "Reajuste de contrato próximo"
        DEVOLUCAO_ATRASADA = "DEVOLUCAO_ATRASADA", "Equipamento locado com devolução atrasada"

    class Estado(models.TextChoices):
        ABERTO = "ABERTO", "Aberto"
        CIENTE = "CIENTE", "Ciente"
        ESCALADO = "ESCALADO", "Escalado ao coordenador"
        RESOLVIDO = "RESOLVIDO", "Resolvido"

    class Cor(models.TextChoices):
        VERMELHO = "VERMELHO", "Vermelho"
        LARANJA = "LARANJA", "Laranja"
        AMARELO = "AMARELO", "Amarelo"
        AZUL = "AZUL", "Azul"

    tipo = models.CharField(max_length=20, choices=Tipo.choices, db_index=True)
    chave = models.CharField(max_length=120, help_text="Situação que gerou o aviso (evita duplicar).")
    responsavel = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="alertas")
    pedido = models.ForeignKey(PedidoCompra, null=True, blank=True, on_delete=models.PROTECT, related_name="alertas")
    tarefa = models.ForeignKey("tarefas.Tarefa", null=True, blank=True, on_delete=models.PROTECT, related_name="alertas")
    fornecedor = models.ForeignKey("cadastros.Fornecedor", null=True, blank=True, on_delete=models.PROTECT,
                                   related_name="alertas")
    contrato = models.ForeignKey("contratos.Contrato", null=True, blank=True, on_delete=models.PROTECT,
                                 related_name="alertas")
    titulo = models.CharField(max_length=200)
    mensagem = models.TextField(blank=True)
    cor = models.CharField(max_length=10, choices=Cor.choices)
    critico = models.BooleanField(default=False)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.ABERTO, db_index=True)
    criado_em = models.DateTimeField(auto_now_add=True, db_index=True)
    ciente_em = models.DateTimeField(null=True, blank=True)
    ultimo_lembrete_em = models.DateTimeField(null=True, blank=True)
    escalado_em = models.DateTimeField(null=True, blank=True)
    resolvido_em = models.DateTimeField(null=True, blank=True)
    adiado_ate = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["-criado_em"]
        constraints = [
            models.UniqueConstraint(
                fields=["chave"], condition=~models.Q(estado="RESOLVIDO"), name="alerta_ativo_unico"
            )
        ]

    @property
    def link(self):
        if self.pedido_id:
            return f"/pedidos/{self.pedido_id}"
        if self.tarefa_id:
            return f"/tarefas?abrir={self.tarefa_id}"
        if self.contrato_id:
            return f"/contratos/{self.contrato_id}"
        if self.fornecedor_id:
            return f"/fornecedores/{self.fornecedor_id}"
        return "/"


class AlertaEvento(SomenteInclusao):
    class Tipo(models.TextChoices):
        DISPARO = "DISPARO", "Disparado"
        LEMBRETE = "LEMBRETE", "Lembrete"
        ESCALONAMENTO = "ESCALONAMENTO", "Escalonado ao coordenador"
        CIENTE = "CIENTE", "Ciente"
        ADIAMENTO = "ADIAMENTO", "Adiado"
        RESOLUCAO = "RESOLUCAO", "Resolvido"
        COMENTARIO = "COMENTARIO", "Comentário do coordenador"

    alerta = models.ForeignKey(Alerta, on_delete=models.PROTECT, related_name="eventos")
    tipo = models.CharField(max_length=15, choices=Tipo.choices)
    registrado_em = models.DateTimeField(auto_now_add=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    texto = models.TextField(blank=True)

    class Meta:
        ordering = ["registrado_em"]


class Notificacao(models.Model):
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="notificacoes")
    titulo = models.CharField(max_length=200)
    texto = models.TextField(blank=True)
    link = models.CharField(max_length=200, blank=True)
    cor = models.CharField(max_length=10, blank=True)
    imediata = models.BooleanField(default=False, help_text="Enviada por e-mail na hora (senão, no resumo diário).")
    criada_em = models.DateTimeField(auto_now_add=True, db_index=True)
    lida_em = models.DateTimeField(null=True, blank=True)
    email_enviado_em = models.DateTimeField(null=True, blank=True)
    alerta = models.ForeignKey(Alerta, null=True, blank=True, on_delete=models.PROTECT, related_name="notificacoes")

    class Meta:
        ordering = ["-criada_em"]
