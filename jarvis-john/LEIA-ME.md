# John: seu assistente pessoal

Kit para montar o **John** no seu computador: um assistente que roda 100% na sua máquina,
entende português, responde falando com voz masculina e acorda com duas palmas.

Baseado no guia da Castilho IA ("Como montar o seu próprio Jarvis com o Claude") e no
projeto aberto OpenJarvis (Stanford), personalizado para você.

| | |
|---|---|
| Nome | John |
| Tom | descontraído, chama você de Jônatas |
| Voz | masculina, `pm_alex` (Kokoro) |
| Cérebro | local, `gemma4:e4b` (para 16 GB de RAM) |
| Privacidade | nada sai do computador; estatísticas e ranking desligados |

## O que tem na pasta

| Arquivo | Para quê |
|---|---|
| `PROMPT-DE-INSTALACAO.txt` | Texto para colar no Claude Code. Ele instala tudo. |
| `personalidade/SOUL.md` | Quem o John é e como ele fala. |
| `personalidade/USER.md` | O que o John sabe sobre você. Acrescente o que quiser. |
| `palmas.py` | Escuta o microfone e acorda o John com duas palmas. |
| `iniciar-john.bat` | Atalho para o Windows (dois cliques). |
| `iniciar-john.command` | Atalho para o Mac (dois cliques). |

## Passo a passo

**Antes:** cerca de 25 GB livres e internet boa. O cérebro tem uns 6,6 GB; o resto são programas e os modelos de voz.
No Windows, o instalador pode pedir o Visual Studio Build Tools (vários GB); o Claude Code instala para você.

1. **Instale o Claude Code** (uma vez só).
   - Windows, no PowerShell: `irm https://claude.ai/install.ps1 | iex`
   - Mac, no Terminal: `curl -fsSL https://claude.ai/install.sh | bash`
2. **Coloque esta pasta** `jarvis-john` num lugar fácil, por exemplo em Documentos.
3. **Abra o terminal dentro da pasta** e rode `claude`.
   - Windows: abra a pasta no Explorador, clique na barra de endereço, digite `powershell` e Enter.
   - Mac: clique com o botão direito na pasta → Serviços → Novo Terminal na Pasta.
4. **Cole o conteúdo de `PROMPT-DE-INSTALACAO.txt`** e acompanhe. Leia cada comando antes
   de aprovar. Ele não precisa de senha nem de chave de API.
5. No final, dê dois cliques em `iniciar-john.bat` (Windows) ou `iniciar-john.command` (Mac),
   bata duas palmas e fale com o John.

## Dia a dia

| Quero… | Como |
|---|---|
| Acordar com palmas | dois cliques no `iniciar-john` |
| Conversar por voz | `jarvis chat --voice` |
| Conversar digitando | `jarvis` |
| Pergunta rápida | `jarvis ask "..."` |
| Abrir o painel no navegador | `jarvis start` e depois `jarvis gui` |
| Ver se está tudo ok | `jarvis doctor` |

No Windows, se `jarvis` não for reconhecido, feche e abra o PowerShell de novo.

Para abrir o painel, rode sempre `jarvis start` antes de `jarvis gui`. Rodar só o
`jarvis gui` pode reinstalar o ambiente e apagar os pacotes de voz. No painel, a voz
pode não funcionar; para conversar por voz, use as palmas ou `jarvis chat --voice`.

## Privacidade: quatro cuidados

1. **Estatísticas:** se algum instalador perguntar se você aceita enviar estatísticas,
   digite **N**. Só apertar Enter conta como "sim". Para garantir:
   `jarvis config set analytics.enabled false`
2. **Ranking ou sorteio:** no painel do navegador, a janela "Share Your Savings" pede nome
   e e-mail. Clique em **Continue without sharing**.
3. **Pesquisa na internet:** o OpenJarvis vem com a ferramenta `web_search` ligada, que
   manda perguntas para um buscador. A instalação do kit desliga essa ferramenta.
4. **Personalidade:** `SOUL.md` e `USER.md` ficam só no seu computador. Não coloque senhas neles.

## Problemas comuns

- **O John fala em inglês ou não se apresenta como John:** confira se `SOUL.md` está na
  pasta de configuração do OpenJarvis (normalmente `.openjarvis` na sua pasta de usuário)
  e peça ao Claude Code para verificar.
- **Voz com sotaque estranho:** confira se `speech.voice_id` é `pm_alex` e se o espeak-ng está instalado.
- **Lento:** troque para `gemma4:e2b` e `jarvis config set speech.model base`.
- **As palmas não funcionam:** rode o atalho com `--calibrar` (ou `python palmas.py --calibrar`)
  e ajuste o `LIMIAR` em `palmas.py`. Para usar outro microfone, `python palmas.py --microfones`.
- **Acorda sozinho com barulho:** aumente o `LIMIAR`.
- **Mac pede permissão de microfone:** aceite para o Terminal (Ajustes do Sistema →
  Privacidade e Segurança → Microfone).
- **Mac diz que o atalho não pode ser aberto:** clique com o botão direito → Abrir.

## Mudar depois

- **Outra saudação:** edite `FRASE` em `palmas.py`.
- **Voz feminina:** `jarvis config set speech.voice_id pf_dora` e `VOZ = 'pf_dora'` em `palmas.py`.
- **Outro jeito de ser:** edite `SOUL.md` e copie de novo para a pasta `.openjarvis`.
