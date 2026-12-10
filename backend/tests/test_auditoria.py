import pytest
from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.db.utils import DatabaseError

from core import contexto
from core.models import Auditoria


@pytest.mark.django_db
def test_banco_recusa_update_e_delete_na_auditoria():
    a = Auditoria.registrar(modulo="teste", entidade="x", registro_id=1, acao="CRIACAO")
    for sql in (
        "UPDATE core_auditoria SET motivo='adulterado' WHERE id=%s",
        "DELETE FROM core_auditoria WHERE id=%s",
    ):
        with pytest.raises(DatabaseError), transaction.atomic():
            with connection.cursor() as c:
                c.execute(sql, [a.id])
    a.refresh_from_db()
    assert a.motivo == ""


@pytest.mark.django_db
def test_model_recusa_alterar_ou_apagar_auditoria():
    a = Auditoria.registrar(modulo="teste", entidade="x", registro_id=1, acao="CRIACAO")
    a.motivo = "outro"
    with pytest.raises(ValidationError):
        a.save()
    with pytest.raises(ValidationError):
        a.delete()


@pytest.mark.django_db
def test_alteracao_de_usuario_registra_antes_depois_quem_e_motivo(coordenador, comprador, perfis):
    with contexto.usar(contexto.Contexto(usuario_id=coordenador.pk, ip="10.0.0.1")):
        with contexto.motivo("Promoção a coordenador substituto"):
            comprador.perfil = perfis["coordenador"]
            comprador.save()
    reg = Auditoria.objects.get(entidade="usuario", registro_id=str(comprador.pk), campo="perfil")
    assert reg.usuario_id == coordenador.pk
    assert reg.ip == "10.0.0.1"
    assert reg.valor_anterior == perfis["comprador"].pk
    assert reg.valor_novo == perfis["coordenador"].pk
    assert reg.motivo == "Promoção a coordenador substituto"


@pytest.mark.django_db
def test_usuario_nao_pode_ser_apagado(comprador):
    with pytest.raises(ValidationError):
        comprador.delete()


@pytest.mark.django_db
def test_auditoria_api_restrita(api_como, coordenador, comprador, criar_usuario):
    consulta_geral = api_como(comprador).get("/api/auditoria/")
    assert consulta_geral.status_code == 403
    por_registro = api_como(comprador).get(
        "/api/auditoria/", {"entidade": "usuario", "registro_id": str(comprador.pk)}
    )
    assert por_registro.status_code == 200
    assert api_como(coordenador).get("/api/auditoria/").status_code == 200
