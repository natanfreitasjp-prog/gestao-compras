"""Pedidos de compra importados do Sankhya e acompanhados por item.

Três status independentes no pedido (regra do escopo: entrega não se confunde
com NF):
- status_aprovacao: aguardando, aprovado, reprovado, cancelado
- status_entrega: não entregue, parcial, entregue (derivado dos itens)
- status_nf: NF não lançada, NF lançada

Campos de origem ERP só mudam pela sincronização. O comprador registra a
previsão interna e observações em campos próprios.
"""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from cadastros.models import CentroCusto, CondicaoPagamento, Empresa, Fornecedor, ProdutoServico, ProjetoObra
from core.models import ModeloSincronizado


class StatusAprovacao(models.TextChoices):
    AGUARDANDO = "AGUARDANDO", "Aguardando aprovação"
    APROVADO = "APROVADO", "Aprovado"
    REPROVADO = "REPROVADO", "Reprovado"
    CANCELADO = "CANCELADO", "Cancelado"


class StatusEntrega(models.TextChoices):
    NAO_ENTREGUE = "NAO_ENTREGUE", "Não entregue"
    PARCIAL = "PARCIAL", "Parcialmente entregue"
    ENTREGUE = "ENTREGUE", "Entregue"


class StatusNF(models.TextChoices):
    NAO_LANCADA = "NAO_LANCADA", "NF não lançada"
    LANCADA = "LANCADA", "NF lançada"


# Grupo macro do produto (2 primeiros dígitos de 05.00.00.00) -> fluxo.
FLUXO_POR_GRUPO = {"04": "CONSUMO_INTERNO", "05": "SEGURANCA_FERRAMENTAS", "06": "SEGURANCA_FERRAMENTAS",
                   "07": "ATIVOS", "08": "OBRAS"}


def fluxo_por_grupo(grupo: str) -> str:
    digitos = "".join(c for c in (grupo or "") if c.isdigit())
    if not digitos:
        return ""
    if "." not in (grupo or "") and len(digitos) < 8:
        digitos = digitos.zfill(8)  # CODGRUPOPROD numérico perde o zero à esquerda (5000000 = 05.00.00.00)
    return FLUXO_POR_GRUPO.get(digitos[:2], "")


