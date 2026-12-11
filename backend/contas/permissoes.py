"""Catálogo de permissões por módulo e ação, e perfis padrão.

Uma permissão é "modulo.acao". Perfis agrupam permissões e podem ser
criados/ajustados pelo coordenador sem mudar código. Os três perfis abaixo são
criados automaticamente (migração 0002).
"""

MODULOS = {
    "dashboard": "Dashboard gerencial",
    "pedidos": "Pedidos de compra",
    "cadastros": "Cadastros básicos (empresas, obras, centros de custo, condições, produtos)",
    "followup": "Follow-up de pedidos",
    "requisicoes": "Requisições de compra",
    "fornecedores": "Vendor List e homologação",
    "captacao": "Captação de fornecedores e metas",
    "contratos": "Contratos e locações",
    "entregas": "Controle de entregas",
    "tarefas": "Gestão de tarefas",
    "indicadores": "Indicadores de desempenho",
    "relatorios": "Relatórios",
    "sankhya": "Integração Sankhya",
    "admin": "Administração e usuários",
    "auditoria": "Histórico e auditoria",
}

ACOES = {
    "ver": "Visualizar",
    "ver_todos": "Visualizar registros de todos os compradores",
    "criar": "Criar",
    "editar": "Editar",
    "aprovar": "Aprovar",
    "atribuir": "Atribuir responsável / distribuir",
    "exportar": "Exportar",
    "configurar": "Configurar regras",
    "sincronizar": "Disparar sincronização",
}


def _todas():
    return sorted(f"{m}.{a}" for m in MODULOS for a in ACOES)


PERFIS_PADRAO = {
    "COORDENADOR": {
        "nome": "Coordenador",
        "permissoes": _todas(),
    },
    "COMPRADOR": {
        "nome": "Comprador",
        "permissoes": sorted(
            [
                "dashboard.ver",
                "pedidos.ver", "pedidos.criar", "pedidos.editar", "pedidos.exportar",
                "cadastros.ver", "cadastros.criar", "cadastros.editar",
                "followup.ver", "followup.criar",
                "requisicoes.ver",
                "fornecedores.ver", "fornecedores.criar", "fornecedores.editar",
                "captacao.ver", "captacao.criar", "captacao.editar",
                "contratos.ver", "contratos.criar", "contratos.editar",
                "entregas.ver", "entregas.editar",
                "tarefas.ver", "tarefas.criar", "tarefas.editar",
                "indicadores.ver",
                "relatorios.ver", "relatorios.exportar",
                "sankhya.ver",
                "auditoria.ver",
            ]
        ),
    },
    "CONSULTA": {
        "nome": "Consulta",
        "permissoes": sorted(
            f"{m}.ver" for m in MODULOS if m not in ("admin", "sankhya", "indicadores")
        ),
    },
}


def validar(permissoes):
    validas = set(_todas())
    invalidas = [p for p in permissoes if p not in validas]
    if invalidas:
        raise ValueError(f"Permissões inválidas: {', '.join(invalidas)}")
