"""Opções de resposta. O que se repete vira escolha; o texto livre fica para o que foge à regra.

Para acrescentar uma opção, inclua a linha aqui. O ponto e vírgula separa as escolhas no texto gravado e não pode ser usado nas opções.
"""
CATEGORIAS_DADOS = [
    "Identificação civil (nome, CPF, RG, filiação, nascimento)", "Contato (endereço, telefone, e-mail)", "Vida escolar (matrícula, notas, frequência)",
    "Diplomas e certificados", "Vida funcional (cargo, lotação, jornada)", "Remuneração e dados bancários", "Assistência estudantil e situação socioeconômica",
    "Saúde (laudos, atestados, atendimentos)", "Raça, cor ou etnia", "Imagem e voz", "Biometria", "Processos administrativos e disciplinares",
    "Pesquisa e extensão", "Eventos e inscrições", "Acesso a sistemas (login, registros de uso)", "Compras, contratos e fornecedores",
]
ORIGENS = [
    "Fornecidos pela própria pessoa titular", "Fornecidos pelo responsável legal", "Processo seletivo", "Posse ou contratação",
    "Recebidos de outro órgão público", "Gerados pela instituição durante o vínculo", "Coletados automaticamente por sistema",
]
FINALIDADES = [
    "Ingresso e matrícula", "Gestão da vida acadêmica", "Emissão de diplomas e certificados", "Gestão de pessoas e folha de pagamento", "Assistência estudantil",
    "Pesquisa, extensão e eventos", "Compras e contratos", "Atendimento de saúde e apoio psicossocial", "Segurança de pessoas, instalações e sistemas",
    "Transparência e prestação de contas", "Apuração de responsabilidade",
]
DESTINATARIOS = [
    "Ministério da Educação", "Inep", "Capes ou CNPq", "Órgão de controle", "Ministério Público ou Poder Judiciário", "Receita Federal ou Previdência",
    "Órgão central de gestão de pessoas", "Instituição financeira", "Seguradora", "Fundação de apoio", "Empresa contratada para operar sistema",
]
VINCULO_ATIVIDADE = [
    "Curso técnico", "Graduação", "Pós-graduação", "Curso de curta duração", "Processo seletivo ou concurso", "Evento", "Pesquisa ou extensão",
    "Trabalho como servidor", "Estágio ou bolsa", "Contrato ou fornecimento", "Atendimento ao público",
]
ONDE_ACHAR = ["SUAP ou outro sistema", "Pasta física na secretaria", "Biblioteca", "Setor de saúde ou assistência", "Gestão de pessoas", "Não sei"]

PROVIDENCIAS = {
    "LOCALIZAR": "Localizar os dados do titular em cada sistema e arquivo da unidade",
    "CORRIGIR": "Corrigir os dados indicados no pedido",
    "ELIMINAR": "Eliminar, anonimizar ou bloquear os dados indicados",
    "COMPARTILHAMENTO": "Informar com quem os dados foram compartilhados",
    "CESSAR": "Cessar o tratamento baseado no consentimento revogado",
    "OUTRA": "Outra providência, descrita abaixo",
}
MEDIDAS_TOMADAS = {
    "INFORMOU": "Só busca e informação",
    "CORRIGIU": "Dados corrigidos",
    "ELIMINOU": "Dados eliminados",
    "ANONIMIZOU": "Dados anonimizados",
    "BLOQUEOU": "Dados bloqueados",
    "CESSOU": "Tratamento encerrado",
    "NAO_CUMPRIU": "Não foi possível cumprir (explique nas observações)",
}
# Pistas que o titular pode ter dado. O encarregado escolhe quais seguem para a unidade.
DADOS_BUSCA = {
    "cpf": ("CPF completo", True),
    "matricula": ("Matrícula", True),
    "outros_nomes": ("Outros nomes usados", True),
    "nome_mae": ("Nome da mãe", False),
    "telefone": ("Telefone", False),
}
