import hashlib
import secrets
import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone

from . import listas
from .cifra import BinarioCifrado, JSONCifrado, TextoCifrado


class Unidade(models.Model):
    sigla = models.CharField(max_length=30, unique=True)
    nome = models.CharField(max_length=200)
    campus = models.BooleanField("Aparece para o titular como campus", default=False)

    class Meta:
        ordering = ["sigla"]

    def __str__(self):
        return f"{self.sigla} - {self.nome}"


class Sistema(models.Model):
    """Sistema ou arquivo físico onde a instituição guarda dados pessoais. Alimenta as listas de escolha."""

    class Tipo(models.TextChoices):
        SISTEMA = "SISTEMA", "Sistema informatizado"
        FISICO = "FISICO", "Arquivo físico"

    nome = models.CharField("Nome", max_length=120, unique=True)
    descricao = models.CharField("Para que serve", max_length=300, blank=True)
    tipo = models.CharField("Tipo", max_length=10, choices=Tipo.choices, default=Tipo.SISTEMA)
    unidades = models.ManyToManyField(Unidade, verbose_name="Unidades que o usam", blank=True, help_text="Deixe em branco se todas usam.")
    ativo = models.BooleanField("Em uso", default=True)

    class Meta:
        ordering = ["-tipo", "nome"]

    def __str__(self):
        return self.nome

    @classmethod
    def nomes(cls):
        return list(cls.objects.filter(ativo=True).values_list("nome", flat=True))

    @classmethod
    def da_unidade(cls, unidade):
        return cls.objects.filter(ativo=True).filter(models.Q(unidades=None) | models.Q(unidades=unidade)).distinct()


class Usuario(AbstractUser):
    class Papel(models.TextChoices):
        PONTO_FOCAL = "PONTO_FOCAL", "Ponto focal (recebe e responde as demandas da sua unidade)"
        SERVIDOR = "SERVIDOR", "Servidor (preenche o inventário da sua unidade)"
        ENCARREGADO = "ENCARREGADO", "Encarregado geral"
        AUDITOR = "AUDITOR", "Auditor (somente leitura da trilha e do inventário)"
        ADMIN = "ADMIN", "Administrador (contas, senhas, unidades e sistemas)"

    papel = models.CharField(max_length=20, choices=Papel.choices, default=Papel.SERVIDOR)
    unidade = models.ForeignKey(Unidade, null=True, blank=True, on_delete=models.PROTECT)
    nome = models.CharField(max_length=200, blank=True)
    cargo = models.CharField(max_length=200, blank=True)
    trocar_senha = models.BooleanField(default=False)  # senha provisória: só vale para criar a definitiva
    totp_segredo = TextoCifrado(blank=True)
    totp_confirmado = models.BooleanField(default=False)
    totp_ultimo = models.BigIntegerField(default=0)
    falhas = models.PositiveSmallIntegerField(default=0)
    bloqueado_ate = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.nome or self.username

    @property
    def ponto_focal(self):
        return self.papel == self.Papel.PONTO_FOCAL

    @property
    def encarregado(self):
        return self.papel == self.Papel.ENCARREGADO

    @property
    def auditor(self):
        return self.papel == self.Papel.AUDITOR

    @property
    def admin_tecnico(self):
        return self.papel == self.Papel.ADMIN


