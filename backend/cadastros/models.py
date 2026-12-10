"""Cadastros espelhados do Sankhya (somente leitura na interface) e a
configuração das TOPs usadas na importação.

Campos listados em `campos_erp` pertencem ao ERP e só mudam pela
sincronização. Campos internos (ex.: `essencial_obra` do produto) são
editáveis pelo sistema e nunca são sobrescritos pela importação.
"""

from django.conf import settings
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


class CategoriaFornecimento(models.Model):
    """O que o fornecedor fornece (ex.: cimento e agregados, EPI, locação de
    equipamentos). Define quais documentos são exigidos na homologação."""

    nome = models.CharField(max_length=100, unique=True)
    descricao = models.CharField(max_length=250, blank=True)
    ativo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nome"]
        verbose_name = "categoria de fornecimento"
        verbose_name_plural = "categorias de fornecimento"

    def __str__(self):
        return self.nome


class SituacaoFornecedor(models.TextChoices):
    EM_CADASTRO = "EM_CADASTRO", "Em cadastro"
    EM_ANALISE = "EM_ANALISE", "Em análise"
    HOMOLOGADO = "HOMOLOGADO", "Homologado"
    HOMOLOGADO_RESTRICAO = "HOMOLOGADO_RESTRICAO", "Homologado com restrição"
    REPROVADO = "REPROVADO", "Reprovado"
    BLOQUEADO = "BLOQUEADO", "Bloqueado"


class Fornecedor(ModeloSincronizado):
    """Fornecedor da Vendor List. Os dados cadastrais vêm do Sankhya (TGFPAR,
    FORNECEDOR='S'); fornecedores captados que ainda não estão no Sankhya entram
    como origem MANUAL. Homologação, categorias, contato e responsável são
    dados internos deste sistema."""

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

    # --- dados internos (Vendor List / homologação) ---
    situacao = models.CharField(max_length=22, choices=SituacaoFornecedor.choices,
                                default=SituacaoFornecedor.EM_CADASTRO, db_index=True)
    categorias = models.ManyToManyField(CategoriaFornecimento, blank=True, related_name="fornecedores")
    responsavel = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                                    related_name="fornecedores_responsavel",
                                    help_text="Comprador que cuida do cadastro e dos documentos.")
    contato_nome = models.CharField(max_length=120, blank=True)
    contato_cargo = models.CharField(max_length=80, blank=True)
    contato_telefone = models.CharField(max_length=40, blank=True)
    contato_email = models.CharField(max_length=200, blank=True)
    site = models.CharField(max_length=200, blank=True)
    observacoes_compras = models.TextField(blank=True)
    homologado_em = models.DateField(null=True, blank=True)
    homologacao_validade = models.DateField("homologação válida até", null=True, blank=True)
    restricao = models.TextField(blank=True, help_text="Restrição da homologação, quando houver.")
    nota_avaliacao = models.DecimalField(max_digits=3, decimal_places=2, null=True, blank=True,
                                         help_text="Média das avaliações (1 a 5).")

    class Meta:
        ordering = ["razao_social"]
        verbose_name_plural = "fornecedores"

    @property
    def homologado(self):
        return self.situacao in (SituacaoFornecedor.HOMOLOGADO, SituacaoFornecedor.HOMOLOGADO_RESTRICAO)

    def __str__(self):
        return self.nome_fantasia or self.razao_social
