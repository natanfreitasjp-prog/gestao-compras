"""De-para entre as entidades/campos do Sankhya e os modelos deste sistema.

Os nomes seguem o dicionário de dados padrão do Sankhya Om (TGFCAB, TGFITE,
TGFPAR, TGFPRO, TSIEMP, TCSPRJ, TSICUS, TGFTPV, TSILIB). Eles PRECISAM ser
confirmados no ambiente da empresa (sandbox) antes da produção; se algum campo
tiver outro nome ou houver campo personalizado, ajuste somente este arquivo.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Entidade:
    nome: str  # rootEntity do loadRecords
    tabela: str
    chave: tuple[str, ...]
    campos: tuple[str, ...]
    campo_alteracao: str | None = None  # usado na importação incremental
    filtro_fixo: str | None = None
    extras: dict = field(default_factory=dict)


EMPRESA = Entidade(
    nome="Empresa", tabela="TSIEMP", chave=("CODEMP",),
    campos=("CODEMP", "NOMEFANTASIA", "RAZAOSOCIAL", "CGC"),
)

PROJETO = Entidade(
    nome="Projeto", tabela="TCSPRJ", chave=("CODPROJ",),
    campos=("CODPROJ", "IDENTIFICACAO", "ABREVIATURA", "ATIVO"),
)

CENTRO_CUSTO = Entidade(
    nome="CentroResultado", tabela="TSICUS", chave=("CODCENCUS",),
    campos=("CODCENCUS", "DESCRCENCUS", "ATIVO"),
)

CONDICAO_PAGAMENTO = Entidade(
    nome="TipoNegociacao", tabela="TGFTPV", chave=("CODTIPVENDA",),
    campos=("CODTIPVENDA", "DESCRTIPVENDA", "ATIVO", "DHALTER"),
)

PRODUTO = Entidade(
    nome="Produto", tabela="TGFPRO", chave=("CODPROD",),
    campos=("CODPROD", "DESCRPROD", "CODVOL", "CODGRUPOPROD", "MARCA", "NCM", "REFERENCIA", "ATIVO", "DTALTER"),
    campo_alteracao="DTALTER",
)

FORNECEDOR = Entidade(
    nome="Parceiro", tabela="TGFPAR", chave=("CODPARC",),
    campos=(
        "CODPARC", "NOMEPARC", "RAZAOSOCIAL", "CGC_CPF", "IDENTINSCESTAD", "EMAIL", "TELEFONE",
        "ATIVO", "FORNECEDOR", "DTALTER",
    ),
    campo_alteracao="DTALTER",
    filtro_fixo="this.FORNECEDOR = 'S'",
)

PEDIDO = Entidade(
    nome="CabecalhoNota", tabela="TGFCAB", chave=("NUNOTA",),
    campos=(
        "NUNOTA", "NUMNOTA", "CODEMP", "CODPARC", "CODTIPOPER", "DTNEG", "DTPREVENT", "CODPROJ",
        "CODCENCUS", "CODTIPVENDA", "CODVEND", "CODUSU", "VLRNOTA", "OBSERVACAO", "STATUSNOTA", "PENDENTE",
        "DTALTER",
    ),
    campo_alteracao="DTALTER",
)

ITEM_PEDIDO = Entidade(
    nome="ItemNota", tabela="TGFITE", chave=("NUNOTA", "SEQUENCIA"),
    campos=(
        "NUNOTA", "SEQUENCIA", "CODPROD", "CODVOL", "QTDNEG", "QTDENTREGUE", "VLRUNIT", "VLRTOT", "PENDENTE",
    ),
)

LIBERACAO = Entidade(
    nome="LiberacaoLimite", tabela="TSILIB", chave=("TABELA", "NUCHAVE", "EVENTO", "SEQUENCIA"),
    campos=(
        "NUCHAVE", "TABELA", "EVENTO", "SEQUENCIA", "CODUSUSOLICIT", "DHSOLICIT", "CODUSULIB", "DHLIB",
        "VLRATUAL", "OBSLIB", "REPROVADO",
    ),
)

# Usuários do Sankhya, só para mostrar o nome de quem libera (TSIUSU).
USUARIO_SANKHYA = Entidade(nome="Usuario", tabela="TSIUSU", chave=("CODUSU",), campos=("CODUSU", "NOMEUSU"))

# Financeiro do pedido e das notas (TGFFIN). RECDESP = -1 é despesa (a pagar).
FINANCEIRO = Entidade(
    nome="Financeiro", tabela="TGFFIN", chave=("NUFIN",),
    campos=(
        "NUFIN", "NUNOTA", "DESDOBRAMENTO", "DTNEG", "DTVENC", "VLRDESDOB", "DHBAIXA", "VLRBAIXA", "RECDESP",
        "PROVISAO", "HISTORICO", "DTALTER",
    ),
    campo_alteracao="DTALTER",
    filtro_fixo="this.RECDESP = -1",
)

# Itens da nota de entrada usam a mesma entidade ItemNota (TGFITE).

# Ligação nota de entrada -> pedido de origem, item a item (TGFVAR).
VINCULO_PEDIDO_NOTA = Entidade(
    nome="CompraVendavariosPedido", tabela="TGFVAR", chave=("NUNOTA", "SEQUENCIA", "NUNOTAORIG", "SEQUENCIAORIG"),
    campos=("NUNOTA", "SEQUENCIA", "NUNOTAORIG", "SEQUENCIAORIG", "QTDATENDIDA"),
)

# Situação do pedido no Sankhya (TGFCAB.STATUSNOTA) — usada quando não há
# registro de liberação (TSILIB). L = liberada/confirmada.
STATUSNOTA_APROVADO = {"L"}
# Nota de entrada confirmada (lançada) no Sankhya.
STATUSNOTA_CONFIRMADA = {"L"}
