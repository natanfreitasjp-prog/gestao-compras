"""Contexto da requisição atual (usuário, IP e motivo) para a auditoria.

A auditoria precisa saber QUEM fez cada alteração, inclusive quando ela é
feita dentro de um model.save(). O middleware preenche este contexto a cada
requisição; rotinas em segundo plano (sincronização Sankhya) usam
`contexto_sistema()`.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any


class Contexto:
    _usuario_id: int | None = None
    ip: str | None = None
    motivo: str = ""
    # Quando verdadeiro, a gravação vem da sincronização com o ERP e pode
    # alterar campos de origem Sankhya.
    sincronizacao_erp: bool = False
    ator_sistema: str = ""
    # Requisição Django atual. O usuário é lido dela no momento da gravação,
    # porque a API (DRF) só autentica depois do middleware.
    request: Any = None

    def __init__(self, usuario_id=None, ip=None, motivo="", sincronizacao_erp=False, ator_sistema="", request=None):
        self._usuario_id = usuario_id
        self.ip = ip
        self.motivo = motivo
        self.sincronizacao_erp = sincronizacao_erp
        self.ator_sistema = ator_sistema
        self.request = request

    @property
    def usuario_id(self):
        if self._usuario_id is not None:
            return self._usuario_id
        u = getattr(self.request, "user", None)
        return u.pk if u is not None and getattr(u, "is_authenticated", False) else None


_contexto: ContextVar[Contexto] = ContextVar("contexto_auditoria", default=Contexto())


def atual() -> Contexto:
    return _contexto.get()


@contextmanager
def usar(contexto: Contexto):
    token = _contexto.set(contexto)
    try:
        yield contexto
    finally:
        _contexto.reset(token)


@contextmanager
def contexto_sistema(ator: str = "Sankhya", sincronizacao_erp: bool = True):
    """Para gravações feitas por rotinas automáticas, não por pessoas."""
    with usar(Contexto(ator_sistema=ator, sincronizacao_erp=sincronizacao_erp)) as c:
        yield c


@contextmanager
def motivo(texto: str):
    """Anexa um motivo (justificativa) às alterações feitas dentro do bloco."""
    base = atual()
    with usar(
        Contexto(
            usuario_id=base._usuario_id,
            ip=base.ip,
            motivo=texto,
            sincronizacao_erp=base.sincronizacao_erp,
            ator_sistema=base.ator_sistema,
            request=base.request,
        )
    ) as c:
        yield c