class Operacao(models.Model):
    """Operação de tratamento: a unidade do inventário (LGPD, art. 37)."""

    class Status(models.TextChoices):
        RASCUNHO = "RASCUNHO", "Rascunho"
        EM_ANALISE = "EM_ANALISE", "Em análise do encarregado"
        HOMOLOGADA = "HOMOLOGADA", "Validada e publicada"

    codigo = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.RASCUNHO)
    nome = models.CharField("Nome da operação", max_length=200)
    unidade = models.ForeignKey(Unidade, verbose_name="Unidade responsável", on_delete=models.PROTECT)
    gestor_responsavel = models.CharField(
        "Autoridade que decide sobre este tratamento (cargo)", max_length=200, blank=True,
        help_text="O encarregado orienta e confere; a decisão e a responsabilidade são do controlador.",
    )
    finalidade = models.TextField("Finalidade específica", blank=True)
    previsao_legal = models.TextField("Previsão legal ou normativa da atividade", blank=True)
    procedimentos = models.TextField("Procedimentos e práticas utilizados", blank=True)
    sistema = models.TextField("Sistemas e arquivos usados", blank=True)
    categorias_titulares = models.JSONField("Categorias de titulares", default=list, blank=True)
    dados_comuns = models.TextField("Dados pessoais tratados", blank=True)
    justificativa_necessidade = models.TextField("Por que cada dado é necessário à finalidade", blank=True)
    dados_sensiveis = models.JSONField("Dados sensíveis", default=list, blank=True)
    base_art7 = models.CharField("Hipótese legal (LGPD, art. 7º)", max_length=10, blank=True)
    base_art11 = models.CharField("Hipótese legal para dados sensíveis (LGPD, art. 11)", max_length=10, blank=True)
    teste_legitimo_interesse = models.TextField("Avaliação do legítimo interesse", blank=True)
    trata_criancas = models.BooleanField("Trata dados de crianças (até 12 anos incompletos)", default=False)
    trata_adolescentes = models.BooleanField("Trata dados de adolescentes", default=False)
    melhor_interesse = models.TextField("Demonstração do melhor interesse", blank=True)
    consentimento_responsavel = models.TextField(
        "Como se obtém o consentimento de um dos pais ou do responsável, ou por que é dispensado", blank=True
    )
    compartilha = models.BooleanField("Há uso compartilhado de dados", default=False)
    compartilhado_com = models.TextField("Com quem e para qual finalidade", blank=True)
    destinatario_privado = models.BooleanField("Algum destinatário é entidade privada", default=False)
    hipotese_art26 = models.CharField("Hipótese de transferência a ente privado (LGPD, art. 26, § 1º)", max_length=10, blank=True)
    operador = models.TextField("Operador contratado e instrumento", blank=True)
    transferencia_internacional = models.BooleanField("Há transferência internacional", default=False)
    pais_destino = models.CharField("País ou organismo de destino", max_length=200, blank=True)
    hipotese_art33 = models.CharField("Hipótese de transferência internacional (LGPD, art. 33)", max_length=10, blank=True)
    decisao_automatizada = models.BooleanField("Há decisão tomada só por tratamento automatizado", default=False)
    larga_escala = models.BooleanField("Tratamento em larga escala", default=False)
    monitoramento = models.BooleanField("Monitoramento sistemático de pessoas (câmeras, acessos, localização)", default=False)
    prazo_retencao = models.TextField("Prazo de guarda e seu fundamento", blank=True)
    destinacao = models.CharField("Destinação ao fim do tratamento", max_length=20, blank=True)
    medidas_seguranca = models.JSONField("Medidas de segurança", default=list, blank=True)
    criado_por = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name="+")
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    devolucao = models.TextField(blank=True)

    class Meta:
        ordering = ["nome"]

    def __str__(self):
        return self.nome

    @property
    def exige_ripd(self):
        """Critério interno e preventivo da plataforma, não uma obrigação automática da lei."""
        return bool(
            (self.dados_sensiveis and self.larga_escala)
            or self.trata_criancas
            or self.monitoramento
            or self.decisao_automatizada
            or self.base_art7 == "IX"
        )

    @property
    def ultima_versao(self):
        return self.versoes.first()


class VersaoOperacao(models.Model):
    """Retrato da operação no momento da homologação. É o que o portal publica."""

    operacao = models.ForeignKey(Operacao, on_delete=models.PROTECT, related_name="versoes")
    numero = models.PositiveIntegerField()
    retrato = models.JSONField()
    homologada_por = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name="+")
    homologada_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-numero"]
        constraints = [models.UniqueConstraint(fields=["operacao", "numero"], name="versao_unica")]


def novo_protocolo():
    alfabeto = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return f"{timezone.localdate():%Y%m%d}-" + "".join(secrets.choice(alfabeto) for _ in range(6))


def resumo_codigo(codigo):
    # O código tem 128 bits aleatórios, então um resumo simples já não é reversível por tentativa.
    return hashlib.sha256(codigo.strip().encode()).hexdigest()


