"""API REST v1 para o SUAP e demais sistemas. Autenticação por token com permissões e validade."""
import hashlib
import json
from functools import wraps

from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from .acesso import excedeu
from .forms import SolicitacaoForm
from .models import Operacao, Solicitacao, TokenAPI, Unidade
from .servicos import registrar_solicitacao
from . import auditoria


def erro(status, mensagem, **extra):
    return JsonResponse({"erro": mensagem, **extra}, status=status)


def rota(metodo, escopo):
    def deco(view):
        @csrf_exempt  # não há cookie: a credencial vai no cabeçalho
        @wraps(view)
        def interna(request, *a, **k):
            if request.method != metodo:
                return erro(405, "Método não permitido.")
            if excedeu("api", request.ip, 120, 60):
                return erro(429, "Muitas requisições. Aguarde um minuto.")
            tipo, _, valor = request.headers.get("Authorization", "").partition(" ")
            token = TokenAPI.objects.filter(resumo=hashlib.sha256(valor.encode()).hexdigest()).first() if tipo == "Bearer" else None
            if not token or not token.ativo or token.expira_em < timezone.localdate():
                return erro(401, "Token ausente, inválido ou vencido.")
            if escopo not in token.escopos:
                auditoria.registrar("api.negada", request=request, ator=f"api:{token.nome}", objeto=request.path)
                return erro(403, f"O token não tem a permissão {escopo}.")
            TokenAPI.objects.filter(pk=token.pk).update(ultimo_uso=timezone.now())
            request.token = token
            return view(request, *a, **k)

        return interna

    return deco


@rota("GET", "inventario:ler")
def inventario(request):
    itens = []
    for o in Operacao.objects.prefetch_related("versoes"):
        if v := o.ultima_versao:
            itens.append({"codigo": str(o.codigo), "versao": v.numero, "homologada_em": v.homologada_em.isoformat(), **v.retrato})
    auditoria.registrar("api.inventario", request=request, ator=f"api:{request.token.nome}", detalhe=f"itens={len(itens)}")
    return JsonResponse({"operacoes": itens})


@rota("POST", "solicitacoes:criar")
def solicitacoes(request):
    try:
        corpo = json.loads(request.body)
        if not isinstance(corpo, dict):
            raise ValueError
    except ValueError:
        return erro(400, "Envie um objeto JSON.")
    corpo["por_representante"] = bool(corpo.get("representante"))
    corpo.setdefault("formato", "ELETRONICO")
    for campo in ("atividade", "onde_achar"):
        if isinstance(corpo.get(campo), str):
            corpo[f"{campo}_1"] = corpo[campo]
    if sigla := corpo.get("campus"):
        corpo["campus"] = Unidade.objects.filter(sigla=str(sigla), campus=True).values_list("pk", flat=True).first() or -1
    form = SolicitacaoForm(corpo)
    if not form.is_valid():
        return erro(422, "Dados inválidos.", campos=form.errors)
    # A origem autentica o sistema, não a pessoa: a identidade continua a ser conferida pelo encarregado.
    s, codigo = registrar_solicitacao(form, request=request, origem=f"API: {request.token.nome}"[:60], ator=f"api:{request.token.nome}")
    return JsonResponse({"protocolo": s.protocolo, "codigo_acesso": codigo, "prazo": s.prazo.isoformat()}, status=201)


@rota("GET", "solicitacoes:ler")
def solicitacao(request, protocolo):
    s = Solicitacao.objects.filter(protocolo=protocolo).first()
    if not s:
        return erro(404, "Protocolo não encontrado.")
    auditoria.registrar("api.consulta", request=request, ator=f"api:{request.token.nome}", objeto=f"solicitação {s.protocolo}")
    return JsonResponse({
        "protocolo": s.protocolo, "direito": s.direito, "situacao": s.status, "resultado": s.resultado or None,
        "registrada_em": s.criada_em.isoformat(), "prazo": s.prazo.isoformat(), "prorrogada": s.prorrogada,
    })
