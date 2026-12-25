# Correções de segurança — Verificação

## Identificação

| Campo | Valor |
| --- | --- |
| Origem | Auditoria de segurança do backend e plano aprovado pelo investigador em 25-12-2026 (UTC) |
| Repositório | `FredericoXX/Projeto-Final` |
| Ramo | `fix/security-hardening`, sem commit à data dos testes |
| Data dos testes | 25-12-2026 (UTC) |
| Commit de referência | `330b12318a42b129bfc374795354ceb4a93b08f2` (merge do Pull Request #72) |
| Estado testado | Alterações locais sobre a referência, numa cópia isolada em Linux |
| Requisito | REQ-10, autorização e divulgação |

**Código testado.** O SHA-256 agregado dos 15 ficheiros de código, testes e
configuração é `c5ec593432a0361dd21bce6368786a5ef81a867153fc95e6b53c1ebae12858b1`. Calcula-se ordenando os
caminhos, juntando «caminho, espaço, SHA-256» por linha, com LF e sem quebra final.
Não inclui a documentação, atualizada depois dos testes.

## Veredicto

Os controlos automáticos passaram: 2 988 testes de backend, numa só execução com
PostgreSQL 17, e 123 de frontend, sem falhas nem testes ignorados.
Em Windows, o backend liga-se à base de dados do Compose quando `DATABASE_URL` usa
`127.0.0.1`. A integração na `main` depende de
autorização separada.

A revisão do investigador encontrou o [problema I1](#correção-de-i1), e a verificação
final encontrou [S1 e S2](#correção-de-s1-e-s2). Os três estão corrigidos.
Dos quatro achados da auditoria, dois ficam corrigidos no âmbito aprovado e dois só
em parte. O sistema não está preparado para produção.

Os resultados são testes técnicos com dados fictícios. Não incluem a conferência
dos sete documentos reais nem a avaliação E1–E5.

## Alterações

| Achado | Alteração | Estado |
| --- | --- | --- |
| 1 · Porta do PostgreSQL | Publicada só em `127.0.0.1` | **Parcialmente resolvido.** A rede fica fechada. A conta da aplicação continua a ter privilégios de administração |
| 2 · `access_roles` vazio | O formulário exige a escolha da audiência, sem opção pré-selecionada | **Mitigado.** Reduz o erro humano na interface. A API continua permissiva por omissão |
| 3 · Token de bootstrap | Vazio no exemplo e recusado com o valor antigo fora de `development` e `test`. Comparação em tempo constante | **Corrigido no âmbito aprovado** |
| 4 · Título em Markdown | `message_review.py` põe títulos, identificadores de caso, nomes e contactos dos serviços numa só linha e escapa-os | **Corrigido nesse ficheiro**, depois de I1 |
| Chave JWT de exemplo, omitida pela auditoria | Vazia no exemplo. Vazia é sempre recusada. Fora de `development` e `test`, também o valor antigo e chaves com menos de 32 caracteres | **Corrigido no âmbito aprovado** |

A palavra-passe de exemplo em `DATABASE_URL` também é recusada fora de
`development` e `test`. O texto dos erros de validação da configuração deixou de
incluir os valores recebidos, com os limites indicados em
[S1 e S2](#correção-de-s1-e-s2).

## Correção de I1

A primeira versão do escape não tratava os marcadores que só atuam no início de um
bloco. Na lista de documentos excluídos por validade, um título como
`# Secção falsa` abria um cabeçalho. O problema foi reproduzido com dois
renderizadores, `markdown-it-py` e Mistune, e abrangia também `- x`, `+ x`, `1. x`,
`1) x` e `2025. Regulamento`. Num cabeçalho, os `#` finais de um título
desapareciam.

O escape passou a cobrir `#` em qualquer posição e, no início do texto, `-`, `+`,
`=` e os números seguidos de ponto ou parêntese. Aplica-se também ao identificador
do caso, que entrava sem escape num cabeçalho.

Os testes novos interpretam o Markdown e exigem que cada um de 39 títulos hostis
produza a mesma estrutura que um título neutro, e que o avaliador leia o título
original. O mesmo se verifica nos nomes e contactos dos serviços. Repostos os
padrões de escape anteriores, 19 testes do ficheiro falham.

O Mistune, com tabelas, tarefas e notas de rodapé, confirma o resultado com uma
exceção: um URL escrito por extenso num título pode tornar-se uma ligação, em
visualizadores que as criam automaticamente. A ligação mostra o próprio endereço e
não altera a estrutura.

## Correção de S1 e S2

A verificação final encontrou dois casos em que um erro mostrava a palavra-passe da
base de dados. Ambos foram reproduzidos com valores fictícios antes da correção.

| Problema | Correção |
| --- | --- |
| **S1.** Em `production`, um `DATABASE_URL` com `@` e `:` por codificar na palavra-passe mostrava parte dela no erro de arranque | `config.py` trata também o `ValueError` do SQLAlchemy e responde só com o nome da variável |
| **S2.** Com `%` na palavra-passe, como em `a%40b`, a aplicação ligava-se, mas o Alembic falhava e mostrava o URL. Já acontecia na `main` | `alembic/env.py` duplica o `%`, que é especial na configuração do Alembic |

Cada caso tem um teste, que falhava antes da correção.

**O que fica protegido.** `hide_input_in_errors` retira os valores do texto do erro do
Pydantic. Não os retira de `errors()` nem de `json()`, e `repr(settings)` mostra os
segredos. A aplicação não usa nenhuma destas formas com a configuração.

## Decisões

| Decisão | Fundamento |
| --- | --- |
| Audiência obrigatória só na interface | Fecha a causa mais provável do esquecimento sem mudar o contrato da API. Aprovada pelo investigador |
| Conta sem privilégios de administração adiada | Trata-se em conjunto com a Row-Level Security, que depende dela. Aprovada pelo investigador |
| Aceitar os valores antigos em `development` e `test` | Os segredos dos ficheiros `.env` locais já existentes continuam a ser aceites |
| Acrescentar `markdown-it-py==4.4.0` a `requirements.txt` | Os testes precisam de interpretar o Markdown. A biblioteca já era instalada com o FastAPI; fica explícita |
| Não escapar `_` dentro de uma palavra | Não tem efeito em Markdown, e escapá-lo tornaria ilegíveis os endereços de contacto |

**Ficheiros fora da lista do plano.** `DocumentDetailPage.tsx` passou a importar a
lista de papéis de `types/documents.ts`, para não haver duas cópias.
`frontend/README.md` descreve a nova escolha. O âmbito não mudou.

## Controlos executados

| Comando | Resultado |
| --- | --- |
| `docker compose config --quiet` | Passou. A configuração resolvida indica `host_ip: 127.0.0.1` |
| `docker compose up -d --wait`, em Linux | Base disponível em `127.0.0.1:5433`. Ligação recusada pelo endereço de rede da máquina |
| `python -m pip check` e importação da aplicação | Passaram |
| `ruff check .` | Sem erros |
| `mypy app tests scripts` | Sem erros em 340 ficheiros |
| `alembic upgrade head`, `current`, `heads`, `check` | Uma só head, `c936e1f0a7b4`, sem diferenças. Não há migração nova |
| `python -m pytest -q` | 2 988 aprovados, 0 falhados, 0 ignorados, em 272 segundos |
| `npm ci` | 297 pacotes instalados a partir do ficheiro de versões fixas |
| `npm run lint`, `typecheck`, `build` | Passaram |
| `npm run test:run` | 123 aprovados em 12 ficheiros |
| `git diff --check` | Sem erros |

A bateria de backend correu **numa só execução**, contra o PostgreSQL 17.12 iniciado
pelo `docker-compose.yml` alterado, com Python 3.12 e Tesseract. Substitui a
execução anterior, feita em três grupos com PostgreSQL 16. A CI só corre
depois do push, no Pull Request.

### Verificação em Windows

Ensaio num clone temporário de `330b123` com as alterações de `docker-compose.yml`,
`config.py` e `bootstrap.py`, confirmadas por SHA-256, e num projeto do Compose
separado, na porta 55433. O contentor, o volume e a pasta foram removidos no fim, e
os contentores existentes não foram alterados. Ambiente: Windows 11 Pro, Docker
Desktop 4.79.0, Compose 5.1.4 e Python 3.12.10.

| Verificação | Resultado |
| --- | --- |
| Porta publicada | `127.0.0.1:55433`. Ligação recusada pelos dois endereços IPv4 de rede da máquina |
| `DATABASE_URL` com `127.0.0.1` | Ligação em 23 ms (mediana de 20) |
| `DATABASE_URL` com `localhost` | **Cerca de 130 segundos por ligação** (3 medições) |
| `alembic upgrade head` e `check` | Passaram |
| `test_institutions.py`, `test_auth.py` e `test_settings_validation.py` | 60 aprovados, em 14,9 segundos com `127.0.0.1` |
| Arranque com chave JWT vazia ou segredos de exemplo em `production` | Recusado em todos os casos |
| `GET /api/v1/health` e bootstrap com e sem token | `200`, `201` e `401`, como esperado |

**Causa da demora.** Nesse computador, `localhost` resolve primeiro para `::1`, onde
a porta deixou de estar publicada. O `.env.example` e o manual passaram a usar
`127.0.0.1`, e um teste novo confirma que coincidem com o Compose. Essa alteração
dos exemplos foi feita depois do ensaio, que já tinha medido a configuração
resultante. Publicar também em `[::1]` resolveria a demora, mas foi ensaiado em
Linux sem IPv6 e impede o contentor de arrancar.

O ensaio é anterior às correções de S1 e S2, verificadas só em Linux.
Não foram verificados em Windows a bateria completa, o frontend nem o acesso a
partir de outro dispositivo.
**Aviso.** O `starlette.testclient` assinala que o uso de `httpx` está obsoleto. Não
resulta desta alteração.

**Dependências do frontend.** O `npm ci` assinala vulnerabilidades conhecidas em
dependências já existentes. Nas de produção, `npm audit --omit=dev` indica duas
entradas, `react-router` e `react-router-dom`, de gravidade alta e moderada. São seis avisos,
todos resolvidos a partir de `react-router` 7.18.5. Não foram corrigidos aqui, por
estarem fora do âmbito, e há uma proposta de issue separada.

## Testes

| Ficheiro | O que verifica |
| --- | --- |
| `test_settings_secrets.py` (novo) | Segredos de exemplo por ambiente, chave vazia ou curta, erros sem segredos, Alembic com palavra-passe codificada, cópia do `.env.example` por preencher e recusa do bootstrap sem token |
| `test_policy_v1_message_review_escaping.py` (novo) | Títulos e serviços com HTML, Markdown e quebras de linha, sobre a estrutura interpretada. Títulos normais sem alteração |
| `documents.test.tsx` | Três casos novos: escolha obrigatória e papéis enviados, toda a instituição, e limpeza ao cancelar |

Os dois ficheiros novos de backend têm 136 testes, 41 e 95, o que explica a passagem
de 2 852 para 2 988. Nenhum teste de backend anterior foi alterado.

**Testes existentes alterados.** Quatro testes de `documents.test.tsx` ganharam o
passo de escolher a audiência, como previa o plano. As verificações são as mesmas:

- `creates a document with Save and opens its detail`
- `Save and New keeps the form open, resets fields and refocuses the title`
- `keeps the typed data when creation fails`
- `disables every field while a document is being created`

**Ensaios adicionais.** O material de revisão gerado a partir da recolha sintética é
igual, byte a byte, antes e depois da alteração. O formulário foi visto num
navegador, com respostas simuladas da API.

## Critérios de aceitação

| N.º | Critério | Resultado |
| --- | --- | --- |
| 1 | Em `production`, os valores de exemplo impedem o arranque sem mostrar o segredo | Cumprido, depois da correção de S1 |
| 2 | Em `development` e `test`, são aceites. A chave vazia nunca é | Cumprido |
| 3 | O exemplo por preencher não arranca. Sem token, o bootstrap é recusado | Cumprido |
| 4 | Porta em `127.0.0.1` e ligação à base em Windows | Cumprido com `127.0.0.1`. Com `localhost`, ver [Windows](#verificação-em-windows) |
| 5 | O formulário não envia sem audiência ou sem papéis | Cumprido |
| 6 | «Guardar e Novo» e «Cancelar» limpam a escolha | Cumprido |
| 7 | Títulos hostis inertes e títulos normais iguais | Cumprido depois da correção de I1 |
| 8 | Controlos de qualidade | Cumprido no ambiente indicado |

## Limitações

- Em Windows, um `.env` com `localhost` em `DATABASE_URL` provoca esperas de cerca de
  130 segundos por ligação. Tem de ser alterado para `127.0.0.1`.
- Com `ENVIRONMENT=development`, um servidor aceita os segredos de exemplo.
- Um pedido à API sem `access_roles` cria um documento visível a toda a instituição.
- Os documentos existentes sem papéis não mudaram e devem ser revistos.
- `annotation_material.py`, citado na auditoria, não existe neste repositório. Se for
  integrado, deve usar a mesma função de escape.
- O comprimento mínimo da chave JWT não garante que seja aleatória. Deve ser gerada
  com o comando documentado.
- A conta da aplicação tem privilégios de administração na base de dados. A tratar com
  a Row-Level Security.
- Em `development`, um `DATABASE_URL` com `@` e `:` por codificar ainda mostra parte da
  palavra-passe no erro de arranque. Em qualquer ambiente, um `@` por codificar pode
  mostrá-la no erro de ligação. O manual indica como codificar.
- Um pedido de entrada incompleto recebe `422` com os dados enviados, incluindo a
  palavra-passe. A resposta vai só para quem fez o pedido. É o comportamento do
  FastAPI, anterior a esta alteração.
- `set_id` e `language`, escritos por quem prepara o ficheiro de casos, são texto livre
  e entram sem escape no material de revisão. O formato de `service_id` é validado na
  publicação do catálogo, mas não na leitura de um relatório arquivado.
- As vulnerabilidades de `react-router` continuam por tratar.
- O papel `user` continua disponível na interface, embora o prompt de
  desenvolvimento o reserve sem utilização. A rever na Fase 6.
- O limite de pedidos e os riscos de divulgação indireta continuam por resolver. São
  obrigatórios antes da disponibilização pública.

## Efeito numa instalação existente

1. No `.env`, substituir `localhost` por `127.0.0.1` em `DATABASE_URL` e
   `TEST_DATABASE_URL`.
2. Recriar o contentor com `docker compose up -d`, para a porta mudar. Até lá, a base
   continua publicada em todas as interfaces. Os dados mantêm-se.
3. Num servidor partilhado, substituir os segredos de exemplo e definir
   `ENVIRONMENT=production`. Mudar a chave JWT termina as sessões abertas.
4. Retirar `BOOTSTRAP_TOKEN` depois da inicialização.
