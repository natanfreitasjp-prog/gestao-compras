"""Vendor List: documentos com validade, homologação, contatos, avaliação,
captação de novos fornecedores e metas de cadastro."""

from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from cadastros.models import CategoriaFornecimento, Fornecedor
from core.models import ModeloAuditado
from pedidos.models import PedidoCompra


class TipoDocumento(ModeloAuditado):
    """Documento exigido na homologação (configurável pelo coordenador)."""

    modulo_auditoria = "fornecedores"

    nome = models.CharField(max_length=120, unique=True)
    descricao = models.CharField(max_length=250, blank=True)
    obrigatorio = models.BooleanField(default=True)
    exige_validade = models.BooleanField(default=True)
    dias_aviso = models.PositiveSmallIntegerField(default=30, help_text="Avisar N dias antes do vencimento.")
    categorias = models.ManyToManyField(CategoriaFornecimento, blank=True, related_name="tipos_documento",
                                        help_text="Vazio = exigido de todos os fornecedores.")
    ordem = models.PositiveSmallIntegerField(default=0)
    ativo = models.BooleanField(default=True)

    class Meta:
        ordering = ["ordem", "nome"]
        verbose_name = "tipo de documento"

    def __str__(self):
        return self.nome

    @classmethod
    def exigidos_para(cls, fornecedor: Fornecedor):
        cats = list(fornecedor.categorias.values_list("pk", flat=True))
        qs = cls.objects.filter(ativo=True)
        return qs.filter(models.Q(categorias__isnull=True) | models.Q(categorias__in=cats)).distinct()


def caminho_documento(instance, filename):
    return f"fornecedores/{instance.fornecedor_id}/{timezone.now():%Y%m%d%H%M%S}_{filename}"


class DocumentoFornecedor(ModeloAuditado):
    """Cada envio é um registro. Um novo envio do mesmo tipo substitui o anterior
    (que fica no histórico, nunca é apagado)."""

    modulo_auditoria = "fornecedores"

    class Status(models.TextChoices):
        RECEBIDO = "RECEBIDO", "Recebido (aguardando análise)"
        APROVADO = "APROVADO", "Aprovado"
        REPROVADO = "REPROVADO", "Reprovado"

    fornecedor = models.ForeignKey(Fornecedor, on_delete=models.PROTECT, related_name="documentos")
    tipo = models.ForeignKey(TipoDocumento, on_delete=models.PROTECT, related_name="documentos")
    arquivo = models.FileField(upload_to=caminho_documento, max_length=300)
    nome_arquivo = models.CharField(max_length=200)
    numero = models.CharField(max_length=60, blank=True)
    emissao = models.DateField(null=True, blank=True)
    validade = models.DateField(null=True, blank=True, db_index=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.RECEBIDO, db_index=True)
    analisado_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                                      related_name="+")
    analisado_em = models.DateTimeField(null=True, blank=True)
    motivo_reprovacao = models.TextField(blank=True)
    vigente = models.BooleanField(default=True, help_text="Falso quando substituído por um envio mais novo.")

    class Meta:
        ordering = ["tipo__ordem", "-criado_em"]
        verbose_name = "documento do fornecedor"

    def __str__(self):
        return f"{self.tipo} · {self.fornecedor}"

    @property
    def vencido(self):
        return bool(self.validade and self.validade < timezone.localdate())

    @property
    def situacao(self):
        """RECEBIDO, APROVADO, REPROVADO, VENCIDO ou VENCENDO (aprovado perto do vencimento)."""
        if self.status == self.Status.APROVADO and self.vencido:
            return "VENCIDO"
        if self.status == self.Status.APROVADO and self.validade and (
            self.validade <= timezone.localdate() + timedelta(days=self.tipo.dias_aviso)
        ):
            return "VENCENDO"
        return self.status


class ContatoFornecedor(models.Model):
    """Histórico de contatos com o fornecedor (somente inclusão)."""

    class Canal(models.TextChoices):
        TELEFONE = "TELEFONE", "Telefone"
        EMAIL = "EMAIL", "E-mail"
        WHATSAPP = "WHATSAPP", "WhatsApp"
        REUNIAO = "REUNIAO", "Reunião / visita"
        OUTRO = "OUTRO", "Outro"

    fornecedor = models.ForeignKey(Fornecedor, on_delete=models.PROTECT, related_name="contatos")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    registrado_em = models.DateTimeField(auto_now_add=True)
    canal = models.CharField(max_length=10, choices=Canal.choices)
    assunto = models.CharField(max_length=200)
    descricao = models.TextField(blank=True)

    class Meta:
        ordering = ["-registrado_em"]


