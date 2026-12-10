"""Contexto da requisição atual (usuário, IP e motivo) para a auditoria.

A auditoria precisa saber QUEM fez cada alteração, inclusive quando ela é
feita dentro de um model.save(). O middleware preenche este contexto a cada
requisição; rotinas em segundo plano (sincronização Sankhya) usam
`contexto_sistema()`.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass


@dataclass
class Contexto:
    usuario_id: int | None = None
    ip: str | None = None
    motivo: str = ""
    # Quando verdadeiro, a gravação vem da sincronização com o ERP e pode
    # alterar campos de origem Sankhya.
    sincronizacao_erp: bool = False
    ator_sistema: str = ""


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
            usuario_id=base.usuario_id,
            ip=base.ip,
            motivo=texto,
            sincronizacao_erp=base.sincronizacao_erp,
            ator_sistema=base.ator_sistema,
        )
    ) as c:
        yield c
