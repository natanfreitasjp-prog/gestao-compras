"""Cadastros espelhados do Sankhya (somente leitura na interface) e a
configuração das TOPs usadas na importação.

Campos listados em `campos_erp` pertencem ao ERP e só mudam pela
sincronização. Campos internos (ex.: `essencial_obra` do produto) são
editáveis pelo sistema e nunca são sobrescritos pela importação.
"""

from django.db import models

from core.models import ModeloAuditado, ModeloSincronizado


class TopSankhya(ModeloAuditado):
    """Tipo de Operação (TOP) do Sankhya e o papel dela neste sistema."""

    modulo_auditoria = "sankhya"

    class Tipo(models.TextChoices):
        REQUISICAO = "REQUISICAO", "Requisição"
        PEDIDO_REMESSA = "PEDIDO_REMESSA", "Pedido de remessa (atendido pelo estoque)"
        RESERVA = "RESERVA", "Reserva de estoque"
        PEDIDO_COMPRA = "PEDIDO_COMPRA", "Pedido de compra"
        NOTA_ENTRADA = "NOTA_ENTRADA", "Nota fiscal de entrada"
        REMESSA = "REMESSA", "Remessa / saída"
        RETORNO = "RETORNO", "Retorno ao estoque"

    class Fluxo(models.TextChoices):
        CONSUMO_INTERNO = "CONSUMO_INTERNO", "Fluxo 1 · Consumo interno"
        SEGURANCA_FERRAMENTAS = "SEGURANCA_FERRAMENTAS", "Fluxo 2 · Segurança do trabalho e ferramentas"
        ATIVOS = "ATIVOS", "Fluxo 3 · Ativos"
        OBRAS = "OBRAS", "Fluxo 4 · Materiais aplicados em obras"
        PRODUCAO = "PRODUCAO", "Fluxo 4 · Componentes e insumos de produção"
        VARIOS = "VARIOS", "Mais de um fluxo"

    codigo = models.PositiveIntegerField("código da TOP", unique=True)
    descricao = models.CharField(max_length=120)
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    fluxo = models.CharField(max_length=25, choices=Fluxo.choices, blank=True)
    ativo = models.BooleanField(default=True)

    class Meta:
        ordering = ["tipo", "codigo"]
        verbose_name = "TOP do Sankhya"
        verbose_name_plural = "TOPs do Sankhya"

    def __str__(self):
        return f"{self.codigo} - {self.descricao}"

    @classmethod
    def codigos(cls, tipo):
        return list(cls.objects.filter(tipo=tipo, ativo=True).values_list("codigo", flat=True))


class Empresa(ModeloSincronizado):
    modulo_auditoria = "cadastros"
    campos_erp = ("nome", "razao_social", "cnpj", "ativo")

    nome = models.CharField(max_length=120)
    razao_social = models.CharField(max_length=200, blank=True)
    cnpj = models.CharField(max_length=20, blank=True)
    ativo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class ProjetoObra(ModeloSincronizado):
    modulo_auditoria = "cadastros"
    campos_erp = ("nome", "abreviatura", "ativo")

    nome = models.CharField(max_length=200)
    abreviatura = models.CharField(max_length=60, blank=True)
    ativo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nome"]
        verbose_name = "projeto ou obra"
        verbose_name_plural = "projetos e obras"

    def __str__(self):
        return self.abreviatura or self.nome


class CentroCusto(ModeloSincronizado):
    modulo_auditoria = "cadastros"
    campos_erp = ("nome", "ativo")

    nome = models.CharField(max_length=200)
    ativo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nome"]
        verbose_name = "centro de custo"
        verbose_name_plural = "centros de custo"

    def __str__(self):
        return self.nome


class CondicaoPagamento(ModeloSincronizado):
    modulo_auditoria = "cadastros"
    campos_erp = ("nome", "ativo")

    nome = models.CharField(max_length=200)
    ativo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nome"]
        verbose_name = "condição de pagamento"
        verbose_name_plural = "condições de pagamento"

    def __str__(self):
        return self.nome


class ProdutoServico(ModeloSincronizado):
    """Catálogo de produtos e serviços (TGFPRO)."""

    modulo_auditoria = "cadastros"
    campos_erp = ("descricao", "unidade", "grupo", "marca", "ncm", "referencia", "ativo")

    descricao = models.CharField(max_length=250, db_index=True)
    unidade = models.CharField(max_length=10, blank=True)
    grupo = models.CharField(max_length=40, blank=True)
    marca = models.CharField(max_length=80, blank=True)
    ncm = models.CharField(max_length=20, blank=True)
    referencia = models.CharField(max_length=60, blank=True)
    ativo = models.BooleanField(default=True)
    # Campos internos (não vêm do ERP)
    essencial_obra = models.BooleanField(
        "material essencial para a obra", default=False,
        help_text="Entra no cálculo de criticidade dos pedidos.",
    )
    observacoes_compras = models.TextField(blank=True)

    class Meta:
        ordering = ["descricao"]
        verbose_name = "produto ou serviço"
        verbose_name_plural = "produtos e serviços"

    def __str__(self):
        return f"{self.codigo_sankhya or '-'} {self.descricao}"


class Fornecedor(ModeloSincronizado):
    """Parceiros marcados como fornecedor no Sankhya (TGFPAR). A Vendor List
    completa (homologação, documentos) é construída na Fase 3."""

    modulo_auditoria = "fornecedores"
    campos_erp = (
        "razao_social", "nome_fantasia", "cnpj", "inscricao_estadual", "email", "telefone",
        "cidade", "uf", "ativo",
    )

    razao_social = models.CharField(max_length=200, db_index=True)
    nome_fantasia = models.CharField(max_length=200, blank=True)
    cnpj = models.CharField("CNPJ/CPF", max_length=20, blank=True, db_index=True)
    inscricao_estadual = models.CharField(max_length=30, blank=True)
    email = models.CharField(max_length=200, blank=True)
    telefone = models.CharField(max_length=40, blank=True)
    cidade = models.CharField(max_length=80, blank=True)
    uf = models.CharField(max_length=2, blank=True)
    ativo = models.BooleanField(default=True)

    class Meta:
        ordering = ["razao_social"]
        verbose_name_plural = "fornecedores"

    def __str__(self):
        return self.nome_fantasia or self.razao_social
