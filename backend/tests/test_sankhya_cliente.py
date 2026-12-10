import json

import pytest
import responses

from sankhya.cliente import ClienteSankhya, ErroAutenticacaoSankhya, ErroSankhya, LimitadorTaxa, interpretar_entities

BASE = "https://api.sandbox.sankhya.com.br"
SERVICO = f"{BASE}/gateway/v1/mge/service.sbr"


def _cliente():
    c = ClienteSankhya("cid", "segredo", "xtoken", ambiente="sandbox", tentativas=2)
    c.limitador = LimitadorTaxa(maximo=10_000)
    c._esperar = lambda t: None
    return c


def _pagina(regs, mais):
    return {
        "status": "1",
        "responseBody": {
            "entities": {
                "total": "3", "hasMoreResult": "true" if mais else "false",
                "metadata": {"fields": {"field": [{"name": "CODPROD"}, {"name": "DESCRPROD"}]}},
                "entity": [{"f0": {"$": c}, "f1": {"$": d}} for c, d in regs],
            }
        },
    }


@responses.activate
def test_autentica_com_oauth_e_x_token():
    responses.post(f"{BASE}/authenticate", json={"access_token": "jwt", "expires_in": 600})
    assert _cliente().autenticar() == "jwt"
    req = responses.calls[0].request
    assert req.headers["X-Token"] == "xtoken"
    assert "grant_type=client_credentials" in req.body
    assert "client_id=cid" in req.body


@responses.activate
def test_credencial_recusada_vira_erro_claro():
    responses.post(f"{BASE}/authenticate", status=401)
    with pytest.raises(ErroAutenticacaoSankhya, match="mesmo ambiente"):
        _cliente().autenticar()


@responses.activate
def test_carregar_todos_percorre_paginas():
    responses.post(f"{BASE}/authenticate", json={"access_token": "jwt", "expires_in": 600})
    responses.post(SERVICO, json=_pagina([("1", "Cimento"), ("2", "Areia")], True))
    responses.post(SERVICO, json=_pagina([("3", "Brita")], False))
    regs = list(_cliente().carregar_todos("Produto", ["CODPROD", "DESCRPROD"]))
    assert [r["DESCRPROD"] for r in regs] == ["Cimento", "Areia", "Brita"]
    corpos = [json.loads(c.request.body) for c in responses.calls if "service.sbr" in c.request.url]
    assert [c["requestBody"]["dataSet"]["offsetPage"] for c in corpos] == ["0", "1"]
    assert responses.calls[1].request.headers["Authorization"] == "Bearer jwt"


@responses.activate
def test_reautentica_quando_token_expira():
    responses.post(f"{BASE}/authenticate", json={"access_token": "jwt1", "expires_in": 600})
    responses.post(f"{BASE}/authenticate", json={"access_token": "jwt2", "expires_in": 600})
    responses.post(SERVICO, status=401)
    responses.post(SERVICO, json=_pagina([("1", "Cimento")], False))
    p = _cliente().carregar_pagina("Produto", ["CODPROD", "DESCRPROD"])
    assert p.registros[0]["CODPROD"] == "1"
    assert responses.calls[-1].request.headers["Authorization"] == "Bearer jwt2"


@responses.activate
def test_erro_de_negocio_do_sankhya():
    responses.post(f"{BASE}/authenticate", json={"access_token": "jwt", "expires_in": 600})
    responses.post(SERVICO, json={"status": "0", "statusMessage": "Entidade inexistente"})
    with pytest.raises(ErroSankhya, match="Entidade inexistente"):
        _cliente().carregar_pagina("Xyz", ["A"])


def test_servico_de_gravacao_e_recusado():
    with pytest.raises(ErroSankhya, match="somente leitura"):
        _cliente().chamar("CRUDServiceProvider.saveRecord", {})


def test_interpreta_registro_unico_sem_metadados():
    p = interpretar_entities({"hasMoreResult": "false", "entity": {"f0": {"$": "7"}}}, ["CODPROD"])
    assert p.registros == [{"CODPROD": "7"}] and not p.tem_mais


@pytest.mark.django_db
def test_testar_conexao_sem_credenciais_registra_falha(settings):
    from sankhya import servicos

    settings.SANKHYA_CLIENT_ID = ""
    ex = servicos.testar_conexao()
    assert ex.situacao == "FALHA"
    assert "não configuradas" in ex.mensagem