class Solicitacao(models.Model):
    class Direito(models.TextChoices):
        CONFIRMACAO = "CONFIRMACAO", "Confirmar se a instituição trata meus dados (art. 18, I)"
        ACESSO = "ACESSO", "Acessar meus dados (art. 18, II)"
        CORRECAO = "CORRECAO", "Corrigir dados incompletos, inexatos ou desatualizados (art. 18, III)"
        ANONIMIZACAO = "ANONIMIZACAO", "Anonimizar, bloquear ou eliminar dados desnecessários ou irregulares (art. 18, IV)"
        PORTABILIDADE = "PORTABILIDADE", "Levar meus dados a outro fornecedor (art. 18, V)"
        ELIMINACAO = "ELIMINACAO", "Eliminar dados tratados com meu consentimento (art. 18, VI)"
        COMPARTILHAMENTO = "COMPARTILHAMENTO", "Saber com quem meus dados foram compartilhados (art. 18, VII)"
        INFO_CONSENTIMENTO = "INFO_CONSENTIMENTO", "Saber se posso negar o consentimento e as consequências (art. 18, VIII)"
        REVOGACAO = "REVOGACAO", "Revogar meu consentimento (art. 18, IX)"
        OPOSICAO = "OPOSICAO", "Opor-me a um tratamento (art. 18, § 2º)"
        REVISAO = "REVISAO", "Rever decisão automatizada (art. 20)"
        RECLAMACAO = "RECLAMACAO", "Reclamação ou dúvida ao encarregado (art. 41, § 2º, I)"

    class Status(models.TextChoices):
        RECEBIDA = "RECEBIDA", "Recebida, aguardando conferência de identidade"
        EM_ANALISE = "EM_ANALISE", "Em análise"
        CONCLUIDA = "CONCLUIDA", "Concluída"

    class Metodo(models.TextChoices):
        SUAP = "SUAP", "Conferência do cadastro no SUAP e retorno pelo contato já cadastrado"
        GOVBR = "GOVBR", "Documento assinado pelo gov.br e validado"
        PRESENCIAL = "PRESENCIAL", "Presencial, com documento oficial exibido"
        ICP = "ICP", "Documento assinado com certificado ICP-Brasil e validado"

    class Resultado(models.TextChoices):
        ATENDIDA = "ATENDIDA", "Atendida"
        PARCIAL = "PARCIAL", "Atendida em parte"
        NEGADA = "NEGADA", "Não atendida, com razões informadas"
        ENCAMINHADA = "ENCAMINHADA", "A instituição não é agente de tratamento"
        SEM_IDENTIDADE = "SEM_IDENTIDADE", "Encerrada por falta de comprovação de identidade"

    protocolo = models.CharField(max_length=20, unique=True, default=novo_protocolo)
    codigo_hash = models.CharField(max_length=64)
    origem = models.CharField(max_length=60, default="Portal")
    direito = models.CharField("O que você quer pedir", max_length=20, choices=Direito.choices)
    nome = TextoCifrado("Nome completo")
    cpf = TextoCifrado("CPF")
    email = TextoCifrado("E-mail para contato")
    vinculo = models.CharField("Seu vínculo com a instituição", max_length=60, blank=True)
    representante = TextoCifrado("Representante legal e instrumento de representação", blank=True)
    descricao = TextoCifrado("Descreva o pedido")
    # Pistas opcionais. O pedido vale sem elas: a busca é dever da instituição.
    campus = models.ForeignKey(Unidade, verbose_name="Campus ou unidade", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    atividade = TextoCifrado("O que você fez na instituição", blank=True)
    curso_setor = TextoCifrado("Curso, evento ou setor", blank=True)
    periodo = TextoCifrado("Período aproximado", blank=True)
    matricula = TextoCifrado("Matrícula", blank=True)
    onde_achar = TextoCifrado("Onde acredita que os dados estão", blank=True)
    outros_nomes = TextoCifrado("Outros nomes que já usou", blank=True)
    nome_mae = TextoCifrado("Nome da mãe", blank=True)
    telefone = TextoCifrado("Telefone da época", blank=True)
    formato = models.CharField("Como prefere receber", max_length=20, default="ELETRONICO")
    criada_em = models.DateTimeField(default=timezone.now)
    prazo = models.DateField()
    prorrogada = models.BooleanField(default=False)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.RECEBIDA)
    identidade_metodo = models.CharField(max_length=20, choices=Metodo.choices, blank=True)
    identidade_em = models.DateTimeField(null=True, blank=True)
    identidade_por = models.ForeignKey(Usuario, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    resultado = models.CharField(max_length=20, choices=Resultado.choices, blank=True)
    concluida_em = models.DateTimeField(null=True, blank=True)
    expurgada_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["prazo", "criada_em"]

    def __str__(self):
        return self.protocolo

    @property
    def aberta(self):
        return self.status != self.Status.CONCLUIDA

    @property
    def dias_restantes(self):
        return (self.prazo - timezone.localdate()).days

    @property
    def cpf_mascarado(self):
        return f"***.{self.cpf[3:6]}.{self.cpf[6:9]}-**" if len(self.cpf) == 11 else "não informado"


class Andamento(models.Model):
    solicitacao = models.ForeignKey(Solicitacao, on_delete=models.PROTECT, related_name="andamentos")
    quando = models.DateTimeField(auto_now_add=True)
    autor = models.ForeignKey(Usuario, null=True, on_delete=models.PROTECT, related_name="+")
    texto = TextoCifrado()
    publico = models.BooleanField(default=False)

    class Meta:
        ordering = ["-quando", "-id"]


class Diligencia(models.Model):
    class Localizou(models.TextChoices):
        SIM = "SIM", "Sim, a unidade trata dados do titular"
        NAO = "NAO", "Não há registro do titular na unidade"

    solicitacao = models.ForeignKey(Solicitacao, on_delete=models.PROTECT, related_name="diligencias")
    unidade = models.ForeignKey(Unidade, on_delete=models.PROTECT)
    providencia = models.CharField("O que a unidade deve fazer", max_length=20, choices=listas.PROVIDENCIAS.items(), default="LOCALIZAR")
    pergunta = TextoCifrado("Detalhes para a unidade", blank=True)
    dados_busca = models.JSONField(default=list, blank=True)  # pistas liberadas a esta unidade
    prazo = models.DateField("Prazo para resposta")
    criada_em = models.DateTimeField(auto_now_add=True)
    localizou = models.CharField("A unidade trata dados deste titular?", max_length=3, choices=Localizou.choices, blank=True)
    medida = models.CharField("Medida adotada", max_length=20, choices=listas.MEDIDAS_TOMADAS.items(), blank=True)
    resposta = TextoCifrado("Observações", blank=True)
    devolucao = TextoCifrado(blank=True)  # o que o encarregado pediu para completar
    respondida_por = models.ForeignKey(Usuario, null=True, on_delete=models.PROTECT, related_name="+")
    respondida_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["criada_em"]


class Consulta(models.Model):
    """Resultado da busca em um sistema ou arquivo."""

    diligencia = models.ForeignKey(Diligencia, on_delete=models.CASCADE, related_name="consultas")
    local = models.CharField(max_length=120)
    localizou = models.BooleanField()
    dados = models.TextField(blank=True)

    class Meta:
        ordering = ["id"]


class ConferenciaNorma(models.Model):
    """Registro de que alguém releu a norma na fonte oficial."""

    norma = models.CharField(max_length=20)
    quando = models.DateField(default=timezone.localdate)
    resultado = models.TextField()
    por = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["-quando", "-id"]


class Incidente(models.Model):
    class Tipo(models.TextChoices):
        CONFIDENCIALIDADE = "CONFIDENCIALIDADE", "Acesso ou divulgação indevida"
        INTEGRIDADE = "INTEGRIDADE", "Alteração indevida"
        DISPONIBILIDADE = "DISPONIBILIDADE", "Perda, destruição ou indisponibilidade"

    titulo = models.CharField("Título", max_length=200)
    tipo = models.CharField("Tipo", max_length=20, choices=Tipo.choices)
    ocorrido_em = models.DateTimeField("Quando ocorreu (se conhecido)", null=True, blank=True)
    ciencia_em = models.DateTimeField("Quando se soube que o incidente afetou dados pessoais")
    descricao = TextoCifrado("O que aconteceu, com a causa principal, se conhecida")
    natureza_dados = models.TextField("Natureza e categoria dos dados pessoais afetados", blank=True)
    titulares = models.TextField(
        "Número de titulares afetados, com a parcela de crianças, adolescentes e idosos", blank=True)
    total_titulares = models.CharField("Total de titulares nas atividades afetadas", max_length=100, blank=True)
    operador = models.CharField("Operador envolvido, se houver", max_length=200, blank=True)
    afeta_direitos = models.BooleanField(
        "Pode afetar significativamente interesses e direitos fundamentais dos titulares", default=False)
    criterios = models.JSONField("Critérios de risco presentes", default=list, blank=True)
    medidas_previas = models.TextField("Medidas técnicas e de segurança que já protegiam os dados", blank=True)
    medidas_adotadas = models.TextField("Medidas adotadas ou previstas para reverter ou mitigar os efeitos", blank=True)
    riscos = models.TextField("Riscos relacionados ao incidente", blank=True)
    risco_relevante = models.BooleanField(
        "Conclusão: pode acarretar risco ou dano relevante aos titulares?",
        null=True, blank=True, choices=[(None, "Ainda em avaliação"), (True, "Sim"), (False, "Não")],
    )
    justificativa_risco = models.TextField("Fundamentação da conclusão sobre o risco", blank=True)
    motivo_demora = models.TextField("Motivos da demora, se a comunicação passou do prazo", blank=True)
    comunicado_anpd_em = models.DateTimeField("Comunicado à ANPD em", null=True, blank=True)
    protocolo_anpd = models.CharField("Protocolo na ANPD", max_length=60, blank=True)
    comunicado_titulares_em = models.DateTimeField("Comunicado aos titulares em", null=True, blank=True)
    meio_titulares = models.TextField("Meio usado para comunicar os titulares", blank=True)
    comunicacao_publica = models.BooleanField("Não foi possível avisar cada titular: a comunicação foi por divulgação pública", default=False)
    declaracao_anpd_em = models.DateTimeField("Declaração de que os titulares foram comunicados, enviada à ANPD em", null=True, blank=True)
    complemento_anpd_em = models.DateTimeField("Informações complementares enviadas à ANPD em", null=True, blank=True)
    encerrado_em = models.DateTimeField(null=True, blank=True)
    criado_por = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name="+")
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-ciencia_em"]

    def __str__(self):
        return self.titulo


