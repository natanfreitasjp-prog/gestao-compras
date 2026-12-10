from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from contas import views as contas
from core.api import AuditoriaLista
from cadastros import api as cadastros
from pedidos import api as pedidos
from sankhya import api as sankhya

router = DefaultRouter()
router.register("usuarios", contas.UsuarioViewSet, basename="usuario")
router.register("perfis", contas.PerfilViewSet, basename="perfil")
router.register("pedidos", pedidos.PedidoViewSet, basename="pedido")
router.register("produtos", cadastros.ProdutoViewSet, basename="produto")
router.register("fornecedores", cadastros.FornecedorViewSet, basename="fornecedor")
router.register("tops", sankhya.TopViewSet, basename="top")


def saude(request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/saude/", saude),
    path("api/auth/csrf/", contas.csrf),
    path("api/auth/google/", contas.login_google),
    path("api/auth/dev-login/", contas.login_desenvolvimento),
    path("api/auth/sair/", contas.sair),
    path("api/auth/eu/", contas.eu),
    path("api/permissoes/", contas.catalogo_permissoes),
    path("api/auditoria/", AuditoriaLista.as_view()),
    path("api/sankhya/status/", sankhya.status_integracao),
    path("api/sankhya/testar-conexao/", sankhya.testar_conexao),
    path("api/sankhya/sincronizar/", sankhya.sincronizar),
    path("api/sankhya/erros/", sankhya.erros),
    path("api/dashboard/pedidos/", pedidos.dashboard_pedidos),
    path("api/", include(router.urls)),
]
