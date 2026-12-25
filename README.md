# Assistente Institucional Agêntico

O projeto visa desenvolver um assistente institucional que possa ser instalado
e configurado em diferentes instituições. O protótipo da dissertação usa
pedidos académicos no ensino superior como caso de teste. A aplicação
pesquisa documentos da instituição, apresenta respostas com fontes e permite
testar uma [política de decisão](docs/decision-policy.md) com quatro ações
possíveis — responder, pedir esclarecimentos, abster-se ou encaminhar.

Numa fase posterior, será avaliado se é possível reproduzir a implantação
noutras instituições, adaptando os documentos, as regras e os serviços a
cada contexto.

**Estado em 24 de dezembro de 2026** · A Fase 1 está implementada e testada
localmente no ramo `feat/moment-07-phase-1`. A nova API permite verificar
disposições e competências. A pesquisa e as respostas do chat continuam a
usar o fluxo anterior.

- [Estado e resultados das Fases 0 e 1](#estado-do-projeto)
- [Como rever e publicar disposições](#documentos-e-catálogo-de-serviços)
- [Plano das Fases 2 a 8](#próximas-fases)

## Arquitetura e arranque rápido

A aplicação Python encontra-se integralmente em [`backend/`](backend/). O Docker
Compose na raiz do repositório executa apenas o PostgreSQL (com pgvector); a
aplicação FastAPI é executada localmente a partir de `backend/`, não num contentor.

Uma interface web mínima encontra-se em [`frontend/`](frontend/) (React +
TypeScript + Vite). Ela demonstra o fluxo completo — iniciar sessão, manter uma
conversa fundamentada com fontes e gerir documentos como gestor documental
(`knowledge_manager`) — sem Swagger nem pedidos manuais. O servidor de desenvolvimento encaminha `/api` para
o backend (mesma origem, sem CORS permissivo); consulte
[`frontend/README.md`](frontend/README.md). Início rápido:

```bash
cd frontend
npm ci
npm run dev   # http://localhost:5173, backend em http://127.0.0.1:8000
```

## Pré-requisitos

- Python 3.12
- Docker (para PostgreSQL + pgvector)
- Node.js e npm para a interface web

## Configuração

### 1. Criar o arquivo de ambiente

A partir da raiz do repositório:

```powershell
Copy-Item .env.example .env
```

Edite `.env` com os seus valores locais. `DATABASE_URL` deve corresponder aos
valores `POSTGRES_*` abaixo e à porta exposta em `POSTGRES_HOST_PORT`, acessível
apenas na própria máquina, em `127.0.0.1` e não em `localhost`. `JWT_SECRET_KEY` vem vazia e é obrigatória: sem ela, a
aplicação recusa arrancar. Para inicializar uma instituição, defina também
`BOOTSTRAP_TOKEN` — consulte
[Inicialização de uma instituição](#inicialização-de-uma-instituição). Gere cada
um dos dois valores com:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Num servidor partilhado, use `ENVIRONMENT=production`: só `development` e `test`
aceitam os segredos de exemplo.

### 2. Iniciar o PostgreSQL (Docker Compose)

A partir da raiz do repositório:

```powershell
docker compose up -d
docker compose ps
```

Isso inicia um único serviço `database` (`pgvector/pgvector:pg17`). É o único
contentor deste projeto — não há contentor para a API.

### 3. Criar o ambiente virtual Python

A partir de `backend/`:

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 4. Aplicar as migrações

A partir de `backend/` (com o ambiente virtual ativo):

```powershell
alembic upgrade head
```

### 5. Criar a instituição de demonstração (opcional)

A partir de `backend/` (com o ambiente virtual ativo):

```powershell
python -m scripts.seed_demo_institution
```

### 6. Executar a API localmente

A partir de `backend/` (com o ambiente virtual ativo):

```powershell
uvicorn app.main:app --reload
```

A API fica disponível em `http://127.0.0.1:8000`, com documentação interativa
em `http://127.0.0.1:8000/docs`.

### 7. Executar os testes

A partir de `backend/` (com o ambiente virtual ativo):

```powershell
pytest -q
```

Os testes usam uma base de dados dedicada (consulte
`backend/tests/conftest.py`) e nunca alteram a base de desenvolvimento.

### 8. Validar antes de fazer commit

A partir de `backend/` (com o ambiente virtual ativo), execute as mesmas
verificações usadas pela integração contínua:

```powershell
pytest -q
ruff check .
mypy app tests scripts
alembic upgrade head
alembic check
```

O gate completo, incluindo `docker compose config --quiet` e o smoke test de
importação, está em [`docs/ai/03-quality-gates.md`](docs/ai/03-quality-gates.md).

## Inicialização de uma instituição

Ainda não existe o papel `platform_admin`. Por isso, a criação de uma
instituição e o registo do seu primeiro administrador não são endpoints
abertos: são protegidos pelo segredo partilhado `BOOTSTRAP_TOKEN` (definido em
`.env`), enviado no cabeçalho `X-Bootstrap-Token`. Trata-se de um substituto
temporário e explícito para a administração ao nível da plataforma, destinado
apenas à inicialização. Depois dela, deixe `BOOTSTRAP_TOKEN` vazio e reinicie a
API: quem tiver o token pode criar instituições e desativar as existentes. Volte a
defini-lo só enquanto precisar destas operações.

As operações regulares após o primeiro administrador usam autenticação JWT
normal. As exceções são as próprias operações de inicialização — criar outra
instituição, registar o primeiro administrador de outra instituição e
ativar/desativar uma instituição por meio de
`PATCH /api/v1/bootstrap/institutions/{id}/status` (consulte
[Reativação de uma instituição](#reativação-de-uma-instituição)) — que continuam
a usar `X-Bootstrap-Token`.

1. Crie a instituição (exige `X-Bootstrap-Token`):

   ```
   POST /api/v1/institutions
   X-Bootstrap-Token: <seu BOOTSTRAP_TOKEN>

   {
     "name": "Universidade Exemplo",
     "code": "UEX",
     "default_language": "pt",
     "supported_languages": ["pt", "en"]
   }
   ```

2. Registe o primeiro administrador da instituição (também exige
   `X-Bootstrap-Token`; uma segunda chamada para a mesma instituição falha com
   409, pois apenas um administrador pode ser registado por este endpoint —
   administradores adicionais são criados por um administrador autenticado
   através de `POST /api/v1/users`):

   ```
   POST /api/v1/auth/register-initial-admin
   X-Bootstrap-Token: <seu BOOTSTRAP_TOKEN>

   {
     "institution_id": "<id obtido no passo 1>",
     "full_name": "Utilizador Administrador",
     "email": "admin@example.com",
     "password": "..."
   }
   ```

3. Inicie sessão para obter um token Bearer:

   ```
   POST /api/v1/auth/login
   { "email": "admin@example.com", "password": "..." }
   ```

4. Use `Authorization: Bearer <token>` em todos os outros endpoints
   (`/api/v1/users`, `/api/v1/conversations` e `GET`/`PATCH`
   `/api/v1/institutions/{id}`). Um administrador só pode ler ou atualizar a
   própria instituição. Outro `institution_id` é informado como 404, não 403,
   para nunca revelar a existência de outros locatários. Um administrador
   institucional também não pode ativar ou desativar a própria instituição por
   este endpoint PATCH; o envio de `is_active` é rejeitado com 422 (consulte a
   secção seguinte).

### Reativação de uma instituição

Um administrador institucional não pode definir o campo `is_active` da própria
instituição por meio de `PATCH /api/v1/institutions/{id}`. Isso permitiria
bloquear o próprio acesso e o de todos os utilizadores da instituição, sem uma
forma de recuperação pela API regular. A ativação ou desativação de uma
instituição só é possível por um endpoint de inicialização, protegido pelo
mesmo `X-Bootstrap-Token`:

```
PATCH /api/v1/bootstrap/institutions/{institution_id}/status
X-Bootstrap-Token: <seu BOOTSTRAP_TOKEN>

{ "is_active": true }
```

Esse endpoint altera somente `is_active` e rejeita qualquer outro campo no
payload. Não há um papel `platform_admin` nem uma interface administrativa por
trás dele; é um mecanismo de recuperação deliberadamente mínimo e explícito
para este protótipo.

## Perfis e permissões

A autorização é decidida no backend por uma matriz explícita
([`backend/app/core/permissions.py`](backend/app/core/permissions.py)); a
interface apenas se adapta à lista de permissões devolvida por
`GET /api/v1/auth/me`. Resumo — o detalhe, a mudança de contrato e os limites
estão em [`docs/institutional-access.md`](docs/institutional-access.md):

| Papel | Pode |
| --- | --- |
| `admin` | gerir contas, a configuração da própria instituição e as associações de identidade externa |
| `knowledge_manager` | gerir documentos e versões, rever disposições e publicar configurações de evidência |
| `staff` | base do futuro operador institucional; nesta etapa, só as próprias conversas |
| `student`, `user` | consultar os próprios pedidos académicos, se houver associação autorizada |

Todas as contas usam apenas as **próprias** conversas, perguntam, pesquisam
evidência e pedem encaminhamento E1. **Mudança intencional:** o `admin`
institucional deixou de ler conversas de outros utilizadores e deixou de gerir
documentos — essa permissão passou para `knowledge_manager`, criado por um
admin com `POST /api/v1/users` e `"role": "knowledge_manager"`. Nenhuma conta
existente foi convertida.

A consulta dos próprios pedidos académicos (`/api/v1/academic-requests`) é uma
**preparação** para a futura API institucional: existe apenas um adaptador
simulado, com dados sintéticos, desativado por omissão
(`INSTITUTIONAL_DATA_PROVIDER=disabled`). Não há SSO nem ligação a nenhum
sistema real, e o chat continua a responder apenas com documentos.

## Estado do projeto

A **Fase 0** fixou a referência `v1.7` no commit
`c1fdfa51e26844233fa8cb801785c493a4be1043` e mapeou os 16 requisitos da
dissertação. O diagnóstico identificou três limitações principais. Os
segmentos terminavam em cada página, as datas pertenciam ao documento
inteiro e o catálogo indicava um serviço por tema sem comprovar competência
para a intervenção pedida.

A **Fase 1** acrescentou um registo de disposições e um catálogo de
competências por instituição. A tabela compara a referência limpa com as
alterações locais sobre o mesmo commit. O [relatório de verificação](docs/relatorios/moment-07-verification.md)
identifica o conteúdo testado, os comandos e os resultados por critério.

| Execução | Backend | Frontend | Total aprovado | Falhas | Revisão Alembic |
| --- | ---: | ---: | ---: | ---: | --- |
| Fase 0 · 23/12/2026 | 2 715 | 120 | 2 835 | 0 | `a8c4e2f6b1d9` |
| Fase 1 · 24/12/2026 | 2 734 | 120 | 2 854 | 0 | `b712ad507ed3` |

Os 19 novos testes já estão incluídos no total do backend. Os critérios
T1–T14 passaram com dados fictícios. A conferência dos sete documentos
institucionais e a avaliação experimental E1–E5 continuam pendentes.

A **Fase 2** acrescentou a pesquisa por disposição e o acesso público de uma
instituição por instalação. Está implementada localmente, sobre `3658171`,
com 2 852 testes de backend aprovados em Linux, em 25-12-2026. O
[relatório](docs/relatorios/moment-08-verification.md) indica os testes, as
decisões e as limitações.

## Documentos e catálogo de serviços

O [Momento 7](docs/ai/moments/moment-07.md) implementa a secção 5.2.
A [migração](backend/alembic/versions/b712ad507ed3_add_provision_registry.py)
acrescenta metadados do diploma e do emitente, bem como quatro tabelas para
disposições, relações, competências e configurações publicadas. Para aplicar
a revisão, siga o passo 4 da configuração. A reversão elimina os novos dados.

### Revisão e publicação pela API

As rotas abaixo usam o prefixo `/api/v1/evidence`. O gestor de conteúdos
(`knowledge_manager`) precisa de `documents.manage` para os passos 1 a 4.
A instituição é obtida da sessão. Os ecrãs de revisão estão previstos para
a Fase 6. O [guião de conferência](docs/provision-review.md) inclui exemplos
de pedidos e uma lista de verificações por documento.

1. **Identificar a fonte.** Depois de processar uma versão do documento,
   registe o diploma, o emitente e a prova de autoridade com
   `PUT /documents/{document_id}/instrument`.
2. **Pedir propostas.** Use `GET /versions/{version_id}/proposals`.
   A estratégia `provision_v1` pode reunir um artigo que atravessa páginas
   e separar entradas de calendário por grupo. A consulta não grava dados.
3. **Rever e confirmar.** Registe a disposição com
   `POST /versions/{version_id}/provisions` ou corrija-a com
   `PUT /versions/{version_id}/provisions/{provision_id}`. Confira o texto,
   as páginas e as datas. A confirmação explícita regista o autor e o instante.
   Mesmo um rascunho protege a fonte contra eliminação e reprocessamento.
4. **Publicar.** Envie a seleção confirmada para `POST /configurations`.
   Cada versão imutável reúne disposições, relações, competências, ordem dos
   factos relevantes e limite de alternativas, inicialmente três. A inclusão
   de um rascunho impede a publicação.
5. **Avaliar.** Qualquer utilizador autenticado pode consultar
   `POST /configurations/{number}/evaluate` dentro das suas permissões.
   Indique a data, os factos e as intervenções. Se a configuração abranger
   vários assuntos, selecione as disposições da mesma questão em `provision_ids`.

A avaliação explica a **vigência**, a **precedência** entre fontes e a
**competência** de cada serviço. Por exemplo, um aviso pode continuar a
comprovar qual era o prazo de matrícula depois de o prazo terminar.
A mera indicação de um contacto não comprova competência para resolver
uma divergência.

A consulta verifica as permissões guardadas na publicação e as atuais,
inclusive para fontes indiretas. Uma revogação limita o acesso às versões
anteriores. Consulte as [regras de acesso](docs/institutional-access.md)
e o [contrato da API](docs/document-core.md).

### Pesquisa e acesso público

`POST /evidence/search` pesquisa a última configuração publicada e devolve cada
disposição inteira, com a vigência e o motivo. Uma norma substituída vem com a
substituta, se o requerente a puder ver. As configurações da Fase 1 têm de ser
[publicadas de novo](docs/provision-review.md#publicar-de-novo-uma-configuração-anterior).

A consulta sem conta usa `/api/v1/public` e está desativada por omissão. Para a
ativar, defina `PUBLIC_INSTITUTION_ID` e marque com `is_public` os documentos a
disponibilizar. O chat continua a usar a pesquisa anterior.

### Próximas fases

| Fase | Trabalho previsto |
| --- | --- |
| 3 · Diagnóstico | Avaliar contexto, ambiguidade, conflitos e suficiência das fontes por afirmação. |
| 4 · Política e executores | Aplicar as regras de decisão e comparar a execução por regras e por modelo de linguagem. |
| 5 · Respostas e registo | Unificar `/ask` e `/decide`, controlar a divulgação e registar os fundamentos da resposta. |
| 6 · Interfaces e perfis | Criar ecrãs de manutenção e integrar dados simulados do estudante com autorização. |
| 7 · Avaliação | Preparar os sistemas de comparação, os casos e as métricas de E1–E5. |
| 8 · Verificação | Verificar o sistema completo e fixar a configuração experimental. |

O [estado atual](docs/ai/02-current-state.md) acompanha a evolução do projeto.

## Processamento de documentos e pesquisa em uso

Consulte [`docs/database.md`](docs/database.md) para conhecer o histórico de
migrações e as regras atuais de segurança institucional. `institutions`,
`users`, `auth`, `conversations`/`messages` e o núcleo documental possuem APIs
completas. O núcleo documental (`/api/v1/documents`, exclusivo do papel
`knowledge_manager`) cobre documentos lógicos com uploads de arquivos versionados
(PDF, TXT e Markdown), armazenamento local, deteção de duplicados e extração
síncrona de texto — consulte
[`docs/document-core.md`](docs/document-core.md).

PDFs digitalizados são suportados por OCR local e offline (Tesseract). Cada
página é analisada separadamente; o texto nativo é usado sempre que for
suficiente e o OCR é executado apenas nas páginas que dele necessitam. A
deteção abrange imagens diretas, imagens em Form XObjects, imagens inline e
desenhos vetoriais. Uma pré-visualização independente a 72 DPI, com limite de
pixels, distingue páginas visuais de páginas aproximadamente vazias quando o
texto nativo é insuficiente ou a inspeção estrutural é inconclusiva. A ordem
das páginas e o separador `\f` são preservados. A reconstrução de linhas do
OCR usa a geometria das palavras (sobreposição vertical, centros, alturas e
posição horizontal), em vez da ordem de blocos do Tesseract. Gaps horizontais
adaptativos preservam colunas observáveis com `" | "` e uma heurística
conservadora pode associar a continuação visual de uma célula multilinha. Não
há correção ortográfica, validação de datas ou interpretação semântica.

Os metadados de extração (`extraction_method` com native/ocr/mixed,
`extraction_quality` com high/medium/low, `extraction_warning` e
`extraction_details` por página) são persistidos e expostos apenas para
leitura; versões históricas mantêm esses campos como NULL. O Tesseract é
opcional: a aplicação inicia e processa documentos nativos sem ele. Apenas os
documentos que exigem OCR falham, com um erro curto e controlado, e podem ser
reprocessados posteriormente. A configuração de idiomas, DPI, timeout e
limites de páginas/pixels está em `.env.example`; os detalhes encontram-se em
[`docs/document-core.md`](docs/document-core.md).

Após uma extração bem-sucedida, o texto de cada versão é dividido em segmentos
internos e determinísticos (tabela `document_chunks`). `PAGE_SEPARATOR = "\f"`
é uma fronteira obrigatória: nenhum chunk atravessa páginas e os offsets
continuam globais sobre `extracted_text`. Títulos, parágrafos, linhas de tabela
e listas são unidades estruturais; uma `table_row` que caiba no limite permanece
inteira e separada das outras linhas. Apenas uma unidade individual demasiado
grande usa o fallback por caracteres, com overlap restrito a essa unidade.

Além dos offsets, normalização e SHA-256, chunks novos guardam `page_number`,
`section_title`, `structure_type` e `chunking_strategy` (`structured_v1` ou
`character_fallback_v1`). As colunas são anuláveis e não houve backfill:
chunks históricos continuam válidos com `NULL`. Uma versão só é marcada como
`processed` depois da substituição atómica dos chunks. A segmentação recebe
apenas texto/estruturas internas e não depende da rota, `UploadFile`, filename,
URL, instituição ou armazenamento local, mantendo compatibilidade com uma
futura fonte documental por API.

Os segmentos são uma estrutura interna sem endpoint público e preparam o
sistema para experiências de recuperação. Depois de um segmento ser citado
por uma resposta persistida, a respetiva linha não pode ser atualizada nem
eliminada. O reprocessamento e a reconstrução recusam a versão citada; o novo
conteúdo deve ser enviado como uma nova versão, enquanto os metadados
históricos da citação permanecem no respetivo snapshot.

A pesquisa lexical está disponível em
`POST /api/v1/retrieval/search`. Utilizadores autenticados recuperam evidências
classificadas da versão processada mais recente dos documentos elegíveis da
própria instituição. O PostgreSQL mantém um `TSVECTOR` gerado e um índice GIN;
`PostgresLexicalRetriever` usa `websearch_to_tsquery` parametrizado e
`ts_rank_cd` por trás de um contrato neutro `Retriever`.

O Momento 4 reforça a recuperação sem sair do lexical, determinístico e local.
A configuração Full-Text Search passa a ser **por idioma** (`portuguese`/
`english`/`simple`, por allowlist), melhorando a recuperação por stemming. O
retriever executa **todas** as variantes da consulta (exact, reduced_and,
canonical_relaxed_and, reduced_or) dentro de um **orçamento global de
candidatos repartido por quotas antes das consultas**, e separa explicitamente
duas fases:

- **elegibilidade** — decide o que é evidência, só a partir do conteúdo. Uma
  consulta multi-termo exige uma condição forte (frase exata, estratégia
  conjuntiva, relaxação canónica com o ordinal/intervalo correspondido, ou
  `max(2, ceil(nº termos × 0.5))` termos cobertos). **Título e secção nunca
  criam elegibilidade**; cobertura zero nunca é evidência; uma correspondência
  de 1 termo numa pergunta de 3 devolve vazio;
- **ranking** — ordena apenas os elegíveis por cobertura, frase exata,
  proximidade, ordem, título/secção, estrutura (`table_row`) e comprimento, com
  o `ts_rank_cd` como sinal apenas auxiliar.

Ordinais padrão (`1.ª`/`primeira` ⇒ o mesmo) e intervalos numéricos explícitos
(`01a12`/`01-12`/`1 a 12` ⇒ `rng:1-12`, uma unidade posicional) são canonizados;
uma pergunta com ordinal **nunca** é expandida para o cardinal (`primeira` não
recupera “Sala 1”). O OCR não é corrigido nem adivinhado. O limiar mínimo
(`RETRIEVAL_MIN_RELEVANCE_SCORE`) aplica-se **depois** da elegibilidade, a todos
os candidatos elegíveis. O `score` de `Evidence` é a relevância lexical composta
em `[0, 1]` — não uma probabilidade. Operadores explícitos (aspas, `OR`,
`-termo`) preservam a intenção; todos os filtros institucionais aplicam-se a
todas as variantes. Sem embeddings, sem pesquisa semântica e sem LLM no
retrieval — consulte [`docs/database.md`](docs/database.md).

O endpoint de recuperação devolve apenas evidências. O texto processado
existente pode ser reconstruído de forma idempotente com
`python -m scripts.rebuild_document_chunks`, opcionalmente filtrado por
`--institution-id` ou `--document-id`; versões citadas são ignoradas e
informadas separadamente. O resumo inclui versões processadas/estruturadas,
chunks gerados, `table_row`, fragments de fallback, versões citadas ignoradas e
falhas. O rebuild usa somente `extracted_text` persistido: não reabre PDFs, não
executa OCR e não usa rede.

A API disponibiliza respostas fundamentadas experimentais em
`POST /api/v1/answering/ask` — consulte
[`docs/answering.md`](docs/answering.md). As evidências recuperadas são
convertidas num payload JSON limitado (IDs E1/E2 estáveis) sob um prompt de
sistema estático. Os dados institucionais continuam não confiáveis e não podem
alterar a estrutura JSON criada pela aplicação. Um adaptador de fornecedor
gera uma resposta curta limitada a esse contexto, e um validador determinístico
rejeita respostas vazias, extensas demais ou com IDs de evidência desconhecidos.

Sem evidências, o endpoint devolve `insufficient_evidence` com uma mensagem
fixa por idioma e nunca contacta o fornecedor. O SDK da OpenAI está isolado em
`app/answering/providers/openai.py` por trás do contrato neutro
`AnswerGenerator`. A aplicação inicia sem `OPENAI_API_KEY`; o endpoint devolve
503 apenas quando a geração é realmente necessária. Os logs de erro do
fornecedor contêm somente metadados controlados, o cliente do SDK desativa
explicitamente as novas tentativas e os testes são executados sem rede nem
credenciais.

Para guardar a resposta na conversa, use
`POST /api/v1/conversations/{conversation_id}/ask`. Ele reutiliza o mesmo
pipeline neutro em relação ao fornecedor e, em seguida, revalida e bloqueia a
instituição ativa, o utilizador e papel atuais, a conversa e as linhas citadas
da base de dados. O checksum do segmento no momento da recuperação é comparado
com o conteúdo bloqueado antes de a mensagem do utilizador, a resposta do
assistente (`reply_to_message_id`) e os snapshots das fontes serem confirmados
atomicamente. `insufficient_evidence` persiste as duas mensagens de fallback
sem fontes. O histórico devolve fontes ordenadas sem consultas N+1, e alterações
posteriores nos metadados dos documentos não reescrevem citações antigas.

### Gestão de documentos e conversas

A interface permite gerir o ciclo de vida dos documentos e os títulos das conversas. Os gestores documentais podem editar metadados dos documentos (o
idioma é bloqueado quando existem versões), criar documentos com Guardar,
Guardar e Novo ou Cancelar (fonte oficial ativa por omissão) e eliminar
permanentemente um documento **sem citações nem disposições registadas** — incluindo segmentos, versões e
arquivos — mediante um diálogo de confirmação acessível.

Um documento citado por respostas persistidas devolve 409 e só pode ser
desativado, preservando o histórico auditável. Upload e eliminação partilham um
bloqueio consultivo por documento para que condições de corrida não deixem
arquivos órfãos. A limpeza de arquivos é enfileirada como linhas duráveis em
`storage_cleanup_tasks` na mesma transação da eliminação, depois processada e
reconciliada com `FOR UPDATE SKIP LOCKED` — armazenamento local síncrono, não
uma transação distribuída. As conversas são criadas sem solicitar um título: o
backend deriva-o localmente, sem LLM, a partir da primeira pergunta persistida
e na mesma transação do turno. Os utilizadores podem renomear conversas,
inclusive as fechadas ou arquivadas, que permanecem finais; as listagens são
ordenadas pela atividade mais recente (`updated_at`).

A geração é experimental e pode produzir erros. A pesquisa lexical descrita
acima é o fluxo por omissão. As experiências com embeddings e pesquisa
híbrida são independentes desse fluxo. A publicação de uma configuração de
disposições ainda não altera as respostas de `/ask` ou `/decide`.
Perguntas concorrentes são ordenadas pelo momento do commit.
