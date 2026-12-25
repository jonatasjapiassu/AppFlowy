# Plataforma LGPD

Portal do titular, inventário de dados, incidentes, minutas preenchidas em tela, assinatura e trilha de auditoria. Feita em Django, a mesma base do SUAP. É independente do AppFlowy: só divide o repositório.

## Testar na sua máquina

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
export DEBUG=1
.venv/bin/python manage.py migrate
.venv/bin/python manage.py createcachetable
.venv/bin/python manage.py criar_admin MATRICULA "Nome Completo"
.venv/bin/python manage.py runserver
```

Abra http://localhost:8000, entre como administrador, cadastre as unidades e o usuário com papel de encarregado.

Testes: `DEBUG=1 .venv/bin/python manage.py test`.

## Produção

Copie `.env.example` para `.env`, preencha e rode:

```sh
docker compose up -d --build
docker compose exec web python manage.py migrate
docker compose exec web python manage.py createcachetable
docker compose exec web python manage.py criar_admin MATRICULA "Nome" --sem-senha
```

Publique atrás de um proxy reverso com HTTPS. Agende todo dia `manage.py avisar_prazos` e `manage.py verificar_auditoria`, e guarde o último elo que este mostra fora do servidor: é o que permite provar que a trilha não foi refeita.

O usuário do banco usado pela aplicação é dono das tabelas e poderia remover o gatilho que protege a trilha. A conferência acusa a adulteração, mas não a impede.

## Papéis

| Papel | Alcance |
|---|---|
| Ponto focal | Demandas enviadas à própria unidade. Vê o nome do titular e só os dados que o encarregado liberar; depois da resposta, a demanda sai da vista |
| Servidor | Inventário da própria unidade |
| Encarregado geral | Solicitações, conferência do inventário, incidentes, documentos e trilha. O substituto recebe o mesmo papel em conta própria |
| Auditor | Leitura do inventário e da trilha, sem dados de titulares |
| Administrador | Contas, senhas provisórias, unidades, sistemas e integrações, sem dados de titulares |

A senha provisória só serve para criar a definitiva, no primeiro acesso. O segundo fator é obrigatório para todos.

## Primeiros cadastros

Em *Sistemas > Importar lista*, o administrador cola os campi e os sistemas da instituição. Cada ponto focal responde, sistema por sistema, se localizou os dados. O encarregado pode incluir sistemas e arquivos físicos a qualquer tempo.

Em *Normas*, a plataforma mostra o que aplica e alerta após 180 dias sem conferência. Ela não busca mudanças na internet: quem relê a norma registra o resultado.

## SUAP

**Login.** Cadastre no SUAP uma aplicação OAuth2 confidencial, do tipo *authorization code*, com retorno em `<URL_PUBLICA>/entrar/suap/retorno/`. O caminho de dados do usuário muda entre versões: confira em `<SUAP_URL>/api/docs/` e ajuste `SUAP_CAMINHO_USUARIO`. Só entra quem o administrador técnico cadastrou.

**Assinatura.** Não foi encontrada API pública do SUAP para criar ou assinar documento a partir de outro sistema. A plataforma assina por conta própria, com segundo fator (assinatura eletrônica simples, Lei nº 14.063/2020, art. 4º, I; Decreto nº 10.543/2020, art. 4º, § 3º), e permite vincular o número, o verificador e o PDF do documento assinado no SUAP.

## API

Token em `Authorization: Bearer`, criado em Integrações, com permissões e validade.

| Rota | Permissão |
|---|---|
| `GET /api/v1/inventario` | `inventario:ler` |
| `POST /api/v1/solicitacoes` | `solicitacoes:criar` |
| `GET /api/v1/solicitacoes/<protocolo>` | `solicitacoes:ler` |

O corpo do `POST` é JSON com `direito`, `nome`, `cpf`, `email`, `descricao` e `ciencia: true`; `vinculo`, `representante`, `formato`, `campus` (sigla), `atividade`, `curso_setor`, `periodo`, `matricula`, `onde_achar`, `outros_nomes`, `nome_mae` e `telefone` são opcionais.

## Onde mudar

- Minutas e formulários: `lgpd/minutas.py`
- Travas: `lgpd/regras.py`
- Prazos e fundamentos: `lgpd/prazos.py`
- Opções das listas de escolha: `lgpd/listas.py`
- Normas aplicadas: `lgpd/normas.py`
