"""Contratos e locações: vigência, reajuste, itens locados por obra com
devolução prevista e eventos (medição, renovação, devolução, ocorrência)."""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from cadastros.models import Fornecedor, ProjetoObra
from core.models import ModeloAuditado
from pedidos.models import PedidoCompra


class Contrato(ModeloAuditado):
    modulo_auditoria = "contratos"

    class Tipo(models.TextChoices):
        LOCACAO = "LOCACAO", "Locação de equipamento"
        SERVICO = "SERVICO", "Prestação de serviço"
        FORNECIMENTO = "FORNECIMENTO", "Fornecimento contínuo"
        OUTRO = "OUTRO", "Outro"

    class Status(models.TextChoices):
        ATIVO = "ATIVO", "Ativo"
        ENCERRADO = "ENCERRADO", "Encerrado"
        CANCELADO = "CANCELADO", "Cancelado"

    tipo = models.CharField(max_length=12, choices=Tipo.choices, default=Tipo.LOCACAO)
    numero = models.CharField(max_length=60, blank=True)
    objeto = models.CharField(max_length=250)
    fornecedor = models.ForeignKey(Fornecedor, on_delete=models.PROTECT, related_name="contratos")
    projeto = models.ForeignKey(ProjetoObra, null=True, blank=True, on_delete=models.PROTECT, related_name="contratos")
    responsavel = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="contratos")
    pedido = models.ForeignKey(PedidoCompra, null=True, blank=True, on_delete=models.PROTECT, related_name="contratos",
                               help_text="Pedido do Sankhya que formaliza o contrato, se houver.")
    inicio = models.DateField()
    fim = models.DateField(null=True, blank=True, help_text="Vazio = prazo indeterminado.")
    valor_mensal = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0"))
    valor_total = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0"))
    indice_reajuste = models.CharField(max_length=30, blank=True, help_text="Ex.: IPCA, IGP-M, INCC.")
    data_reajuste = models.DateField(null=True, blank=True)
    renovacao_automatica = models.BooleanField(default=False)
    dias_aviso = models.PositiveSmallIntegerField(default=30, help_text="Avisar N dias antes do fim e do reajuste.")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ATIVO, db_index=True)
    observacoes = models.TextField(blank=True)
    exemplo = models.BooleanField(default=False)

    class Meta:
        ordering = ["fim", "objeto"]

    def __str__(self):
        return f"{self.numero or 'Contrato'} · {self.objeto}"

    @property
    def vencido(self):
        return bool(self.status == self.Status.ATIVO and self.fim and self.fim < timezone.localdate())


class LocacaoItem(ModeloAuditado):
    """Equipamento locado em uma obra."""

    modulo_auditoria = "contratos"

    contrato = models.ForeignKey(Contrato, on_delete=models.PROTECT, related_name="itens")
    descricao = models.CharField(max_length=200)
    identificacao = models.CharField(max_length=80, blank=True, help_text="Patrimônio, placa ou número de série.")
    quantidade = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("1"))
    valor_unitario = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0"))
    periodicidade = models.CharField(max_length=10, choices=[("DIA", "Diária"), ("SEMANA", "Semanal"), ("MES", "Mensal")],
                                     default="MES")
    projeto = models.ForeignKey(ProjetoObra, null=True, blank=True, on_delete=models.PROTECT, related_name="locacoes")
    entrada = models.DateField("chegada na obra", null=True, blank=True)
    devolucao_prevista = models.DateField(null=True, blank=True, db_index=True)
    devolucao = models.DateField("devolvido em", null=True, blank=True)

    class Meta:
        ordering = ["devolucao_prevista", "descricao"]

    def __str__(self):
        return self.descricao

    @property
    def em_uso(self):
        return self.devolucao is None

    @property
    def devolucao_atrasada(self):
        return bool(self.em_uso and self.devolucao_prevista and self.devolucao_prevista < timezone.localdate())


class ContratoEvento(models.Model):
    """Linha do tempo do contrato (somente inclusão)."""

    class Tipo(models.TextChoices):
        MEDICAO = "MEDICAO", "Medição / faturamento"
        RENOVACAO = "RENOVACAO", "Renovação / aditivo"
        REAJUSTE = "REAJUSTE", "Reajuste"
        DEVOLUCAO = "DEVOLUCAO", "Devolução de equipamento"
        OCORRENCIA = "OCORRENCIA", "Ocorrência"
        ENCERRAMENTO = "ENCERRAMENTO", "Encerramento"

    contrato = models.ForeignKey(Contrato, on_delete=models.PROTECT, related_name="eventos")
    item = models.ForeignKey(LocacaoItem, null=True, blank=True, on_delete=models.PROTECT, related_name="eventos")
    tipo = models.CharField(max_length=12, choices=Tipo.choices)
    data = models.DateField(default=timezone.localdate)
    valor = models.DecimalField(max_digits=16, decimal_places=2, null=True, blank=True)
    descricao = models.TextField(blank=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    registrado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-data", "-registrado_em"]
