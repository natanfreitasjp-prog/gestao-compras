"""Requisições de compra lidas do Sankhya (TOPs de requisição), ligadas aos
pedidos gerados a partir delas (TGFVAR), com o tempo de cada etapa até a
entrega."""

from decimal import Decimal

from django.conf import settings
from django.db import models

from cadastros.models import CentroCusto, Empresa, ProdutoServico, ProjetoObra
from core.models import ModeloSincronizado
from pedidos.models import PedidoItem, StatusAprovacao


class SituacaoRequisicao(models.TextChoices):
    AGUARDANDO_APROVACAO = "AGUARDANDO_APROVACAO", "Aguardando aprovação"
    APROVADA = "APROVADA", "Aprovada, aguardando compra"
    EM_COMPRA = "EM_COMPRA", "Em compra (parcial)"
    COMPRADA = "COMPRADA", "Comprada, aguardando entrega"
    ENTREGUE = "ENTREGUE", "Entregue"
    REPROVADA = "REPROVADA", "Reprovada"
    CANCELADA = "CANCELADA", "Cancelada"


ABERTAS = [SituacaoRequisicao.AGUARDANDO_APROVACAO, SituacaoRequisicao.APROVADA, SituacaoRequisicao.EM_COMPRA,
           SituacaoRequisicao.COMPRADA]


class Requisicao(ModeloSincronizado):
    modulo_auditoria = "requisicoes"
    campos_erp = (
        "numero", "top_codigo", "empresa", "projeto", "centro_custo", "solicitante_sankhya", "data_emissao",
        "data_necessidade", "valor_total", "observacoes_erp", "status_aprovacao", "data_aprovacao",
    )
    campos_nao_auditados = ModeloSincronizado.campos_nao_auditados + (
        "sincronizado_em", "situacao", "data_primeiro_pedido", "data_comprada", "data_entregue",
    )

    numero = models.CharField(max_length=30, db_index=True)
    top_codigo = models.PositiveIntegerField(null=True, blank=True)
    empresa = models.ForeignKey(Empresa, null=True, blank=True, on_delete=models.PROTECT)
    projeto = models.ForeignKey(ProjetoObra, null=True, blank=True, on_delete=models.PROTECT, related_name="requisicoes")
    centro_custo = models.ForeignKey(CentroCusto, null=True, blank=True, on_delete=models.PROTECT)
    solicitante_sankhya = models.CharField("solicitante (usuário Sankhya)", max_length=60, blank=True)
    data_emissao = models.DateField(null=True, blank=True, db_index=True)
    data_necessidade = models.DateField(null=True, blank=True)
    valor_total = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0"))
    observacoes_erp = models.TextField(blank=True)
    status_aprovacao = models.CharField(max_length=12, choices=StatusAprovacao.choices,
                                        default=StatusAprovacao.AGUARDANDO)
    data_aprovacao = models.DateTimeField(null=True, blank=True)

    # calculados a partir dos pedidos ligados
    situacao = models.CharField(max_length=22, choices=SituacaoRequisicao.choices,
                                default=SituacaoRequisicao.AGUARDANDO_APROVACAO, db_index=True)
    data_primeiro_pedido = models.DateField(null=True, blank=True)
    data_comprada = models.DateField(null=True, blank=True)
    data_entregue = models.DateField(null=True, blank=True)

    # internos
    comprador = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                                  related_name="requisicoes", help_text="Comprador que vai atender a requisição.")
    observacoes_internas = models.TextField(blank=True)
    exemplo = models.BooleanField(default=False)

    class Meta:
        ordering = ["-data_emissao", "-numero"]
        verbose_name = "requisição"
        verbose_name_plural = "requisições"

    def __str__(self):
        return f"Requisição {self.numero}"


class RequisicaoItem(ModeloSincronizado):
    modulo_auditoria = "requisicoes"
    campos_erp = ("requisicao", "sequencia", "produto", "descricao", "unidade", "quantidade", "cancelado")
    campos_nao_auditados = ModeloSincronizado.campos_nao_auditados + ("sincronizado_em",)

    requisicao = models.ForeignKey(Requisicao, on_delete=models.PROTECT, related_name="itens")
    sequencia = models.PositiveIntegerField()
    produto = models.ForeignKey(ProdutoServico, null=True, blank=True, on_delete=models.PROTECT)
    descricao = models.CharField(max_length=250, blank=True)
    unidade = models.CharField(max_length=10, blank=True)
    quantidade = models.DecimalField(max_digits=16, decimal_places=4, default=Decimal("0"))
    cancelado = models.BooleanField(default=False)
    itens_pedido = models.ManyToManyField(PedidoItem, blank=True, related_name="itens_requisicao")

    class Meta:
        ordering = ["requisicao", "sequencia"]
        constraints = [models.UniqueConstraint(fields=["requisicao", "sequencia"], name="requisicao_item_unico")]
