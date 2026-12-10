from rest_framework.permissions import BasePermission


def requer(*permissoes):
    """Permissão DRF: o usuário precisa ter TODAS as permissões listadas.

    Uso: permission_classes = [requer("admin.ver")]
    """

    class _Requer(BasePermission):
        message = "Você não tem permissão para esta ação."

        def has_permission(self, request, view):
            u = request.user
            return bool(u and u.is_authenticated and all(u.tem_permissao(p) for p in permissoes))

    _Requer.__name__ = "Requer_" + "_".join(p.replace(".", "_") for p in permissoes)
    return _Requer


class PermissaoPorAcao(BasePermission):
    """Para ViewSets: define `permissoes_por_acao = {"list": "admin.ver", ...}`."""

    message = "Você não tem permissão para esta ação."

    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated):
            return False
        mapa = getattr(view, "permissoes_por_acao", {})
        exigida = mapa.get(view.action)
        if exigida is None:
            return False  # ação não mapeada = negada por padrão
        return u.tem_permissao(exigida)
