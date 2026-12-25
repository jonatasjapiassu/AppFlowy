"""Segundo conjunto fictício. Não serve para ajustar regras: só para conferir se elas valem em texto novo."""
DOCUMENTOS = {
    "inquerito_civil": """PORTARIA DE INSTAURAÇÃO DE INQUÉRITO CIVIL
O Procurador da República {{PESSOA|Leopoldo Martinelli Neto}}, no uso de suas atribuições, resolve converter a Notícia de Fato {{PROCESSO|1.20.004.000456/2023-19}} em inquérito civil para apurar possível acúmulo ilegal de cargos por {{PESSOA|Graziela Fonseca Bittencourt}}, professora do ensino básico.
Consta que {{PESSOA|Graziela}} mantém vínculo com a rede estadual desde {{DATA|01/02/2019}}. A representação foi feita por {{PESSOA|Valdemar Assis}}, morador da {{ENDERECO|Travessa Bom Jesus, 45, bairro Alto da Serra}}.
Oficie-se. O investigado {{PESSOA|Ubirajara Pinho}}, que assinou as folhas de frequência, deverá ser ouvido em {{DATA|18 de junho de 2024}}, às {{HORARIO|14h}}.""",
    "sindicancia_moral": """ATA DE OITIVA
Aos {{DATA|7 de maio de 2024}}, compareceu a depoente {{PESSOA|Jurema Castilho Ramos}}, RG {{RG|1234567-8 SSP/MT}}, a qual, perguntada, respondeu: que trabalha no setor desde {{DATA|agosto de 2018}}; que a coordenadora {{PESSOA|Neuza Trindade}} lhe retirou as atividades; que ouviu de {{PESSOA|Neuza}} que "aqui não tem lugar para gente doente"; que faz uso de {{SAUDE|escitalopram}} por {{SAUDE|transtorno de ansiedade}}; que {{PESSOA|Hamilton}} e {{PESSOA|Kátia Brandão}} presenciaram; que seu ramal é {{TELEFONE|3318-1400}}.
Nada mais disse. Eu, {{PESSOA|Dirceu Falcão}}, secretário da comissão, lavrei o termo.""",
    "importunacao": """RELATO DE IMPORTUNAÇÃO SEXUAL
Relatora: {{PESSOA|Tainá Vasconcelos}}
No dia {{DATA|09-11-2023}}, no ônibus institucional, o motorista terceirizado {{PESSOA|Genival}} passou a mão na perna da estudante {{MENOR|Emanuelly Prates}}, de {{IDADE|17 anos}}. A mãe, {{PESSOA|Cleonice Prates}}, foi avisada pelo WhatsApp {{TELEFONE|(66) 9 9123-4567}}.
{{MENOR|Emanuelly}} chorou muito e procurou a psicóloga {{PESSOA|Dra. Lívia Amorim}}. {{PESSOA|Genival}} é funcionário da empresa {{EMPRESA|Transportes Beija-Flor EIRELI}}.""",
    "tcu_compras": """TOMADA DE CONTAS ESPECIAL
O TCU, no processo {{PROCESSO|012.345/2022-6}}, apurou sobrepreço de {{VALOR|R$ 87.450,30}} na compra de computadores.
Foram citados o ex-reitor {{PESSOA|Benjamim Sarmento}} (CPF {{CPF|123.456.789-00}}) e a empresa {{EMPRESA|Informática Horizonte Ltda}}. O depósito foi feito via chave Pix {{CONTA|65999998888}}.
O fiscal, servidor {{PESSOA|Almir Rondon}}, SIAPE {{MATRICULA|1987654}}, atestou a nota em {{DATA|30.09.2021}}.""",
    "inassiduidade": """DESPACHO
Assunto: inassiduidade habitual
A servidora {{PESSOA|Marilda Espíndola}} acumulou 63 faltas entre {{DATA|março/2023}} e {{DATA|fevereiro/2024}}. Notificada por e-mail ({{EMAIL|m.espindola@exemplo.gov.br}}), {{PESSOA|Marilda}} alegou cuidar do filho {{MENOR|Theo}}, de {{IDADE|6 anos}}, com {{SAUDE|autismo}}.
Encaminhe-se à comissão presidida por {{PESSOA|SEVERINO DOS ANJOS}}.""",
}
