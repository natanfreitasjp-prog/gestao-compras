from django.db import migrations

TABELAS = ["fornecedores_contatofornecedor", "fornecedores_avaliacaofornecedor"]
SQL = "\n".join(
    f"CREATE TRIGGER {t}_imutavel BEFORE UPDATE OR DELETE ON {t} "
    f"FOR EACH ROW EXECUTE FUNCTION bloquear_alteracao_historico();"
    for t in TABELAS
)
REVERSO = "\n".join(f"DROP TRIGGER IF EXISTS {t}_imutavel ON {t};" for t in TABELAS)

# Pontos de partida comuns; o coordenador ajusta em Homologação > Configuração.
CATEGORIAS = [
    "Materiais de construção", "Elétrica e hidráulica", "EPI e ferramentas", "Locação de equipamentos",
    "Serviços terceirizados", "Transporte e frete", "Material de escritório e consumo",
]
DOCUMENTOS = [
    # nome, obrigatório, exige validade, dias de aviso, categorias
    ("Cartão CNPJ", True, False, 30, []),
    ("Contrato social ou requerimento de empresário", True, False, 30, []),
    ("Certidão negativa de débitos federais (CND)", True, True, 30, []),
    ("Certificado de regularidade do FGTS (CRF)", True, True, 10, []),
    ("Certidão negativa de débitos trabalhistas (CNDT)", True, True, 30, []),
    ("Certidão negativa estadual", True, True, 30, []),
    ("Certidão negativa municipal", True, True, 30, []),
    ("Dados bancários", True, False, 30, []),
    ("Certificado de aprovação (CA) dos EPIs", True, True, 30, ["EPI e ferramentas"]),
    ("Seguro e documentação dos equipamentos", True, True, 30, ["Locação de equipamentos"]),
    ("Licença ambiental / ANTT", False, True, 30, ["Transporte e frete"]),
]


def padroes(apps, schema_editor):
    Categoria = apps.get_model("cadastros", "CategoriaFornecimento")
    Tipo = apps.get_model("fornecedores", "TipoDocumento")
    cats = {n: Categoria.objects.get_or_create(nome=n)[0] for n in CATEGORIAS}
    for ordem, (nome, obrig, validade, aviso, categorias) in enumerate(DOCUMENTOS):
        t, criado = Tipo.objects.get_or_create(
            nome=nome, defaults={"obrigatorio": obrig, "exige_validade": validade, "dias_aviso": aviso, "ordem": ordem}
        )
        if criado and categorias:
            t.categorias.set([cats[c] for c in categorias])


class Migration(migrations.Migration):
    dependencies = [
        ("fornecedores", "0001_initial"),
        ("cadastros", "0003_categoriafornecimento_fornecedor_contato_cargo_and_more"),
        ("core", "0002_auditoria_imutavel"),
    ]
    operations = [migrations.RunSQL(SQL, REVERSO), migrations.RunPython(padroes, migrations.RunPython.noop)]
