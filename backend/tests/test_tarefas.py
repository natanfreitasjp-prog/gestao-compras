from datetime import timedelta

import pytest
from django.utils import timezone

from acompanhamento import alertas, servicos
from acompanhamento.models import Alerta, Notificacao
from core.models import Auditoria
from pedidos.models import PedidoCompra
from tarefas.models import Tarefa, TarefaAtribuicao

hoje = timezone.localdate


@pytest.fixture
def maria(criar_usuario):
    return criar_usuario("maria@empresa.com.br", first_name="Maria")


def nova(api, responsaveis, **kw):
    dados = {"titulo": "Cobrar fornecedor", "responsaveis": [u.pk for u in responsaveis],
             "prazo": (hoje() + timedelta(days=3)).isoformat(), **kw}
    return api.post("/api/tarefas/", dados, format="json")


@pytest.mark.django_db
def test_coordenador_direciona_tarefa_em_lote_e_notifica(api_como, coordenador, comprador, maria):
    r = nova(api_como(coordenador), [comprador, maria])
    assert r.status_code == 201 and len(r.data) == 2
    assert Notificacao.objects.filter(usuario=comprador, titulo__startswith="Nova tarefa", imediata=True).exists()
    assert TarefaAtribuicao.objects.count() == 2


@pytest.mark.django_db
def test_comprador_so_cria_tarefa_para_si(api_como, comprador, maria):
    api = api_como(comprador)
    assert nova(api, [maria]).status_code == 403
    assert nova(api, [comprador]).status_code == 201


@pytest.mark.django_db
def test_comprador_so_ve_as_proprias(api_como, coordenador, comprador, maria):
    nova(api_como(coordenador), [maria])
    assert api_como(comprador).get("/api/tarefas/").data["count"] == 0


@pytest.mark.django_db
def test_fluxo_ciente_iniciar_concluir_com_aprovacao(api_como, coordenador, comprador):
    tid = nova(api_como(coordenador), [comprador], exige_aprovacao=True).data[0]["id"]
    api = api_como(comprador)
    assert api.post(f"/api/tarefas/{tid}/ciente/").data["ciente_em"]
    assert api.post(f"/api/tarefas/{tid}/status/", {"status": "EM_ANDAMENTO"}, format="json").data["status"] == "EM_ANDAMENTO"
    r = api.post(f"/api/tarefas/{tid}/concluir/", {"justificativa": "Fornecedor confirmou"}, format="json")
    assert r.data["status"] == "AGUARDANDO_APROVACAO"
    assert api.post(f"/api/tarefas/{tid}/aprovar/").status_code == 403
    api = api_como(coordenador)
    assert api.post(f"/api/tarefas/{tid}/devolver/", {"motivo": ""}, format="json").status_code == 400
    assert api.post(f"/api/tarefas/{tid}/aprovar/").data["status"] == "CONCLUIDA"


@pytest.mark.django_db
def test_tarefa_que_exige_followup_so_conclui_com_followup(api_como, coordenador, comprador):
    p = PedidoCompra.objects.create(codigo_sankhya="1", numero="P1", comprador=comprador, status_aprovacao="APROVADO")
    tid = nova(api_como(coordenador), [comprador], categoria="ACOMPANHAMENTO", pedido=str(p.pk),
               exige_followup=True).data[0]["id"]
    api = api_como(comprador)
    r = api.post(f"/api/tarefas/{tid}/concluir/")
    assert r.status_code == 400 and "follow-up" in str(r.data)
    servicos.registrar_followup(p, comprador, canal="TELEFONE", retorno="Confirmado")
    r = api.post(f"/api/tarefas/{tid}/concluir/")
    assert r.status_code == 200 and r.data["status"] == "CONCLUIDA" and r.data["followup_evidencia"]


@pytest.mark.django_db
def test_tarefa_de_acompanhamento_exige_pedido(api_como, coordenador, comprador):
    r = nova(api_como(coordenador), [comprador], categoria="ACOMPANHAMENTO")
    assert r.status_code == 400


