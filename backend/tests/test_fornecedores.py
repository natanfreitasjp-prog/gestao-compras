from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from acompanhamento import alertas
from acompanhamento.models import Alerta, Notificacao
from cadastros.models import CategoriaFornecimento, Fornecedor
from core.models import Auditoria
from fornecedores import servicos
from fornecedores.models import DocumentoFornecedor, Oportunidade, TipoDocumento
from pedidos.models import PedidoCompra
from sankhya import importacao

hoje = timezone.localdate


@pytest.fixture(autouse=True)
def midia(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def forn(comprador):
    return Fornecedor.objects.create(razao_social="Aço Forte Ltda", cnpj="11.222.333/0001-44", responsavel=comprador)


def pdf(nome="doc.pdf"):
    return SimpleUploadedFile(nome, b"%PDF-1.4 teste", content_type="application/pdf")


def enviar(api, f, tipo, **extra):
    dados = {"tipo": tipo.pk, "arquivo": pdf(), **extra}
    return api.post(f"/api/fornecedores/{f.pk}/documentos/", dados, format="multipart")


def aprovar_todos(f, usuario):
    for t in TipoDocumento.exigidos_para(f).filter(obrigatorio=True):
        d = servicos.enviar_documento(f, t, pdf(), usuario, validade=hoje() + timedelta(days=200) if t.exige_validade else None)
        servicos.aprovar_documento(d, usuario)


@pytest.mark.django_db
def test_documentos_padrao_e_exigidos_por_categoria(forn):
    base = TipoDocumento.exigidos_para(forn).count()
    assert base == 8  # documentos gerais
    forn.categorias.set([CategoriaFornecimento.objects.get(nome="EPI e ferramentas")])
    assert TipoDocumento.exigidos_para(forn).count() == base + 1


@pytest.mark.django_db
def test_envio_exige_validade_e_substitui_o_anterior(api_como, comprador, forn):
    api = api_como(comprador)
    cnd = TipoDocumento.objects.get(nome__startswith="Certidão negativa de débitos federais")
    r = enviar(api, forn, cnd)
    assert r.status_code == 400 and "validade" in r.data
    v = (hoje() + timedelta(days=90)).isoformat()
    assert enviar(api, forn, cnd, validade=v).status_code == 201
    assert enviar(api, forn, cnd, validade=v).status_code == 201
    assert DocumentoFornecedor.objects.filter(tipo=cnd).count() == 2
    assert DocumentoFornecedor.objects.filter(tipo=cnd, vigente=True).count() == 1


@pytest.mark.django_db
def test_formato_nao_aceito(api_como, comprador, forn):
    tipo = TipoDocumento.objects.get(nome="Cartão CNPJ")
    r = api_como(comprador).post(f"/api/fornecedores/{forn.pk}/documentos/",
                                 {"tipo": tipo.pk, "arquivo": SimpleUploadedFile("x.exe", b"MZ")}, format="multipart")
    assert r.status_code == 400


@pytest.mark.django_db
def test_so_coordenador_aprova_documento_e_percentual(api_como, comprador, coordenador, forn):
    tipo = TipoDocumento.objects.get(nome="Cartão CNPJ")
    doc_id = enviar(api_como(comprador), forn, tipo).data["id"]
    assert Notificacao.objects.filter(usuario=coordenador, titulo__startswith="Documento para analisar").exists()
    assert api_como(comprador).post(f"/api/documentos-fornecedor/{doc_id}/aprovar/").status_code == 403
    assert api_como(coordenador).post(f"/api/documentos-fornecedor/{doc_id}/aprovar/").data["status"] == "APROVADO"
    ficha = api_como(coordenador).get(f"/api/fornecedores/{forn.pk}/").data
    assert ficha["progresso"]["aprovados"] == 1 and ficha["progresso"]["pct"] == round(100 / 8)


@pytest.mark.django_db
def test_reprovar_documento_exige_motivo_e_avisa_responsavel(api_como, comprador, coordenador, forn):
    tipo = TipoDocumento.objects.get(nome="Cartão CNPJ")
    doc_id = enviar(api_como(comprador), forn, tipo).data["id"]
    api = api_como(coordenador)
    assert api.post(f"/api/documentos-fornecedor/{doc_id}/reprovar/", {"motivo": ""}, format="json").status_code == 400
    r = api.post(f"/api/documentos-fornecedor/{doc_id}/reprovar/", {"motivo": "Ilegível"}, format="json")
    assert r.data["status"] == "REPROVADO"
    assert Notificacao.objects.filter(usuario=comprador, titulo__startswith="Documento reprovado").exists()


@pytest.mark.django_db
def test_homologacao_exige_documentos_ou_restricao(api_como, coordenador, comprador, forn):
    api = api_como(coordenador)
    r = api.post(f"/api/fornecedores/{forn.pk}/homologar/", {}, format="json")
    assert r.status_code == 400 and "pendentes" in str(r.data)
    r = api.post(f"/api/fornecedores/{forn.pk}/homologar/", {"restricao": "Só compras até R$ 5 mil"}, format="json")
    assert r.data["situacao"] == "HOMOLOGADO_RESTRICAO"
    assert Auditoria.objects.filter(entidade="fornecedor", campo="situacao", motivo="Só compras até R$ 5 mil").exists()


@pytest.mark.django_db
def test_fluxo_completo_de_homologacao(api_como, coordenador, comprador, forn):
    api = api_como(comprador)
    assert api.post(f"/api/fornecedores/{forn.pk}/enviar-para-analise/").status_code == 400
    aprovar_todos(forn, coordenador)
    assert api.post(f"/api/fornecedores/{forn.pk}/enviar-para-analise/").data["situacao"] == "EM_ANALISE"
    assert api.post(f"/api/fornecedores/{forn.pk}/homologar/").status_code == 403
    r = api_como(coordenador).post(f"/api/fornecedores/{forn.pk}/homologar/", {"meses": 12}, format="json")
    assert r.data["situacao"] == "HOMOLOGADO" and r.data["progresso"]["pct"] == 100


@pytest.mark.django_db
def test_documento_vencendo_e_vencido_geram_aviso_ao_responsavel(comprador, coordenador, forn):
    t = TipoDocumento.objects.get(nome__startswith="Certificado de regularidade do FGTS")
    d = servicos.enviar_documento(forn, t, pdf(), comprador, validade=hoje() + timedelta(days=5))
    servicos.aprovar_documento(d, coordenador)
    a = Alerta.objects.get(tipo="DOCUMENTO_VENCENDO")
    assert a.responsavel == comprador and a.link == f"/fornecedores/{forn.pk}"
    DocumentoFornecedor.objects.filter(pk=d.pk).update(validade=hoje() - timedelta(days=1))
    alertas.gerar_alertas()
    assert Alerta.objects.filter(tipo="DOCUMENTO_VENCIDO", estado="ABERTO", critico=True).exists()
    ficha_vencido = Fornecedor.objects.filter(pk=forn.pk)
    assert ficha_vencido.exists()
    # envio novo resolve
    servicos.aprovar_documento(servicos.enviar_documento(forn, t, pdf(), comprador, validade=hoje() + timedelta(days=60)), coordenador)
    assert not Alerta.objects.filter(fornecedor=forn).exclude(estado="RESOLVIDO").exists()


@pytest.mark.django_db
def test_campos_do_sankhya_nao_sao_editados(api_como, comprador):
    f = Fornecedor.objects.create(razao_social="ERP Ltda", origem="ERP", codigo_sankhya="50")
    api = api_como(comprador)
    assert api.patch(f"/api/fornecedores/{f.pk}/editar/", {"razao_social": "Outro"}, format="json").status_code == 400
    r = api.patch(f"/api/fornecedores/{f.pk}/editar/", {"contato_nome": "Ana"}, format="json")
    assert r.status_code == 200 and r.data["contato_nome"] == "Ana"


@pytest.mark.django_db
def test_contato_e_avaliacao(api_como, comprador, forn):
    api = api_como(comprador)
    assert api.post(f"/api/fornecedores/{forn.pk}/contatos/", {"canal": "TELEFONE", "assunto": "Prazo"},
                    format="json").status_code == 201
    p = PedidoCompra.objects.create(codigo_sankhya="1", numero="1", fornecedor=forn)
    notas = {"nota_prazo": 5, "nota_qualidade": 4, "nota_atendimento": 3, "nota_preco": 4, "pedido": str(p.pk)}
    assert api.post(f"/api/fornecedores/{forn.pk}/avaliacoes/", notas, format="json").status_code == 201
    assert api.post(f"/api/fornecedores/{forn.pk}/avaliacoes/", notas, format="json").status_code == 400
    forn.refresh_from_db()
    assert float(forn.nota_avaliacao) == 4.0


# ---------------- captação ----------------
@pytest.mark.django_db
def test_captacao_bloqueia_duplicidade(api_como, comprador, forn):
    api = api_como(comprador)
    r = api.post("/api/oportunidades/", {"nome": "Aço Forte", "cnpj": "11222333000144"}, format="json")
    assert r.status_code == 400 and "Vendor List" in str(r.data)
    assert api.post("/api/oportunidades/", {"nome": "Nova", "cnpj": "99.888.777/0001-66"}, format="json").status_code == 201
    r = api.post("/api/oportunidades/", {"nome": "Nova 2", "cnpj": "99888777000166"}, format="json")
    assert r.status_code == 400 and "captação" in str(r.data)


@pytest.mark.django_db
def test_funil_ate_cadastrado_conta_na_meta(api_como, comprador, coordenador):
    cat = CategoriaFornecimento.objects.get(nome="Materiais de construção")
    api = api_como(comprador)
    o = api.post("/api/oportunidades/", {"nome": "Areal Bom", "cnpj": "12345678000199", "categoria": cat.pk},
                 format="json").data
    assert api.post(f"/api/oportunidades/{o['id']}/mover/", {"etapa": "DOCUMENTACAO"}, format="json").status_code == 400
    assert api.post(f"/api/oportunidades/{o['id']}/mover/", {"etapa": "CADASTRADO"}, format="json").status_code == 400
    r = api.post(f"/api/oportunidades/{o['id']}/levar-para-vendor-list/")
    assert r.status_code == 200 and r.data["etapa"] == "DOCUMENTACAO" and r.data["fornecedor"]
    f = Fornecedor.objects.get(pk=r.data["fornecedor"])
    assert f.origem == "MANUAL" and f.responsavel == comprador and list(f.categorias.all()) == [cat]
    mes = hoje().replace(day=1).isoformat()
    assert api.post("/api/metas-captacao/", {"usuario": comprador.pk, "mes": mes, "quantidade": 2},
                    format="json").status_code == 403
    assert api_como(coordenador).post("/api/metas-captacao/", {"usuario": comprador.pk, "mes": mes, "quantidade": 2},
                                      format="json").status_code == 201
    servicos.homologar(f, coordenador, restricao="Teste")
    assert Oportunidade.objects.get(pk=o["id"]).etapa == "CADASTRADO"
    painel = api_como(comprador).get("/api/captacao/painel/").data
    assert painel["metas"][0]["realizado"] == 1 and painel["metas"][0]["pct"] == 50
    assert next(x for x in painel["funil"] if x["etapa"] == "CADASTRADO")["total"] == 1


@pytest.mark.django_db
def test_descartar_exige_motivo_e_comprador_ve_so_as_suas(api_como, comprador, criar_usuario):
    maria = criar_usuario("maria@empresa.com.br")
    api = api_como(comprador)
    o = api.post("/api/oportunidades/", {"nome": "X"}, format="json").data
    assert api.post(f"/api/oportunidades/{o['id']}/mover/", {"etapa": "DESCARTADO"}, format="json").status_code == 400
    assert api.post(f"/api/oportunidades/{o['id']}/mover/", {"etapa": "DESCARTADO", "motivo": "Preço alto"},
                    format="json").status_code == 200
    api_como(maria).post("/api/oportunidades/", {"nome": "Y"}, format="json")
    assert api_como(comprador).get("/api/oportunidades/?encerradas=1").data["count"] == 1


@pytest.mark.django_db
def test_importacao_liga_fornecedor_captado_pelo_cnpj(forn):
    class Cliente:
        def carregar_todos(self, entidade, campos, criterio=None, parametros=None, **_):
            return iter([{"CODPARC": "77", "NOMEPARC": "Aço Forte", "RAZAOSOCIAL": "Aço Forte Ltda",
                          "CGC_CPF": "11222333000144", "ATIVO": "S"}] if entidade == "Parceiro" else [])

    ex = importacao.importar("fornecedores", cliente=Cliente())
    assert ex.situacao == "SUCESSO", ex.mensagem
    assert Fornecedor.objects.count() == 1
    forn.refresh_from_db()
    assert forn.codigo_sankhya == "77" and forn.origem == "ERP" and forn.responsavel is not None
