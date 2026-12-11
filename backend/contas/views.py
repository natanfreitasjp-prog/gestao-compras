from django.conf import settings
from django.contrib.auth import login, logout
from django.middleware.csrf import get_token
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from core import contexto
from core.models import Auditoria

from . import google
from .drf import PermissaoPorAcao
from .models import Perfil, Usuario
from .serializers import EuSerializer, PerfilSerializer, UsuarioSerializer


def _ip(request):
    return request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[0].strip() or request.META.get(
        "REMOTE_ADDR"
    )


def _negar(request, email, motivo):
    with contexto.usar(contexto.Contexto(ip=_ip(request), ator_sistema="login")):
        Auditoria.registrar(
            modulo="admin", entidade="usuario", registro_id=email or "-",
            acao=Auditoria.Acao.LOGIN_NEGADO, descricao=email or "", motivo=motivo,
        )
    return Response({"detail": motivo}, status=status.HTTP_403_FORBIDDEN)


def _entrar(request, usuario):
    login(request, usuario, backend="django.contrib.auth.backends.ModelBackend")
    usuario.ultimo_acesso_ip = _ip(request)
    Usuario.objects.filter(pk=usuario.pk).update(ultimo_acesso_ip=usuario.ultimo_acesso_ip)
    with contexto.usar(contexto.Contexto(usuario_id=usuario.pk, ip=_ip(request))):
        Auditoria.registrar(
            modulo="admin", entidade="usuario", registro_id=usuario.pk,
            acao=Auditoria.Acao.LOGIN, descricao=str(usuario),
        )
    return Response(EuSerializer(usuario).data)


@api_view(["GET"])
@permission_classes([AllowAny])
def csrf(request):
    """Entrega o cookie CSRF para o front-end e a configuração pública de login."""
    return Response(
        {
            "csrfToken": get_token(request),
            "googleClientId": settings.GOOGLE_CLIENT_ID,
            "loginDesenvolvimento": settings.DEBUG and settings.LOGIN_DESENVOLVIMENTO,
            "sankhyaAtivo": settings.SANKHYA_ATIVO,
            "ambienteTeste": settings.AMBIENTE_TESTE,
        }
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def login_google(request):
    credential = request.data.get("credential", "")
    try:
        ident = google.validar_credencial(credential)
    except google.LoginGoogleInvalido as e:
        return _negar(request, "", str(e))

    usuario = Usuario.objects.filter(email__iexact=ident.email).first()
    if usuario is None:
        return _negar(
            request, ident.email,
            "Seu acesso ainda não foi cadastrado. Peça ao coordenador para liberar o seu e-mail.",
        )
    if not usuario.is_active:
        return _negar(request, ident.email, "Seu acesso está desativado. Fale com o coordenador.")
    if usuario.google_sub and usuario.google_sub != ident.sub:
        return _negar(request, ident.email, "Conta Google não corresponde ao usuário cadastrado.")

    mudou = False
    if not usuario.google_sub:
        usuario.google_sub, mudou = ident.sub, True
    if not usuario.first_name and ident.nome:
        usuario.first_name, usuario.last_name, mudou = ident.nome, ident.sobrenome, True
    if ident.foto and usuario.foto_url != ident.foto:
        usuario.foto_url, mudou = ident.foto, True
    if mudou:
        with contexto.usar(contexto.Contexto(usuario_id=usuario.pk, ip=_ip(request))):
            usuario.save()
    return _entrar(request, usuario)


@api_view(["POST"])
@permission_classes([AllowAny])
def login_desenvolvimento(request):
    """Login só por e-mail, SOMENTE em desenvolvimento local (DEBUG e
    LOGIN_DESENVOLVIMENTO ligados). Em produção esta rota responde 404."""
    if not (settings.DEBUG and settings.LOGIN_DESENVOLVIMENTO):
        return Response(status=status.HTTP_404_NOT_FOUND)
    email = (request.data.get("email") or "").strip().lower()
    usuario = Usuario.objects.filter(email__iexact=email, is_active=True).first()
    if usuario is None:
        return _negar(request, email, "Usuário não encontrado ou inativo.")
    return _entrar(request, usuario)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def sair(request):
    logout(request)
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def eu(request):
    return Response(EuSerializer(request.user).data)


class UsuarioViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
    mixins.UpdateModelMixin, viewsets.GenericViewSet,
):
    """Gestão de usuários pelo coordenador. Não há exclusão: desative o acesso."""

    queryset = Usuario.objects.select_related("perfil").all()
    serializer_class = UsuarioSerializer
    permission_classes = [PermissaoPorAcao]
    permissoes_por_acao = {
        "list": "admin.ver",
        "retrieve": "admin.ver",
        "create": "admin.editar",
        "update": "admin.editar",
        "partial_update": "admin.editar",
    }

    def get_queryset(self):
        qs = super().get_queryset()
        busca = self.request.query_params.get("busca")
        if busca:
            from django.db.models import Q

            qs = qs.filter(
                Q(email__icontains=busca) | Q(first_name__icontains=busca) | Q(last_name__icontains=busca)
            )
        return qs

    def perform_update(self, serializer):
        if serializer.instance == self.request.user and serializer.validated_data.get("is_active") is False:
            from rest_framework.exceptions import ValidationError

            raise ValidationError({"is_active": "Você não pode desativar o seu próprio acesso."})
        serializer.save()


class PerfilViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
    mixins.UpdateModelMixin, viewsets.GenericViewSet,
):
    queryset = Perfil.objects.all()
    serializer_class = PerfilSerializer
    permission_classes = [PermissaoPorAcao]
    permissoes_por_acao = {
        "list": "admin.ver",
        "retrieve": "admin.ver",
        "create": "admin.configurar",
        "update": "admin.configurar",
        "partial_update": "admin.configurar",
    }


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def catalogo_permissoes(request):
    from . import permissoes

    return Response({"modulos": permissoes.MODULOS, "acoes": permissoes.ACOES})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def opcoes(request):
    """Listas curtas para filtros e formulários: pessoas ativas que compram ou
    coordenam, e obras ativas."""
    from cadastros.models import ProjetoObra

    pessoas = Usuario.objects.filter(is_active=True, perfil__codigo__in=["comprador", "coordenador"]) \
        .order_by("first_name", "email")
    return Response({
        "pessoas": [{"id": u.pk, "nome": str(u), "perfil": u.perfil.codigo} for u in pessoas.select_related("perfil")],
        "obras": [{"id": str(p.pk), "nome": str(p)} for p in ProjetoObra.objects.filter(ativo=True)],
    })