@pytest.mark.django_db
def test_reatribuir_exige_motivo_e_registra_historico(api_como, coordenador, comprador, maria):
    tid = nova(api_como(coordenador), [comprador]).data[0]["id"]
    api = api_como(coordenador)
    assert api.post(f"/api/tarefas/{tid}/reatribuir/", {"responsavel": maria.pk}, format="json").status_code == 400
    r = api.post(f"/api/tarefas/{tid}/reatribuir/", {"responsavel": maria.pk, "motivo": "Férias do João"}, format="json")
    assert r.status_code == 200 and r.data["responsavel"] == maria.pk
    assert [a["motivo"] for a in r.data["atribuicoes"]] == ["Criação", "Férias do João"]
    assert Auditoria.objects.filter(entidade="tarefa", campo="responsavel", motivo="Férias do João").exists()


@pytest.mark.django_db
def test_tarefa_atrasada_gera_aviso_que_resolve_ao_concluir(api_como, coordenador, comprador):
    tid = nova(api_como(coordenador), [comprador]).data[0]["id"]
    Tarefa.objects.filter(pk=tid).update(prazo=hoje() - timedelta(days=1))
    alertas.gerar_alertas()
    a = Alerta.objects.get(tipo="TAREFA_ATRASADA")
    assert a.responsavel == comprador
    api_como(comprador).post(f"/api/tarefas/{tid}/concluir/")
    a.refresh_from_db()
    assert a.estado == "RESOLVIDO"


# ---------------- quadro de tarefas internas (kanban manual) ----------------
@pytest.mark.django_db
def test_quadro_move_tarefa_entre_colunas_e_volta_para_nao_iniciada(api_como, coordenador):
    api = api_como(coordenador)
    tid = nova(api, [coordenador]).data[0]["id"]
    for status in ("EM_ANDAMENTO", "AGUARDANDO_TERCEIROS", "NAO_INICIADA"):
        r = api.post(f"/api/tarefas/{tid}/status/", {"status": status}, format="json")
        assert r.status_code == 200 and r.data["status"] == status
    r = api.post(f"/api/tarefas/{tid}/concluir/", {"justificativa": "Fornecedor enviou a proposta"}, format="json")
    assert r.data["status"] == "CONCLUIDA" and r.data["justificativa_conclusao"] == "Fornecedor enviou a proposta"
    ids = [t["id"] for t in api.get("/api/tarefas/?situacao=quadro&tamanho=500").data["results"]]
    assert tid in ids


@pytest.mark.django_db
def test_editar_tarefa_e_resultado_depois_de_concluida(api_como, coordenador):
    api = api_como(coordenador)
    tid = nova(api, [coordenador]).data[0]["id"]
    novo_prazo = (hoje() + timedelta(days=10)).isoformat()
    r = api.post(f"/api/tarefas/{tid}/editar/", {"titulo": "Revisar contrato", "prazo": novo_prazo}, format="json")
    assert r.status_code == 200 and r.data["titulo"] == "Revisar contrato" and r.data["prazo"] == novo_prazo
    ontem = (hoje() - timedelta(days=1)).isoformat()
    assert api.post(f"/api/tarefas/{tid}/editar/", {"prazo": ontem}, format="json").status_code == 400
    api.post(f"/api/tarefas/{tid}/concluir/", {"justificativa": "Feito"}, format="json")
    assert api.post(f"/api/tarefas/{tid}/editar/", {"titulo": "Outro"}, format="json").status_code == 400
    r = api.post(f"/api/tarefas/{tid}/editar/", {"justificativa_conclusao": "Economia de R$ 2 mil"}, format="json")
    assert r.status_code == 200 and r.data["justificativa_conclusao"] == "Economia de R$ 2 mil"


@pytest.mark.django_db
def test_so_quem_criou_edita(api_como, coordenador, comprador):
    tid = nova(api_como(coordenador), [comprador]).data[0]["id"]
    assert api_como(comprador).post(f"/api/tarefas/{tid}/editar/", {"titulo": "X"}, format="json").status_code == 403
