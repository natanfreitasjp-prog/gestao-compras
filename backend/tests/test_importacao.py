import pytest
from django.core.exceptions import ValidationError

from cadastros.models import Fornecedor, ProdutoServico, TopSankhya
from core import contexto
from core.models import Auditoria
from pedidos.models import PedidoCompra
from sankhya import importacao
from sankhya.models import SyncExecucao


class ClienteFalso:
    """Simula o loadRecords devolvendo registros por entidade."""

    def __init__(self, dados):
        self.dados = dados
        self.chamadas = []

    def carregar_todos(self, entidade, campos, criterio=None, parametros=None, **_):
        self.chamadas.append((entidade, criterio, parametros))
        return iter(self.dados.get(entidade, []))


def dados_base(**extra):
    d = {
        "Parceiro": [{"CODPARC": "50", "NOMEPARC": "Aço Forte", "RAZAOSOCIAL": "Aço Forte Ltda", "CGC_CPF": "11222333000144", "ATIVO": "S"}],
        "Produto": [
            {"CODPROD": "10", "DESCRPROD": "Cimento CP-II", "CODVOL": "SC", "ATIVO": "S"},
            {"CODPROD": "11", "DESCRPROD": "Areia média", "CODVOL": "M3", "ATIVO": "S"},
        ],
        "CabecalhoNota": [{
            "NUNOTA": "9001", "NUMNOTA": "10245", "CODPARC": "50", "CODTIPOPER": "110", "DTNEG": "01/12/2026",
            "DTPREVENT": "15/12/2026", "VLRNOTA": "1500.50", "CODVEND": "7", "STATUSNOTA": "A",
        }],
        "ItemNota": [
            {"NUNOTA": "9001", "SEQUENCIA": "1", "CODPROD": "10", "CODVOL": "SC", "QTDNEG": "100", "QTDENTREGUE": "100", "VLRUNIT": "10", "VLRTOT": "1000"},
            {"NUNOTA": "9001", "SEQUENCIA": "2", "CODPROD": "11", "CODVOL": "M3", "QTDNEG": "10", "QTDENTREGUE": "4", "VLRUNIT": "50.05", "VLRTOT": "500.50"},
        ],
        "LiberacaoLimite": [{"NUCHAVE": "9001", "TABELA": "TGFCAB", "SEQUENCIA": "1", "DHSOLICIT": "01/12/2026 10:00:00", "DHLIB": "02/12/2026 09:30:00", "REPROVADO": "N"}],
    }
    d.update(extra)
    return d


def importar_tudo(cliente):
    return importacao.importar_varios(["fornecedores", "produtos", "pedidos"], cliente=cliente)


@pytest.mark.django_db
def test_importa_pedido_com_itens_status_e_comprador(criar_usuario):
    comprador = criar_usuario("joao@empresa.com.br", codigo_sankhya="7")
    execs = importar_tudo(ClienteFalso(dados_base()))
    assert [e.situacao for e in execs] == ["SUCESSO"] * 3, [e.mensagem for e in execs]

    p = PedidoCompra.objects.get(codigo_sankhya="9001")
    assert p.numero == "10245"
    assert p.fornecedor.razao_social == "Aço Forte Ltda"
    assert str(p.valor_total) == "1500.50"
    assert p.comprador == comprador
    assert p.status_aprovacao == "APROVADO" and p.data_aprovacao is not None
    assert p.status_entrega == "PARCIAL"  # item 2 tem saldo
    assert p.status_nf == "NAO_LANCADA"  # entrega não se confunde com NF
    saldos = {i.sequencia: i.saldo for i in p.itens.all()}
    assert saldos == {1: 0, 2: 6}


@pytest.mark.django_db
def test_reimportar_nao_duplica_e_registra_mudanca_do_erp(db):
    importar_tudo(ClienteFalso(dados_base()))
    novos = dados_base()
    novos["ItemNota"][1]["QTDENTREGUE"] = "10"
    importar_tudo(ClienteFalso(novos))
    assert PedidoCompra.objects.count() == 1
    p = PedidoCompra.objects.get()
    assert p.itens.count() == 2
    assert p.status_entrega == "ENTREGUE"
    mud = Auditoria.objects.filter(entidade="pedidocompra", campo="status_entrega").first()
    assert mud.ator_sistema == "Sankhya" and mud.valor_novo == "ENTREGUE"


@pytest.mark.django_db
def test_filtra_pelas_tops_de_pedido_configuradas(db):
    c = ClienteFalso(dados_base())
    importacao.importar("pedidos", cliente=c)
    criterio = next(cr for ent, cr, _ in c.chamadas if ent == "CabecalhoNota")
    assert "this.CODTIPOPER IN (101,106,107,110)" in criterio


@pytest.mark.django_db
def test_sem_tops_configuradas_falha_com_mensagem_clara(db):
    TopSankhya.objects.filter(tipo="PEDIDO_COMPRA").update(ativo=False)
    ex = importacao.importar("pedidos", cliente=ClienteFalso(dados_base()))
    assert ex.situacao == "FALHA" and "TOP" in ex.mensagem