def novo_codigo_documento():
    return secrets.token_hex(8).upper()


class Documento(models.Model):
    class Status(models.TextChoices):
        RASCUNHO = "RASCUNHO", "Rascunho"
        ASSINADO = "ASSINADO", "Assinado"
        SEM_EFEITO = "SEM_EFEITO", "Tornado sem efeito"

    codigo = models.CharField(max_length=16, unique=True, default=novo_codigo_documento)
    modelo = models.CharField(max_length=40)
    titulo = models.CharField(max_length=200)
    dados = JSONCifrado(default=dict)
    solicitacao = models.ForeignKey(Solicitacao, null=True, blank=True, on_delete=models.PROTECT, related_name="documentos")
    operacao = models.ForeignKey(Operacao, null=True, blank=True, on_delete=models.PROTECT, related_name="documentos")
    incidente = models.ForeignKey(Incidente, null=True, blank=True, on_delete=models.PROTECT, related_name="documentos")
    autor = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name="+")
    criado_em = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.RASCUNHO)
    conteudo = JSONCifrado(default=dict)
    hash_conteudo = models.CharField(max_length=64, blank=True)
    selo = models.CharField(max_length=64, blank=True)
    pdf = BinarioCifrado(default=b"", blank=True)
    hash_pdf = models.CharField(max_length=64, blank=True)
    assinado_por = models.ForeignKey(Usuario, null=True, on_delete=models.PROTECT, related_name="+")
    assinado_em = models.DateTimeField(null=True, blank=True)
    motivo_sem_efeito = models.TextField(blank=True)
    suap_numero = models.CharField("Número do documento no SUAP", max_length=80, blank=True)
    suap_verificador = models.CharField("Código verificador no SUAP", max_length=80, blank=True)
    pdf_externo = BinarioCifrado(default=b"", blank=True)
    hash_pdf_externo = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ["-criado_em"]

    def __str__(self):
        return f"{self.titulo} ({self.codigo})"


