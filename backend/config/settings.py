"""Configurações do Sistema de Gestão de Compras e Suprimentos.

Todas as configurações sensíveis vêm de variáveis de ambiente (arquivo .env em
desenvolvimento, Secret Manager em produção). Veja .env.example na raiz.
"""

from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    CORS_ALLOWED_ORIGINS=(list, ["http://localhost:5173"]),
    CSRF_TRUSTED_ORIGINS=(list, ["http://localhost:5173"]),
    GOOGLE_ALLOWED_DOMAINS=(list, []),
    SANKHYA_ENV=(str, "sandbox"),
)
environ.Env.read_env(BASE_DIR.parent / ".env")

SECRET_KEY = env("DJANGO_SECRET_KEY", default="dev-inseguro-troque-em-producao")
DEBUG = env("DEBUG")
# Base de TESTES: instância separada (banco próprio) para dados fictícios. Mostra a faixa "TESTE"
# nas telas e é a única onde os dados de exemplo podem ser carregados.
AMBIENTE_TESTE = env.bool("AMBIENTE_TESTE", default=False)
ALLOWED_HOSTS = env("ALLOWED_HOSTS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "corsheaders",
    "core",
    "contas",
    "sankhya",
    "cadastros",
    "pedidos",
    "acompanhamento",
    "tarefas",
    "fornecedores",
    "requisicoes",
    "contratos",
    "indicadores",
    "relatorios",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "core.middleware.RequestContextMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": env.db(
        "DATABASE_URL", default="postgres://compras:compras@localhost:5432/compras"
    )
}

AUTH_USER_MODEL = "contas.Usuario"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
]

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_ROOT = BASE_DIR / "media"

# Front-end compilado (npm run build). Na imagem de produção ele fica em
# backend/frontend_dist e é servido pela própria API (WhiteNoise), na mesma origem.
FRONTEND_DIST = Path(env("FRONTEND_DIST", default=str(BASE_DIR / "frontend_dist")))
WHITENOISE_ROOT = FRONTEND_DIST if FRONTEND_DIST.exists() else None
WHITENOISE_INDEX_FILE = True

# Arquivos enviados (documentos de fornecedores): disco local em desenvolvimento;
# em produção, um bucket do Google Cloud Storage privado (GS_BUCKET_NAME).
GS_BUCKET_NAME = env("GS_BUCKET_NAME", default="")
STORAGES = {
    "default": (
        {"BACKEND": "storages.backends.gcloud.GoogleCloudStorage",
         "OPTIONS": {"bucket_name": GS_BUCKET_NAME, "default_acl": None, "querystring_auth": True,
                     "file_overwrite": False}}
        if GS_BUCKET_NAME else {"BACKEND": "django.core.files.storage.FileSystemStorage"}
    ),
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
        if not DEBUG else "django.contrib.staticfiles.storage.StaticFilesStorage"
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- API ---
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
    "EXCEPTION_HANDLER": "core.excecoes.tratar",
}

CORS_ALLOWED_ORIGINS = env("CORS_ALLOWED_ORIGINS")
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = env("CSRF_TRUSTED_ORIGINS")

SESSION_COOKIE_AGE = 60 * 60 * 10  # 10 horas (um dia de trabalho)
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = not DEBUG
# Sessão própria na base de testes (no mesmo computador as duas telas não se confundem).
SESSION_COOKIE_NAME = "sessionid_teste" if AMBIENTE_TESTE else "sessionid"
CSRF_COOKIE_SECURE = not DEBUG

if not DEBUG:
    # Atrás do balanceador do Cloud Run o HTTPS termina no proxy.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)
    SECURE_REDIRECT_EXEMPT = [r"^api/saude/$"]
    SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=60 * 60 * 24 * 30)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = False
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"
    # HSTS só para o domínio do sistema: outros subdomínios da empresa podem não ter HTTPS.
    SILENCED_SYSTEM_CHECKS = ["security.W005", "security.W021"]

# --- Login com Google ---
GOOGLE_CLIENT_ID = env("GOOGLE_CLIENT_ID", default="")
# Somente e-mails destes domínios do Google Workspace podem entrar.
GOOGLE_ALLOWED_DOMAINS = env("GOOGLE_ALLOWED_DOMAINS")
# Login só por e-mail para testes locais. Nunca vale em produção (exige DEBUG).
LOGIN_DESENVOLVIMENTO = env.bool("LOGIN_DESENVOLVIMENTO", default=False)

# --- Celery (filas e rotinas) ---
CELERY_BROKER_URL = env("REDIS_URL", default="redis://localhost:6379/0")
CELERY_RESULT_BACKEND = CELERY_BROKER_URL
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_ALWAYS_EAGER = env.bool("CELERY_TASK_ALWAYS_EAGER", default=False)

# --- Integração Sankhya (somente leitura) ---
# Desligada por padrão: o sistema funciona só com cadastro manual. Com SANKHYA_ATIVO=true as
# importações agendadas voltam a rodar e a tela "Integração Sankhya" aparece no menu.
SANKHYA_ATIVO = env.bool("SANKHYA_ATIVO", default=False)
SANKHYA_ENV = env("SANKHYA_ENV")  # "sandbox" ou "producao"
SANKHYA_CLIENT_ID = env("SANKHYA_CLIENT_ID", default="")
SANKHYA_CLIENT_SECRET = env("SANKHYA_CLIENT_SECRET", default="")
SANKHYA_X_TOKEN = env("SANKHYA_X_TOKEN", default="")
# Leitura do financeiro (TGFFIN) só quando o usuário de integração tiver acesso liberado.
SANKHYA_LER_FINANCEIRO = env.bool("SANKHYA_LER_FINANCEIRO", default=False)
# Quantos dias para trás a conciliação noturna compara (pela data de negociação).
SANKHYA_CONCILIACAO_DIAS = env.int("SANKHYA_CONCILIACAO_DIAS", default=90)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    # WeasyPrint e fontTools detalham demais ao gerar PDF: só avisos e erros.
    "loggers": {"fontTools": {"level": "WARNING"}, "weasyprint": {"level": "WARNING"}},
}

# --- E-mail dos avisos (imediato para críticos, resumo diário às 8h) ---
# Sem EMAIL_HOST configurado, os e-mails só aparecem no console (desenvolvimento).
EMAIL_HOST = env("EMAIL_HOST", default="")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)
EMAIL_BACKEND = (
    "django.core.mail.backends.smtp.EmailBackend" if EMAIL_HOST else "django.core.mail.backends.console.EmailBackend"
)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="Compras <nao-responda@localhost>")
FRONTEND_URL = env("FRONTEND_URL", default="http://localhost:5173")