class AvaliacaoFornecedor(models.Model):
    """Avaliação de 1 a 5 (prazo, qualidade, atendimento, preço), de preferência
    ligada a um pedido entregue. Somente inclusão."""

    fornecedor = models.ForeignKey(Fornecedor, on_delete=models.PROTECT, related_name="avaliacoes")
    pedido = models.ForeignKey(PedidoCompra, null=True, blank=True, on_delete=models.PROTECT, related_name="avaliacoes")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    registrado_em = models.DateTimeField(auto_now_add=True)
    nota_prazo = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    nota_qualidade = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    nota_atendimento = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    nota_preco = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comentario = models.TextField(blank=True)

    class Meta:
        ordering = ["-registrado_em"]
        constraints = [
            models.UniqueConstraint(fields=["pedido", "usuario"], condition=models.Q(pedido__isnull=False),
                                    name="avaliacao_unica_por_pedido")
        ]

    @property
    def media(self):
        return round((self.nota_prazo + self.nota_qualidade + self.nota_atendimento + self.nota_preco) / 4, 2)


# ---------------- captação ----------------
class Oportunidade(ModeloAuditado):
    """Fornecedor em prospecção, do primeiro contato até o cadastro."""

    modulo_auditoria = "captacao"

    class Etapa(models.TextChoices):
        PROSPECCAO = "PROSPECCAO", "Prospecção"
        CONTATO = "CONTATO", "Contato feito"
        DOCUMENTACAO = "DOCUMENTACAO", "Documentação"
        HOMOLOGACAO = "HOMOLOGACAO", "Em homologação"
        CADASTRADO = "CADASTRADO", "Cadastrado"
        DESCARTADO = "DESCARTADO", "Descartado"

    class Origem(models.TextChoices):
        INDICACAO = "INDICACAO", "Indicação"
        PESQUISA = "PESQUISA", "Pesquisa / internet"
        FEIRA = "FEIRA", "Feira / evento"
        PROCUROU = "PROCUROU", "Fornecedor nos procurou"
        OBRA = "OBRA", "Necessidade de obra"
        OUTRA = "OUTRA", "Outra"

    FUNIL = [Etapa.PROSPECCAO, Etapa.CONTATO, Etapa.DOCUMENTACAO, Etapa.HOMOLOGACAO, Etapa.CADASTRADO]

    nome = models.CharField("empresa", max_length=200)
    cnpj = models.CharField(max_length=20, blank=True, db_index=True)
    categoria = models.ForeignKey(CategoriaFornecimento, null=True, blank=True, on_delete=models.PROTECT)
    contato_nome = models.CharField(max_length=120, blank=True)
    telefone = models.CharField(max_length=40, blank=True)
    email = models.CharField(max_length=200, blank=True)
    cidade = models.CharField(max_length=80, blank=True)
    uf = models.CharField(max_length=2, blank=True)
    origem = models.CharField(max_length=10, choices=Origem.choices, default=Origem.PESQUISA)
    etapa = models.CharField(max_length=13, choices=Etapa.choices, default=Etapa.PROSPECCAO, db_index=True)
    responsavel = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="oportunidades")
    observacoes = models.TextField(blank=True)
    fornecedor = models.OneToOneField(Fornecedor, null=True, blank=True, on_delete=models.PROTECT,
                                      related_name="oportunidade")
    cadastrado_em = models.DateField(null=True, blank=True, db_index=True)
    motivo_descarte = models.TextField(blank=True)

    class Meta:
        ordering = ["-criado_em"]

    def __str__(self):
        return self.nome


class MetaCaptacao(ModeloAuditado):
    """Meta mensal de novos fornecedores cadastrados por comprador."""

    modulo_auditoria = "captacao"

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="metas_captacao")
    mes = models.DateField(help_text="Primeiro dia do mês.")
    quantidade = models.PositiveSmallIntegerField()
    categoria = models.ForeignKey(CategoriaFornecimento, null=True, blank=True, on_delete=models.PROTECT)

    class Meta:
        ordering = ["-mes"]
        constraints = [models.UniqueConstraint(fields=["usuario", "mes", "categoria"], name="meta_unica")]

    def clean(self):
        if self.mes and self.mes.day != 1:
            raise ValidationError({"mes": "Use o primeiro dia do mês."})
