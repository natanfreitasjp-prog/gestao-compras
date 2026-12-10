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


class Criticidade(models.TextChoices):
    CRITICA = "CRITICA", "Crítica"
    ALTA = "ALTA", "Alta"
    MEDIA = "MEDIA", "Média"
    BAIXA = "BAIXA", "Baixa"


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
    criticidade = models.CharField(max_length=10, choices=Criticidade.choices, blank=True, db_index=True,
                                   help_text="Calculada automaticamente (prazo, status, impacto, urgência).")
    criticidade_manual = models.CharField(max_length=10, choices=Criticidade.choices, blank=True,
                                          help_text="Definida pelo coordenador; prevalece sobre a calculada.")
    proximo_followup = models.DateField("próximo acompanhamento", null=True, blank=True, db_index=True)
    ultimo_followup_em = models.DateTimeField(null=True, blank=True)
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
    def criticidade_vigente(self):
        return self.criticidade_manual or self.criticidade

    @property
    def encerrado(self):
        return self.status_entrega == StatusEntrega.ENTREGUE or self.status_aprovacao in (
            StatusAprovacao.CANCELADO, StatusAprovacao.REPROVADO)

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
        if all(i.quantidade_atendida >= i.quantidade_pedida for i in itens):
            return StatusEntrega.ENTREGUE
        if any(i.quantidade_atendida > 0 for i in itens):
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
    # Interno: recebimento físico registrado no sistema (antes da NF ser lançada no ERP).
    quantidade_recebida_fisica = models.DecimalField(max_digits=16, decimal_places=4, default=Decimal("0"))

    class Meta:
        ordering = ["pedido", "sequencia"]
        constraints = [models.UniqueConstraint(fields=["pedido", "sequencia"], name="pedido_item_unico")]
        verbose_name = "item do pedido"
        verbose_name_plural = "itens do pedido"

    def __str__(self):
        return f"{self.pedido.numero} #{self.sequencia}"

    @property
    def quantidade_atendida(self):
        """O que já chegou: o maior entre o atendido no ERP (NF lançada) e o
        recebimento físico registrado no sistema."""
        return max(self.quantidade_entregue, self.quantidade_recebida_fisica)

    @property
    def saldo(self):
        return max(self.quantidade_pedida - self.quantidade_atendida, Decimal("0"))

    @property
    def status_item(self):
        if self.cancelado:
            return "CANCELADO"
        if self.quantidade_atendida >= self.quantidade_pedida:
            return StatusEntrega.ENTREGUE
        if self.quantidade_atendida > 0:
            return StatusEntrega.PARCIAL
        return StatusEntrega.NAO_ENTREGUE


class NotaFiscalEntrada(ModeloSincronizado):
    """Nota de entrada (TOPs 201, 205, 209, 214) importada do Sankhya."""

    modulo_auditoria = "pedidos"
    campos_erp = ("numero", "top_codigo", "fornecedor", "data_entrada", "valor_total", "confirmada")
    campos_nao_auditados = ModeloSincronizado.campos_nao_auditados + ("sincronizado_em",)

    numero = models.CharField(max_length=30, db_index=True)
    top_codigo = models.PositiveIntegerField(null=True, blank=True)
    fornecedor = models.ForeignKey(Fornecedor, null=True, blank=True, on_delete=models.PROTECT)
    data_entrada = models.DateField(null=True, blank=True)
    valor_total = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0"))
    confirmada = models.BooleanField(default=False, help_text="Nota confirmada (lançada) no Sankhya.")

    class Meta:
        ordering = ["-data_entrada"]
        verbose_name = "nota fiscal de entrada"
        verbose_name_plural = "notas fiscais de entrada"

    def __str__(self):
        return f"NF {self.numero}"


class NotaFiscalItem(ModeloSincronizado):
    """Item da nota de entrada, ligado ao item do pedido de origem (TGFVAR)."""

    modulo_auditoria = "pedidos"
    campos_erp = ("nota", "sequencia", "produto", "unidade", "quantidade", "valor_unitario", "pedido_item",
                  "quantidade_atendida")
    campos_nao_auditados = ModeloSincronizado.campos_nao_auditados + ("sincronizado_em",)

    nota = models.ForeignKey(NotaFiscalEntrada, on_delete=models.PROTECT, related_name="itens")
    sequencia = models.PositiveIntegerField()
    produto = models.ForeignKey(ProdutoServico, null=True, blank=True, on_delete=models.PROTECT)
    unidade = models.CharField(max_length=10, blank=True)
    quantidade = models.DecimalField(max_digits=16, decimal_places=4, default=Decimal("0"))
    valor_unitario = models.DecimalField(max_digits=16, decimal_places=4, default=Decimal("0"))
    pedido_item = models.ForeignKey(PedidoItem, null=True, blank=True, on_delete=models.PROTECT, related_name="itens_nf")
    pedido = models.ForeignKey(PedidoCompra, null=True, blank=True, on_delete=models.PROTECT, related_name="itens_nf")
    quantidade_atendida = models.DecimalField(max_digits=16, decimal_places=4, default=Decimal("0"),
                                              help_text="Quantidade do pedido atendida por este item (TGFVAR).")

    class Meta:
        ordering = ["nota", "sequencia"]
        constraints = [models.UniqueConstraint(fields=["nota", "sequencia"], name="nf_item_unico")]


