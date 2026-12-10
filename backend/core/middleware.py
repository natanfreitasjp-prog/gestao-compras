from . import contexto


class RequestContextMiddleware:
    """Guarda usuário e IP da requisição para a auditoria."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        ip = request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[0].strip() or (
            request.META.get("REMOTE_ADDR")
        )
        ctx = contexto.Contexto(ip=ip, request=request)
        with contexto.usar(ctx):
            return self.get_response(request)
