"""Configuração. Todo segredo vem do ambiente; em produção a ausência de um deles impede a subida."""
import os
import sys
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def env(nome, padrao=""):
    return os.environ.get(nome, padrao).strip()


def env_bool(nome, padrao=False):
    valor = env(nome)
    return padrao if not valor else valor.lower() in ("1", "true", "sim")


TESTANDO = "test" in sys.argv
DEBUG = env_bool("DEBUG")
DESENVOLVIMENTO = DEBUG or TESTANDO


def segredo(nome, padrao_dev):
    valor = env(nome)
    if valor:
        return valor
    if DESENVOLVIMENTO:
        return padrao_dev
    raise ImproperlyConfigured(f"Defina {nome} no ambiente (veja .env.example).")


SECRET_KEY = segredo("SECRET_KEY", "somente-desenvolvimento-nao-usar-em-producao-0123456789abcdef")
# Uma ou mais chaves Fernet separadas por vírgula: a primeira cifra, as demais só decifram (rotação).
CHAVES_CIFRA = segredo("CHAVES_CIFRA", "ZGVzZW52b2x2aW1lbnRvLW5hby11c2FyLWVtLXByb2Q=").split(",")
# Chave do encadeamento da trilha de auditoria e do selo dos documentos. Guarde fora do banco.
CHAVE_AUDITORIA = segredo("CHAVE_AUDITORIA", "auditoria-somente-desenvolvimento")

ALLOWED_HOSTS = [h for h in env("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h]
URL_PUBLICA = env("URL_PUBLICA", "http://localhost:8000").rstrip("/")
CSRF_TRUSTED_ORIGINS = [URL_PUBLICA]

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "lgpd",
]
# O django.contrib.admin fica de fora de propósito: ele permitiria alterar dados sem passar pelas travas.

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "lgpd.middleware.SegurancaMiddleware",
    "lgpd.middleware.SegundoFatorMiddleware",
]

ROOT_URLCONF = "plataforma.urls"
WSGI_APPLICATION = "plataforma.wsgi.application"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "lgpd.contexto.institucional",
            ]
        },
    }
]

if env("DB_HOST"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "HOST": env("DB_HOST"),
            "PORT": env("DB_PORT", "5432"),
            "NAME": env("DB_NAME", "lgpd"),
            "USER": env("DB_USER", "lgpd"),
            "PASSWORD": segredo("DB_PASSWORD", ""),
        }
    }
elif DESENVOLVIMENTO:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "dev.sqlite3"}}
else:
    raise ImproperlyConfigured("Em produção use PostgreSQL: defina DB_HOST.")

# Cache no banco: os limites de tentativa valem para todos os processos do servidor.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "cache_limites"}}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "lgpd.Usuario"
AUTHENTICATION_BACKENDS = ["django.contrib.auth.backends.ModelBackend"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LOGIN_URL = "entrar"
LOGIN_REDIRECT_URL = "painel"
LOGIN_LOCAL = env_bool("LOGIN_LOCAL", DESENVOLVIMENTO)

LANGUAGE_CODE = "pt-br"
TIME_ZONE = env("TIME_ZONE", "America/Sao_Paulo")
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# --- Transporte, sessão e cookies ---
SESSION_COOKIE_AGE = 30 * 60
SESSION_SAVE_EVERY_REQUEST = True
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_HTTPONLY = True
# "Lax" é necessário para o retorno do login do SUAP trazer a sessão.
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = "Strict"
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
PDF_EXTERNO_MAX = 10 * 1024 * 1024
if not DESENVOLVIMENTO:
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("HSTS_SUBDOMINIOS")
# Só ligue quando houver um proxy reverso que sobrescreva os cabeçalhos X-Forwarded-*.
PROXY_CONFIAVEL = env_bool("PROXY_CONFIAVEL")
if PROXY_CONFIAVEL:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# --- E-mail: as mensagens só avisam que houve andamento, nunca levam dado pessoal ---
EMAIL_BACKEND = (
    "django.core.mail.backends.smtp.EmailBackend" if env("EMAIL_HOST") else "django.core.mail.backends.console.EmailBackend"
)
EMAIL_HOST = env("EMAIL_HOST")
EMAIL_PORT = int(env("EMAIL_PORT", "587"))
EMAIL_HOST_USER = env("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = env("EMAIL_REMETENTE", "nao-responda@localhost")

# --- Instituição (aparece no portal e nos documentos) ---
INSTITUICAO = {
    "nome": env("INSTITUICAO_NOME", "Instituição (configure INSTITUICAO_NOME)"),
    "sigla": env("INSTITUICAO_SIGLA", "INST"),
    "cidade": env("INSTITUICAO_CIDADE", "Cidade/UF"),
    "encarregado": env("ENCARREGADO_NOME", "Encarregado (configure ENCARREGADO_NOME)"),
    "encarregado_email": env("ENCARREGADO_EMAIL", "encarregado@localhost"),
    "ato_encarregado": env("ENCARREGADO_ATO"),
    "desfecho": env("FRASE_DESFECHO", "Permanecemos à disposição para os esclarecimentos que se fizerem necessários."),
}

# --- Prazos, em dias corridos salvo indicação (fundamento em lgpd/prazos.py) ---
FERIADOS = [d for d in env("FERIADOS").split(",") if d]  # AAAA-MM-DD, separados por vírgula
# 0 = eliminação desligada. Fixe conforme a tabela de temporalidade da instituição.
RETENCAO_SOLICITACAO_ANOS = int(env("RETENCAO_SOLICITACAO_ANOS", "0"))

# --- SUAP (OAuth2). Vazio = botão "Entrar com o SUAP" desligado ---
SUAP = {
    "url": env("SUAP_URL").rstrip("/"),
    "client_id": env("SUAP_CLIENT_ID"),
    "client_secret": env("SUAP_CLIENT_SECRET"),
    "escopo": env("SUAP_ESCOPO", "identificacao email"),
    # O caminho varia conforme a versão do SUAP; confira em <SUAP_URL>/api/docs/.
    "caminho_usuario": env("SUAP_CAMINHO_USUARIO", "/api/rh/eu/"),
    "pkce": env_bool("SUAP_PKCE"),
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO" if not TESTANDO else "ERROR"},
}