class RegistroAuditoria(models.Model):
    """Trilha encadeada. O banco recusa UPDATE e DELETE (gatilhos na migração 0002)."""

    quando = models.DateTimeField()
    ator = models.CharField(max_length=200)
    ip = models.CharField(max_length=45, blank=True)
    acao = models.CharField(max_length=60)
    objeto = models.CharField(max_length=120, blank=True)
    detalhe = models.TextField(blank=True)
    anterior = models.CharField(max_length=64)
    elo = models.CharField(max_length=64, unique=True)

    class Meta:
        ordering = ["-id"]


class CabecaTrilha(models.Model):
    """Linha única: guarda o último elo e serializa a gravação concorrente."""

    elo = models.CharField(max_length=64, default="0" * 64)
    total = models.BigIntegerField(default=0)


class TokenAPI(models.Model):
    ESCOPOS = [
        ("inventario:ler", "Ler o inventário homologado"),
        ("solicitacoes:criar", "Registrar solicitação de titular"),
        ("solicitacoes:ler", "Consultar situação e prazo, sem dados pessoais"),
    ]
    nome = models.CharField("Sistema integrado", max_length=60, unique=True)
    resumo = models.CharField(max_length=64, unique=True)
    escopos = models.JSONField("Permissões", default=list)
    ativo = models.BooleanField(default=True)
    expira_em = models.DateField("Válido até")
    criado_em = models.DateTimeField(auto_now_add=True)
    ultimo_uso = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["nome"]
