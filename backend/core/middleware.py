from . import contexto


class RequestContextMiddleware:
    """Guarda usuário e IP da requisição para a auditoria."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        usuario = getattr(request, "user", None)
        ip = request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[0].strip() or (
            request.META.get("REMOTE_ADDR")
        )
        ctx = contexto.Contexto(
            usuario_id=usuario.pk if usuario and usuario.is_authenticated else None,
            ip=ip,
        )
        with contexto.usar(ctx):
            return self.get_response(request)