@pytest.mark.django_db
def test_segunda_importacao_e_incremental(db):
    c = ClienteFalso(dados_base())
    importacao.importar("produtos", cliente=c)
    importacao.importar("produtos", cliente=c)
    primeira, segunda = [x for x in c.chamadas if x[0] == "Produto"]
    assert primeira[1] is None
    assert segunda[1] == "this.DTALTER >= ?" and segunda[2][0][1] == "D"


@pytest.mark.django_db
def test_usuario_nao_altera_campo_do_erp_mas_altera_campo_interno(comprador):
    importacao.importar("produtos", cliente=ClienteFalso(dados_base()))
    prod = ProdutoServico.objects.get(codigo_sankhya="10")
    with contexto.usar(contexto.Contexto(usuario_id=comprador.pk)):
        prod.essencial_obra = True
        prod.save()  # campo interno: permitido
        prod.descricao = "Outro nome"
        with pytest.raises(ValidationError, match="origem Sankhya"):
            prod.save()


@pytest.mark.django_db
def test_campo_interno_nao_e_sobrescrito_pela_sincronizacao(db):
    c = ClienteFalso(dados_base())
    importacao.importar("produtos", cliente=c)
    ProdutoServico.objects.filter(codigo_sankhya="10").update(essencial_obra=True)
    importacao.importar("produtos", cliente=c, completo=True)
    assert ProdutoServico.objects.get(codigo_sankhya="10").essencial_obra is True


@pytest.mark.django_db
def test_registro_com_erro_nao_para_a_importacao(db):
    dados = dados_base(Produto=[{"CODPROD": "10", "DESCRPROD": "x" * 400}, {"CODPROD": "11", "DESCRPROD": "Areia"}])
    ex = importacao.importar("produtos", cliente=ClienteFalso(dados))
    assert ex.situacao == "SUCESSO_COM_ERROS" and ex.erros == 1
    assert ProdutoServico.objects.filter(codigo_sankhya="11").exists()


@pytest.mark.django_db
def test_reprovacao_na_liberacao(db):
    d = dados_base(LiberacaoLimite=[{"NUCHAVE": "9001", "TABELA": "TGFCAB", "SEQUENCIA": "1", "REPROVADO": "S"}])
    importar_tudo(ClienteFalso(d))
    assert PedidoCompra.objects.get().status_aprovacao == "REPROVADO"


@pytest.mark.django_db
def test_sem_liberacao_usa_statusnota(db):
    d = dados_base(LiberacaoLimite=[])
    d["CabecalhoNota"][0]["STATUSNOTA"] = "L"
    importar_tudo(ClienteFalso(d))
    assert PedidoCompra.objects.get().status_aprovacao == "APROVADO"


@pytest.mark.django_db
def test_comprador_reatribuido_manualmente_nao_volta_na_sincronizacao(api_como, coordenador, criar_usuario):
    criar_usuario("joao@empresa.com.br", codigo_sankhya="7")
    maria = criar_usuario("maria@empresa.com.br")
    importar_tudo(ClienteFalso(dados_base()))
    p = PedidoCompra.objects.get()
    r = api_como(coordenador).post(f"/api/pedidos/{p.pk}/reatribuir/", {"comprador": maria.pk, "motivo": "Férias do João"}, format="json")
    assert r.status_code == 200, r.data
    importacao.importar("pedidos", cliente=ClienteFalso(dados_base()), completo=True)
    p.refresh_from_db()
    assert p.comprador == maria
    assert Auditoria.objects.filter(entidade="pedidocompra", campo="comprador", motivo="Férias do João").exists()


@pytest.mark.parametrize("grupo,esperado", [
    ("5010000", "SEGURANCA_FERRAMENTAS"), ("06.01.00.00", "SEGURANCA_FERRAMENTAS"),
    ("8030000", "OBRAS"), ("08.12.00.00", "OBRAS"), ("", ""), ("99000000", ""),
])
def test_fluxo_por_grupo(grupo, esperado):
    from pedidos.models import fluxo_por_grupo

    assert fluxo_por_grupo(grupo) == esperado


@pytest.mark.django_db
def test_top_101_separa_fluxo_pelo_grupo_do_produto(db):
    d = dados_base()
    d["CabecalhoNota"][0]["CODTIPOPER"] = "101"
    d["Produto"][0]["CODGRUPOPROD"] = "5010000"  # EPI
    d["ItemNota"] = d["ItemNota"][:1]
    importar_tudo(ClienteFalso(d))
    assert PedidoCompra.objects.get().fluxo == "SEGURANCA_FERRAMENTAS"


@pytest.mark.django_db
def test_top_de_fluxo_unico_define_o_fluxo(db):
    importar_tudo(ClienteFalso(dados_base()))  # TOP 110
    assert PedidoCompra.objects.get().fluxo == "CONSUMO_INTERNO"
