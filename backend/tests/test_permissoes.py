import pytest


@pytest.mark.django_db
def test_somente_coordenador_gerencia_usuarios(api_como, coordenador, comprador, perfis):
    assert api_como(comprador).get("/api/usuarios/").status_code == 403
    api = api_como(coordenador)
    assert api.get("/api/usuarios/").status_code == 200
    r = api.post(
        "/api/usuarios/",
        {"email": "Maria@Empresa.com.br", "first_name": "Maria", "perfil": perfis["comprador"].pk},
        format="json",
    )
    assert r.status_code == 201, r.data
    assert r.data["email"] == "maria@empresa.com.br"


@pytest.mark.django_db
def test_nao_existe_exclusao_de_usuario(api_como, coordenador, comprador):
    r = api_como(coordenador).delete(f"/api/usuarios/{comprador.pk}/")
    assert r.status_code in (403, 405)
    comprador.refresh_from_db()
    assert comprador.is_active


@pytest.mark.django_db
def test_coordenador_nao_desativa_a_si_mesmo(api_como, coordenador):
    r = api_como(coordenador).patch(f"/api/usuarios/{coordenador.pk}/", {"is_active": False}, format="json")
    assert r.status_code == 400


@pytest.mark.django_db
def test_perfil_consulta_so_visualiza(criar_usuario):
    u = criar_usuario("leitor@empresa.com.br", "consulta")
    assert u.tem_permissao("pedidos.ver")
    assert not u.tem_permissao("pedidos.editar")
    assert not u.tem_permissao("admin.ver")


@pytest.mark.django_db
def test_perfil_com_permissao_invalida_e_recusado(api_como, coordenador):
    r = api_como(coordenador).post(
        "/api/perfis/", {"codigo": "x", "nome": "X", "permissoes": ["pedidos.voar"]}, format="json"
    )
    assert r.status_code == 400
