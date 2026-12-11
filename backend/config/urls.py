from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path, re_path
from rest_framework.routers import DefaultRouter

from acompanhamento import api as acompanhamento
from contas import views as contas
from fornecedores import api as fornecedores
from core.api import AuditoriaLista
from cadastros import api as cadastros
from pedidos import api as pedidos
from requisicoes import api as requisicoes
from contratos import api as contratos
from indicadores import api as indicadores
from relatorios import api as relatorios
from sankhya import api as sankhya
from tarefas import api as tarefas

router = DefaultRouter()
router.register("usuarios", contas.UsuarioViewSet, basename="usuario")
router.register("perfis", contas.PerfilViewSet, basename="perfil")
router.register("pedidos", pedidos.PedidoViewSet, basename="pedido")
router.register("produtos", cadastros.ProdutoViewSet, basename="produto")
router.register("empresas", cadastros.EmpresaViewSet, basename="empresa")
router.register("obras", cadastros.ProjetoViewSet, basename="obra")
router.register("centros-custo", cadastros.CentroCustoViewSet, basename="centro-custo")
router.register("condicoes-pagamento", cadastros.CondicaoPagamentoViewSet, basename="condicao-pagamento")
router.register("fornecedores", fornecedores.FornecedorViewSet, basename="fornecedor")
router.register("documentos-fornecedor", fornecedores.DocumentoViewSet, basename="documento-fornecedor")
router.register("categorias-fornecimento", fornecedores.CategoriaViewSet, basename="categoria-fornecimento")
router.register("tipos-documento", fornecedores.TipoDocumentoViewSet, basename="tipo-documento")
router.register("oportunidades", fornecedores.OportunidadeViewSet, basename="oportunidade")
router.register("metas-captacao", fornecedores.MetaViewSet, basename="meta-captacao")
router.register("requisicoes", requisicoes.RequisicaoViewSet, basename="requisicao")
router.register("contratos", contratos.ContratoViewSet, basename="contrato")
router.register("locacoes", contratos.LocacaoViewSet, basename="locacao")
router.register("metas-indicadores", indicadores.MetaViewSet, basename="meta-indicador")
router.register("tops", sankhya.TopViewSet, basename="top")
router.register("tarefas", tarefas.TarefaViewSet, basename="tarefa")
router.register("tarefas-recorrentes", tarefas.RecorrenteViewSet, basename="tarefa-recorrente")
router.register("avisos", acompanhamento.AlertaViewSet, basename="aviso")
router.register("notificacoes", acompanhamento.NotificacaoViewSet, basename="notificacao")
router.register("divergencias", acompanhamento.DivergenciaViewSet, basename="divergencia")
router.register("frequencias-followup", acompanhamento.RegraFrequenciaViewSet, basename="frequencia")
router.register("feriados", acompanhamento.FeriadoViewSet, basename="feriado")


def saude(request):
    """Verificação de saúde (Cloud Run / balanceador): só confirma que a API responde e o banco está acessível."""
    from django.db import connection

    try:
        with connection.cursor() as c:
            c.execute("SELECT 1")
    except Exception:  # noqa: BLE001
        return JsonResponse({"status": "erro", "banco": False}, status=503)
    return JsonResponse({"status": "ok"})


def spa(request):
    """Rotas do front-end (/pedidos/123 etc.) devolvem o index.html do build, quando ele existe."""
    from django.conf import settings
    from django.http import FileResponse, Http404

    index = settings.FRONTEND_DIST / "index.html"
    if not index.exists():
        raise Http404("Front-end não compilado (rode npm run build ou use a imagem de produção).")
    resp = FileResponse(index.open("rb"), content_type="text/html; charset=utf-8")
    resp["Cache-Control"] = "no-cache"
    return resp


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/saude/", saude),
    path("api/auth/csrf/", contas.csrf),
    path("api/auth/google/", contas.login_google),
    path("api/auth/dev-login/", contas.login_desenvolvimento),
    path("api/auth/sair/", contas.sair),
    path("api/auth/eu/", contas.eu),
    path("api/permissoes/", contas.catalogo_permissoes),
    path("api/opcoes/", contas.opcoes),
    path("api/auditoria/", AuditoriaLista.as_view()),
    path("api/sankhya/status/", sankhya.status_integracao),
    path("api/sankhya/testar-conexao/", sankhya.testar_conexao),
    path("api/sankhya/monitoramento/", sankhya.painel_monitoramento),
    path("api/sankhya/conciliacoes/<uuid:pk>/", sankhya.conciliacao_detalhe),
    path("api/sankhya/conciliar/", sankhya.conciliar_agora),
    path("api/sankhya/sincronizar/", sankhya.sincronizar),
    path("api/sankhya/erros/", sankhya.erros),
    path("api/dashboard/pedidos/", pedidos.dashboard_pedidos),
    path("api/minha-fila/", acompanhamento.minha_fila),
    path("api/requisicoes-painel/", requisicoes.painel_requisicoes),
    path("api/entregas/", pedidos.entregas),
    path("api/calendario/", acompanhamento.calendario),
    path("api/captacao/painel/", fornecedores.painel_captacao),
    path("api/acompanhamento/configuracao/", acompanhamento.configuracao),
    path("api/indicadores/desempenho/", acompanhamento.desempenho),
    path("api/indicadores/painel/", indicadores.painel_indicadores),
    path("api/indicadores/comprador/<int:pk>/", indicadores.painel_comprador),
    path("api/indicadores/configuracao/", indicadores.configuracao),
    path("api/relatorios/", relatorios.lista),
    path("api/relatorios/<slug:chave>/", relatorios.gerar),
    path("api/", include(router.urls)),
    # Por último: qualquer outra rota que não seja da API vai para o front-end.
    re_path(r"^(?!api/|admin/|static/).*$", spa),
]