class PedidoCompra(ModeloSincronizado):
    modulo_auditoria = "pedidos"
    campos_erp = (
        "numero", "top_codigo", "empresa", "fornecedor", "projeto", "centro_custo",
        "condicao_pagamento", "codigo_comprador_sankhya", "data_emissao", "data_prevista_erp",
        "valor_total", "observacoes_erp", "status_aprovacao", "data_aprovacao", "status_entrega",
        "data_entrega_efetiva", "status_nf", "data_lancamento_nf",
    )
    campos_nao_auditados = ModeloSincronizado.campos_nao_auditados + ("sincronizado_em",)

    # --- dados do ERP ---
    numero = models.CharField("número do pedido", max_length=30, db_index=True)
    top_codigo = models.PositiveIntegerField("TOP", null=True, blank=True)
    empresa = models.ForeignKey(Empresa, null=True, blank=True, on_delete=models.PROTECT)
    fornecedor = models.ForeignKey(Fornecedor, null=True, blank=True, on_delete=models.PROTECT, related_name="pedidos")
    projeto = models.ForeignKey(ProjetoObra, null=True, blank=True, on_delete=models.PROTECT, related_name="pedidos")
    centro_custo = models.ForeignKey(CentroCusto, null=True, blank=True, on_delete=models.PROTECT)
    condicao_pagamento = models.ForeignKey(CondicaoPagamento, null=True, blank=True, on_delete=models.PROTECT)
    codigo_comprador_sankhya = models.CharField(max_length=20, blank=True)
    data_emissao = models.DateField(null=True, blank=True, db_index=True)
    data_prevista_erp = models.DateField("previsão de entrega (Sankhya)", null=True, blank=True)
    valor_total = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0"))
    observacoes_erp = models.TextField(blank=True)
    status_aprovacao = models.CharField(max_length=12, choices=StatusAprovacao.choices, default=StatusAprovacao.AGUARDANDO, db_index=True)
    data_aprovacao = models.DateTimeField(null=True, blank=True)
    status_entrega = models.CharField(max_length=12, choices=StatusEntrega.choices, default=StatusEntrega.NAO_ENTREGUE, db_index=True)
    data_entrega_efetiva = models.DateField(null=True, blank=True)
    status_nf = models.CharField(max_length=12, choices=StatusNF.choices, default=StatusNF.NAO_LANCADA, db_index=True)
    data_lancamento_nf = models.DateField(null=True, blank=True)

    # --- dados internos ---
    comprador = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="pedidos",
        help_text="Definido pelo código do comprador no Sankhya; o coordenador pode reatribuir.",
    )
    comprador_definido_manualmente = models.BooleanField(default=False)
    previsao_interna = models.DateField("previsão de entrega (follow-up)", null=True, blank=True)
    observacoes_internas = models.TextField(blank=True)
    exemplo = models.BooleanField(default=False, help_text="Dado demonstrativo (EXEMPLO), não real.")
    fluxo = models.CharField(
        max_length=25, blank=True, db_index=True,
        help_text="Fluxo de compra (consumo interno, EPI/ferramentas, ativos, obras, produção), pela TOP "
                  "ou, na TOP 101, pelo grupo dos produtos.",
    )

    class Meta:
        ordering = ["-data_emissao", "-numero"]
        verbose_name = "pedido de compra"
        verbose_name_plural = "pedidos de compra"

    def __str__(self):
        return f"Pedido {self.numero}"

    @property
    def previsao_vigente(self):
        """Previsão usada para prazo: a do follow-up, se houver; senão a do ERP."""
        return self.previsao_interna or self.data_prevista_erp

    @property
    def atrasado(self):
        prev = self.previsao_vigente
        return bool(
            prev and prev < timezone.localdate() and self.status_entrega != StatusEntrega.ENTREGUE
            and self.status_aprovacao not in (StatusAprovacao.CANCELADO, StatusAprovacao.REPROVADO)
        )

    @property
    def dias_atraso(self):
        return (timezone.localdate() - self.previsao_vigente).days if self.atrasado else 0

    def calcular_fluxo(self):
        from cadastros.models import TopSankhya

        top = TopSankhya.objects.filter(codigo=self.top_codigo).first() if self.top_codigo else None
        if top and top.fluxo and top.fluxo != TopSankhya.Fluxo.VARIOS:
            return top.fluxo
        # TOP usada em mais de um fluxo (ex.: 101): decide pelo grupo macro dos produtos.
        for item in self.itens.all():
            fluxo = fluxo_por_grupo(item.produto.grupo if item.produto_id else "")
            if fluxo:
                return fluxo
        return ""

    def calcular_status_entrega(self):
        itens = [i for i in self.itens.all() if not i.cancelado]
        if not itens:
            return self.status_entrega
        if all(i.quantidade_entregue >= i.quantidade_pedida for i in itens):
            return StatusEntrega.ENTREGUE
        if any(i.quantidade_entregue > 0 for i in itens):
            return StatusEntrega.PARCIAL
        return StatusEntrega.NAO_ENTREGUE


class PedidoItem(ModeloSincronizado):
    """Linha do pedido (TGFITE). `codigo_sankhya` = NUNOTA-SEQUENCIA."""

    modulo_auditoria = "pedidos"
    campos_erp = (
        "pedido", "sequencia", "produto", "descricao", "unidade", "quantidade_pedida",
        "quantidade_entregue", "valor_unitario", "valor_total", "cancelado",
    )
    campos_nao_auditados = ModeloSincronizado.campos_nao_auditados + ("sincronizado_em",)

    pedido = models.ForeignKey(PedidoCompra, on_delete=models.PROTECT, related_name="itens")
    sequencia = models.PositiveIntegerField()
    produto = models.ForeignKey(ProdutoServico, null=True, blank=True, on_delete=models.PROTECT, related_name="itens_pedido")
    descricao = models.CharField(max_length=250, blank=True)
    unidade = models.CharField(max_length=10, blank=True)
    quantidade_pedida = models.DecimalField(max_digits=16, decimal_places=4, default=Decimal("0"))
    quantidade_entregue = models.DecimalField(max_digits=16, decimal_places=4, default=Decimal("0"))
    valor_unitario = models.DecimalField(max_digits=16, decimal_places=4, default=Decimal("0"))
    valor_total = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0"))
    cancelado = models.BooleanField(default=False)
    previsao_interna = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["pedido", "sequencia"]
        constraints = [models.UniqueConstraint(fields=["pedido", "sequencia"], name="pedido_item_unico")]
        verbose_name = "item do pedido"
        verbose_name_plural = "itens do pedido"

    def __str__(self):
        return f"{self.pedido.numero} #{self.sequencia}"

    @property
    def saldo(self):
        return max(self.quantidade_pedida - self.quantidade_entregue, Decimal("0"))

    @property
    def status_item(self):
        if self.cancelado:
            return "CANCELADO"
        if self.quantidade_entregue >= self.quantidade_pedida:
            return StatusEntrega.ENTREGUE
        if self.quantidade_entregue > 0:
            return StatusEntrega.PARCIAL
        return StatusEntrega.NAO_ENTREGUE
