"""Documentos fictícios. {{CATEGORIA|texto}} marca o que deve ser achado; [[texto]] o que não deve ser protegido."""
DOCUMENTOS = {
    "mp_noticia_de_fato": """MINISTÉRIO PÚBLICO FEDERAL
Notícia de Fato nº {{PROCESSO|1.20.000.000123/2024-55}}
Trata-se de notícia de fato instaurada a partir de representação do Sr. {{PESSOA|Antônio Ferreira Lopes}}, CPF {{CPF|529.982.247-25}}, residente na {{ENDERECO|Rua das Acácias, nº 120, bairro Jardim Novo}}, telefone {{TELEFONE|(65) 99999-1234}}, contra o servidor {{PESSOA|Marcelo Teixeira Prado}}.
Segundo o noticiante, em {{DATA|14/03/2023}}, {{PESSOA|Marcelo}} teria utilizado veículo oficial, placa {{PLACA|QBC-1A23}}, para fins particulares.
A Promotora de Justiça {{PESSOA|Helena Duarte Moraes}} determinou a expedição de ofício ao Instituto, com prazo de 10 dias. O e-mail do representante é {{EMAIL|antonio.lopes@exemplo.com}}.
Cumpra-se. {{PESSOA|HELENA DUARTE MORAES}}""",
    "pad_abandono": """TERMO DE INDICIAÇÃO
Processo nº {{PROCESSO|23000.001234/2024-11}}
A Comissão de Processo Administrativo Disciplinar, designada pela Portaria nº 45, de {{DATA|10 de janeiro de 2024}}, indicia o servidor {{PESSOA|JOÃO CARLOS PEREIRA}}, matrícula SIAPE {{MATRICULA|1234567}}, ocupante do cargo de Assistente em Administração, por abandono de cargo.
O acusado faltou ao serviço, sem justificativa, de {{DATA|02/05/2023}} a {{DATA|15/06/2023}}. A chefia imediata, {{PESSOA|Rosângela Matos}}, registrou que {{PESSOA|João Carlos}} não compareceu às {{HORARIO|08:00}} nem comunicou ausência.
Em defesa, {{PESSOA|Pereira}} apresentou atestado com {{SAUDE|CID F32.1}} e relatou {{SAUDE|depressão}}. A testemunha {{PESSOA|Luzia Barreto}} confirmou as ausências.
A pretensão punitiva não está prescrita, pois a Administração teve ciência em {{DATA|20/06/2023}}.""",
    "assedio_sexual": """RELATÓRIO DE INVESTIGAÇÃO PRELIMINAR SUMÁRIA
A vítima, {{PESSOA|Camila Rezende Alves}}, estudante, relatou que o professor {{PESSOA|Otávio Nogueira}} a chamou para a sala após a aula e fez comentários de conotação sexual.
Disse que o fato ocorreu em {{DATA|5 de abril de 2024}}, por volta das {{HORARIO|19h30}}, no {{LOCAL|Campus Serra Azul}}, e que desde então tem {{SAUDE|crises de pânico}}.
{{PESSOA|Camila}} informou que a colega {{PESSOA|Bruna}} presenciou a cena. {{PESSOA|Otávio}} negou os fatos.
O contato da vítima é {{EMAIL|camila.alves@exemplo.edu.br}}. Ela pediu sigilo.""",
    "menor": """OFÍCIO DO CONSELHO TUTELAR
A adolescente {{MENOR|Yasmin Cordeiro}}, nascida em {{NASCIMENTO|12/08/2009}}, com {{IDADE|14 anos}}, filha de {{PESSOA|Sônia Cordeiro}}, estuda na {{LOCAL|Escola Estadual Monte Claro}}.
A genitora relatou que {{MENOR|Yasmin}} foi abordada por um servidor na saída da aula, em {{DATA|03/10/2023}}.
Contato da mãe: {{TELEFONE|(65) 3333-4444}}. Endereço: {{ENDERECO|Avenida Brasil, 500, bairro Centro}}, CEP {{CEP|78000-100}}.""",
    "cgu_auditoria": """RELATÓRIO DE AUDITORIA
A Controladoria-Geral da União avaliou a maturidade da gestão de riscos e verificou que não há plano de continuidade aprovado.
O Acórdão nº 1234/2023 do Tribunal de Contas da União recomendou providências até {{DATA|30/11/2024}}.
Verificou-se que o servidor de arquivos no endereço {{IP|10.20.30.40}} está {{VULNERABILIDADE|desatualizado}} e sujeito à falha {{VULNERABILIDADE|CVE-2021-44228}}. A senha: {{CREDENCIAL|Mudar@2024}} estava anotada em papel.
O responsável indicado foi {{PESSOA|Wesley Antunes Braga}}, Coordenador de Infraestrutura.""",
    "licitacao": """PARECER SOBRE O PREGÃO ELETRÔNICO
A empresa {{EMPRESA|Alfa Serviços Gerais Ltda}}, CNPJ {{CNPJ|11.222.333/0001-81}}, venceu o certame pelo valor de {{VALOR|R$ 1.250.000,00}}.
O sócio {{PESSOA|Ricardo Guimarães Filho}}, CPF {{CPF|11144477735}}, é cunhado do pregoeiro {{PESSOA|Edson Vilela}}.
O pagamento foi feito em {{DATA|22/02/2024}} na agência {{CONTA|1234}}, conta corrente {{CONTA|56789-0}}.
Assinado eletronicamente por {{PESSOA|Patrícia Lemos de Sá}}, fiscal do contrato.""",
    "denuncia": """MANIFESTAÇÃO REGISTRADA NA OUVIDORIA
Venho denunciar que o diretor {{PESSOA|Gilson}} persegue os colegas e pratica assédio moral desde {{DATA|março de 2022}}.
Ele grita com a servidora {{PESSOA|Ivone Sampaio}} e a chama de incompetente na frente de todos. O {{PESSOA|Gilson Farias}} também debochou do {{PESSOA|Davi}}, por ser {{SENSIVEL|evangélico}}.
A {{PESSOA|Ivone}} está em {{SAUDE|tratamento psiquiátrico}} e toma {{SAUDE|sertralina}}.
Podem falar comigo no celular {{TELEFONE|65 98888-7777}}.""",
    "jornada": """NOTA TÉCNICA SOBRE CUMPRIMENTO DE JORNADA
Interessado: {{PESSOA|Fábio Queiroz da Rocha}}
Matrícula {{MATRICULA|2345678}}
Consta da folha de ponto que o servidor registrou entrada às {{HORARIO|07:00}} e saída às {{HORARIO|13:00}} nos dias {{DATA|4, 5 e 6 de setembro de 2023}}, embora as câmeras mostrem {{PESSOA|Fábio}} fora da unidade.
O chefe do setor, Sr. {{PESSOA|Nivaldo Pacheco}}, homologou o ponto. {{PESSOA|Nivaldo}} disse que {{PESSOA|Queiroz}} compensava as horas em casa.
Aplica-se a Lei nº 8.112, de {{DATA|11 de dezembro de 1990}}.""",
}
