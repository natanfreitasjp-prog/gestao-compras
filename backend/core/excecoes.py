"""Converte erros de regra de negócio (ValidationError do Django, usados nos
serviços) em respostas 400 da API, com a mensagem para o usuário."""

from django.core.exceptions import ValidationError as ErroDjango
from rest_framework import exceptions
from rest_framework.views import exception_handler


def tratar(exc, context):
    if isinstance(exc, ErroDjango):
        if hasattr(exc, "error_dict"):
            exc = exceptions.ValidationError({k: [m for e in v for m in e.messages] for k, v in exc.error_dict.items()})
        else:
            exc = exceptions.ValidationError({"detail": exc.messages[0] if len(exc.messages) == 1 else exc.messages})
    return exception_handler(exc, context)
