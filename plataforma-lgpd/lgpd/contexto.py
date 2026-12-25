from django.conf import settings


def institucional(request):
    return {
        "inst": settings.INSTITUICAO,
        "suap_ativo": bool(settings.SUAP["url"] and settings.SUAP["client_id"]),
        "login_local": settings.LOGIN_LOCAL,
    }
