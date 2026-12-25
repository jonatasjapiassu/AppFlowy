# Anonimizador offline

Tira dados pessoais e sensíveis de um documento e mantém a história, para que o texto possa ir a uma IA ou a outro setor. Tudo roda no próprio computador. Depois da instalação, o programa não precisa de internet e bloqueia as próprias conexões externas.

## Instalar no Windows

1. Instale o Python 3.13 (python.org).
2. Dê dois cliques em `instalar.bat`. Só este passo usa a internet.
3. Para usar, dê dois cliques em `iniciar.bat`. A tela abre no navegador.

Para ler páginas escaneadas, instale também o Tesseract com o idioma português. Sem ele, o programa avisa quais páginas não leu.

No Linux ou no macOS: `python3.13 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/python -m anonimizador`.

## Usar

1. Abra o documento.
2. Marque os perfis. O programa sugere os que parecem caber.
3. Revise. Azul é protegido, amarelo espera decisão, cinza fica. Para proteger algo que passou, selecione o trecho. Para unir duas grafias da mesma pessoa, dê a elas o mesmo marcador.
4. Gere o texto limpo e copie para a IA, ou salve em Word, PDF ou texto.
5. Na aba "Devolver os dados à resposta", cole o que a IA respondeu. Os nomes voltam no lugar dos marcadores.

O cofre guarda a correspondência entre marcadores e dados. Ele serve para devolver os nomes outro dia e para manter os mesmos marcadores nos demais documentos do processo.

## Como os perfis se cruzam

Quando dois perfis discordam sobre um tipo de dado, vale a ação mais forte:

| Ação | Efeito |
|---|---|
| travar | protege sempre; soltar exige confirmação |
| preservar | mantém, porque a análise depende do dado |
| proteger | troca por marcador |
| alertar | exige decisão antes de gerar |
| manter | deixa como está |

Exemplo: "Prescrição", "Menor de idade" e "Saúde" juntos mantêm as datas dos fatos e escondem a criança, a escola e o diagnóstico. A data de nascimento sai, mesmo quando as outras ficam.

Os marcadores dizem o papel no caso (`[VITIMA_1]`, `[INVESTIGADO_1]`, `[TESTEMUNHA_1]`), para a IA entender quem fez o quê.

## Proteções

- O texto só é gerado depois de resolvidos os alertas e de uma segunda leitura, que procura dado protegido à mostra. Se achar, nada sai.
- Documento e correspondência ficam na memória e somem ao fechar o programa.
- O cofre só existe com senha (Argon2id e AES-256-GCM). Senha perdida não se recupera.
- O arquivo gerado é novo. Metadados, comentários e alterações do original não passam para ele.
- O relatório traz perfis, contagens e códigos de integridade, sem nenhum dado do documento.

## Limites

- **O programa erra, e a revisão do texto inteiro é indispensável.** Em textos fictícios nunca vistos, a primeira medição achou 43 de 51 dados (84%) em um conjunto e 44 de 51 (86%) em outro. Os casos perdidos foram corrigidos depois, mas os conjuntos são pequenos, e em documento real o resultado pode ser menor.
- Trocar nomes por marcadores é pseudonimização. Enquanto existir a correspondência, ou se o contexto apontar a pessoa, o texto continua sendo dado pessoal. O indicador de risco ajuda a perceber isso, mas não mede o risco com exatidão.
- A formatação do original não é mantida.
- Imagens dentro de um Word não são lidas. O programa avisa quando existem.
- `.doc` antigo precisa ser salvo como `.docx`.
- O programa ainda não foi executado em Windows; foi testado em Linux.

## Testes

    python -m unittest testes.test_tudo
    python -m testes.medir [conferencia|inedito]

## Origem

O desenho partiu do estudo de TecJustiça Sigilo, themis-lgpd, DocSanitizer e lgpd-guard. Nenhum código deles foi copiado. O modelo de português é o `pt_core_news_md`, da spaCy (CC BY-SA 4.0).