class LiberacaoSankhya(ModeloSincronizado):
    """Liberação (aprovação) do Sankhya (TSILIB) de um pedido ou requisição.
    `codigo_sankhya` = TABELA-NUCHAVE-EVENTO-SEQUENCIA. Somente leitura."""

    modulo_auditoria = "pedidos"
    campos_erp = (
        "pedido", "requisicao", "nuchave", "evento", "sequencia", "solicitada_em", "liberada_em", "reprovada",
        "solicitante_codigo", "liberador_codigo", "liberador_nome", "valor", "observacao",
    )
    campos_nao_auditados = ModeloSincronizado.campos_nao_auditados + ("sincronizado_em",)

    pedido = models.ForeignKey(PedidoCompra, null=True, blank=True, on_delete=models.PROTECT, related_name="liberacoes")
    requisicao = models.ForeignKey("requisicoes.Requisicao", null=True, blank=True, on_delete=models.PROTECT,
                                   related_name="liberacoes")
    nuchave = models.PositiveBigIntegerField(db_index=True)
    evento = models.CharField(max_length=10, blank=True)
    sequencia = models.PositiveIntegerField(default=0)
    solicitada_em = models.DateTimeField(null=True, blank=True)
    liberada_em = models.DateTimeField(null=True, blank=True)
    reprovada = models.BooleanField(default=False)
    solicitante_codigo = models.CharField(max_length=20, blank=True)
    liberador_codigo = models.CharField(max_length=20, blank=True)
    liberador_nome = models.CharField(max_length=120, blank=True)
    valor = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0"))
    observacao = models.TextField(blank=True)

    class Meta:
        ordering = ["nuchave", "sequencia"]
        verbose_name = "liberação do Sankhya"
        verbose_name_plural = "liberações do Sankhya"

    @property
    def situacao(self):
        if self.reprovada:
            return "REPROVADA"
        return "LIBERADA" if self.liberada_em else "PENDENTE"


class ParcelaFinanceira(ModeloSincronizado):
    """Parcela do financeiro (TGFFIN) gerada pelo pedido ou pela nota de entrada.
    `codigo_sankhya` = NUFIN. Somente leitura; só é importada se a leitura do
    financeiro estiver liberada (SANKHYA_LER_FINANCEIRO)."""

    modulo_auditoria = "pedidos"
    campos_erp = (
        "pedido", "nota", "nunota", "desdobramento", "data_negociacao", "vencimento", "valor", "data_baixa",
        "valor_baixa", "provisao", "historico",
    )
    campos_nao_auditados = ModeloSincronizado.campos_nao_auditados + ("sincronizado_em",)

    pedido = models.ForeignKey(PedidoCompra, null=True, blank=True, on_delete=models.PROTECT, related_name="parcelas")
    nota = models.ForeignKey(NotaFiscalEntrada, null=True, blank=True, on_delete=models.PROTECT, related_name="parcelas")
    nunota = models.PositiveBigIntegerField(null=True, blank=True, db_index=True)
    desdobramento = models.CharField(max_length=10, blank=True)
    data_negociacao = models.DateField(null=True, blank=True)
    vencimento = models.DateField(null=True, blank=True)
    valor = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0"))
    data_baixa = models.DateField(null=True, blank=True)
    valor_baixa = models.DecimalField(max_digits=16, decimal_places=2, default=Decimal("0"))
    provisao = models.BooleanField(default=False, help_text="Provisão (previsão) gerada pelo pedido, ainda sem NF.")
    historico = models.TextField(blank=True)

    class Meta:
        ordering = ["vencimento", "desdobramento"]
        verbose_name = "parcela financeira"
        verbose_name_plural = "parcelas financeiras"

    def situacao(self, hoje=None):
        if self.data_baixa:
            return "PAGA"
        if self.vencimento and self.vencimento < (hoje or timezone.localdate()):
            return "VENCIDA"
        return "A_VENCER"
