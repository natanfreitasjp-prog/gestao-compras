"""TOPs da empresa, conforme o mapa de fluxos enviado pelo coordenador
(Saneamento de Grupos e Cadastro de Produtos · Efetivação, slides 7 a 11).

Podem ser ajustadas depois pela tela Integração Sankhya > TOPs.
"""

from django.db import migrations

TOPS = [
    # (código, descrição, tipo, fluxo)
    (1213, "Pedido de requisição", "REQUISICAO", "CONSUMO_INTERNO"),
    (110, "Pedido de compra uso/consumo interno", "PEDIDO_COMPRA", "CONSUMO_INTERNO"),
    (201, "Compra uso/consumo interno (entrada)", "NOTA_ENTRADA", "VARIOS"),
    (1283, "Remessa materiais (sem mov. estoque)", "REMESSA", "CONSUMO_INTERNO"),
    (1287, "Pedido de remessa EPIs e ferramentas", "PEDIDO_REMESSA", "SEGURANCA_FERRAMENTAS"),
    (1286, "Reserva de EPIs e ferramentas", "RESERVA", "SEGURANCA_FERRAMENTAS"),
    (1288, "Remessa (saída para a obra)", "REMESSA", "SEGURANCA_FERRAMENTAS"),
    (1289, "Retorno (volta ao estoque)", "RETORNO", "SEGURANCA_FERRAMENTAS"),
    (101, "Pedido de compra uso/consumo aplicado", "PEDIDO_COMPRA", "VARIOS"),
    (1217, "Pedido de remessa ativos", "PEDIDO_REMESSA", "ATIVOS"),
    (1261, "Reserva ativos", "RESERVA", "ATIVOS"),
    (1262, "Remessa ativo NF-e", "REMESSA", "ATIVOS"),
    (1274, "Retorno de ativos NF-e", "RETORNO", "ATIVOS"),
    (106, "Pedido de compra imobilizado", "PEDIDO_COMPRA", "ATIVOS"),
    (209, "Compra imobilizado (entrada)", "NOTA_ENTRADA", "ATIVOS"),
    (1260, "Pedido de remessa materiais", "PEDIDO_REMESSA", "OBRAS"),
    (1259, "Reserva de materiais (por obra)", "RESERVA", "OBRAS"),
    (1245, "Remessa de materiais", "REMESSA", "OBRAS"),
    (1223, "Retorno de materiais", "RETORNO", "OBRAS"),
    (205, "Compra uso/consumo aplicado (entrada)", "NOTA_ENTRADA", "OBRAS"),
    (401, "Pedido de requisição p/ produção", "REQUISICAO", "PRODUCAO"),
    (402, "Reserva p/ produção", "RESERVA", "PRODUCAO"),
    (107, "Pedido de compra matéria-prima", "PEDIDO_COMPRA", "PRODUCAO"),
    (214, "Compra matéria-prima (entrada)", "NOTA_ENTRADA", "PRODUCAO"),
    (403, "Pedido de requisição miscelâneas", "REQUISICAO", "PRODUCAO"),
    (501, "Requisição miscelâneas (entrega e baixa)", "REMESSA", "PRODUCAO"),
]


def criar(apps, schema_editor):
    Top = apps.get_model("cadastros", "TopSankhya")
    for codigo, descricao, tipo, fluxo in TOPS:
        Top.objects.update_or_create(
            codigo=codigo, defaults={"descricao": descricao, "tipo": tipo, "fluxo": fluxo, "ativo": True}
        )


class Migration(migrations.Migration):
    dependencies = [("cadastros", "0001_initial")]
    operations = [migrations.RunPython(criar, migrations.RunPython.noop)]
