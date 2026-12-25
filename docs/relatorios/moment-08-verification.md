# Momento 8 — Verificação da pesquisa por disposição e do acesso

## Identificação

| Campo | Valor |
| --- | --- |
| Origem | [Momento 8](../ai/moments/moment-08.md) · Fase 2 |
| Repositório | `FredericoXX/Projeto-Final` |
| Ramo | `feat/moment-08-phase-2`, local |
| Data local | 24-12-2026, Cabo Verde (UTC−01:00) |
| Commit de referência | `3658171ad122b9f1603fa73c10276bf37a3df9a5` (merge do Pull Request #71) |
| Estado testado | Alterações locais sem commit sobre a referência |
| Controlos | [Backend, migração e documentação](../ai/03-quality-gates.md) |

**Código testado.** O SHA-256 agregado dos 31 ficheiros novos ou alterados em
`backend/` identifica cada estado:

| Estado | SHA-256 agregado de `backend/` |
| --- | --- |
| Implementação inicial, a que se refere a secção «Baseline e validação completa» | `f8b60b2b699cd473c164c838e4221cba86e71d771a170eac86254fcfd389b7c7` |
| Primeiras correções, lido na segunda revisão | `10e1023d26477a30d99be467bf0984f05b5bea3c6cf147d7bf15a55e873c6ca4` |
| Correções de R1 e R2, analisado na revisão final | `eb398af4c9761c8573c4f0bd6898630b0d9cb6956912ed4f16e823f9d058e412` |
| **Correção de I1, submetido à última bateria** | `4d2e1bdcce2dbe02c64e7c9d7da596b78a1a464e2006a3aee546db8b6848391b` |

**Entrega documental.** Este relatório foi atualizado depois dos testes, sem mudar o
código. O SHA-256 dos 41 ficheiros, que inclui o próprio relatório, está no manifesto
entregue à parte.

Para o reproduzir, ordenar os caminhos relativos à raiz pelo valor dos caracteres,
juntar «caminho, espaço, SHA-256 dos bytes» por linha, separar por LF sem quebra
final e calcular o SHA-256 em UTF-8. A conversão dos fins de linha altera o valor.

## Veredicto

| Nível | Resultado |
| --- | --- |
| Controlos técnicos | Aprovados em Linux: 2 852 testes recolhidos e aprovados, 0 falhados e 0 ignorados. Na revisão independente em Windows: 2 851 aprovados, 1 falhado e 0 ignorados. A falha é [intermitente](#falha-intermitente-em-windows), afeta carregamentos simultâneos em Windows e também ocorre na `main` |
| Contrato funcional | Conforme com as decisões do investigador sobre R1 e R2, nos casos verificados. [I1](#correção-de-i1) foi corrigido e a correção foi confirmada por revisão independente. D1 e D2 são questões obrigatórias do Momento 9 |
| Integração | Não autorizada |

Dos 2 852 testes, 118 são desta fase. Nenhum teste anterior à Fase 2 foi alterado ou
removido.

Estes resultados são testes técnicos com dados fictícios. Não incluem a
conferência dos sete documentos reais nem resultados de E1–E5, que continuam
pendentes.

## Estado inicial

| Item | Valor |
| --- | --- |
| `BASE_SHA` | `3658171ad122b9f1603fa73c10276bf37a3df9a5`, contido em `origin/main` depois de `git fetch` |
| Árvore antes de começar | Limpa |
| Revisão Alembic | `b712ad507ed3` |

## Baseline e validação completa

A referência correu numa cópia exportada do commit, em bases separadas. O estado
final correu na pasta do ramo, com o mesmo comando e a mesma ordem.

| Controlo | Referência `3658171` | Fase 2 |
| --- | --- | --- |
| `docker compose config --quiet` | Não repetido | Passou |
| `python -m pip check` | Passou | Passou |
| Importação de `app.main:app` | Passou | Passou |
| `ruff check .` | Não repetido | Passou |
| `mypy app tests scripts` | Não repetido | 338 ficheiros sem erros |
| `alembic upgrade head`, `current` e `heads` | `b712ad507ed3` é a base da revisão nova | Passaram, `c936e1f0a7b4` única |
| `alembic check` | Não repetido | Sem operações novas, também depois de descer e voltar a subir |
| `python -m pytest -q` | 2 733 aprovados e 1 falha em 1 314,65 s, 1 aviso | 2 760 aprovados e 0 falhas em 937,17 s, 1 aviso |

**Falha na referência.** `test_commit_sha_is_read_from_git_when_omitted` lê o SHA
com o Git e a cópia exportada não tem repositório. O mesmo teste passa na pasta do
ramo. Não indica um defeito da referência.

**Aviso.** `StarletteDeprecationWarning` sobre `httpx`, já registado na Fase 0.

## Problema reproduzido

- **Substituta restrita.** Um ensaio em memória com as regras da Fase 1 mostrou a
  norma antiga como `not_in_effect` para o funcionário e `applicable` para o
  estudante.
- **Público como conta sem papel, datas do documento e UTC.** Confirmados por
  leitura do código.

## Correções após as revisões independentes

### Percurso

1. **Primeira revisão, 24-12-2026.** Encontrou R1 a R6. O investigador autorizou
   corrigir R1, R2, R3, R5 e R6 e manter R4 como limitação.
2. **Primeiras correções.** Para R2, acrescentaram um quinto estado de competência,
   `unverified`. **Esse estado não estava aprovado** e a mudança de contrato não foi
   assinalada como tal.
3. **Segunda revisão, 24-12-2026.** Confirmou R3, R5 e R6. Mostrou que R2 alargava o
   contrato e que R1 ignorava o âmbito e a vigência da fonte restrita.
4. **Decisões do investigador.** Opção C para R2 e R1 com condições.
   Ver o [Momento 8](../ai/moments/moment-08.md#decisões-após-as-revisões-independentes).

### Estado final

| N.º | Problema | Correção |
| --- | --- | --- |
| R1 | Uma alteração, ou uma remissão com prevalência, de acesso restrito deixava a norma afetada como `applicable`. A primeira correção marcava-a como `unverified` mesmo quando a alteração era alheia ao pedido. | A norma só passa a `unverified` se a alteração puder aplicar-se ao pedido. |
| R2 | Com a prova de um de dois serviços restrita, o outro era apresentado como único competente. | `not_documented`, com os quatro estados aprovados. O quinto foi removido. |
| R3 | Pedir uma fonte inativa registava uma recusa de autorização. | Só se regista a recusa de fontes ativas. A resposta `404` mantém-se. |
| R5 | `alembic/env.py` desativava os loggers da aplicação. | `disable_existing_loggers=False`. |
| R6 | Faltava um teste de revogação concorrente. | Teste com uma revogação por confirmar, para conta e público. |

**Contrato funcional.** As correções preservaram as tabelas, as rotas, os campos das
respostas e o conjunto de valores admissíveis no contrato da implementação inicial da
Fase 2. O ficheiro `app/schemas/evidence.py` voltou a ser igual ao dessa implementação,
eliminando o quinto estado de competência introduzido durante a primeira correção de R2.
Alterou-se o comportamento de `evaluate` e, em R1, da pesquisa por disposição, nos casos
descritos e aprovados pelo investigador.

**Motivo de R2.** A resposta é igual, em todos os campos, à de uma ausência total de
prova: `missing_proof`, com todos os tipos de intervenção em falta e sem provas. Outro
motivo, ou a presença da prova visível, permitiria distinguir as causas. O custo é que a
prova visível deixa de aparecer nesse resultado, o que o investigador aceitou. A omissão
limita-se a `evaluate`. Num ensaio, o gestor recebeu a prova omitida ao consultar a
versão publicada, em `GET /evidence/configurations/{n}`. O estudante e o funcionário
recebem `403` nessa consulta.
A permissão de gestão, definida na Fase 1, dá acesso a todas as provas da própria
instituição, incluindo as reservadas a outros papéis.

**Mudança face à Fase 1.** Uma segunda prova visível, por verificar e relevante impede
afirmar um serviço único. Na Fase 1 era ignorada. O investigador aprovou a mudança.
Nenhum teste da Fase 1 a contradiz.

**Condições de R1.** Os critérios estão no [núcleo documental](../document-core.md).
Uma alteração sem data, ou com a relação por verificar, passou a contar, porque não há
informação para a afastar. O investigador aprovou este tratamento.

**Substituições.** O investigador decidiu manter a regra da Fase 1 para `replaces`. Uma
substituição documentada e em efeito retira a disposição anterior de vigor, seja qual for
o âmbito da substituta. Num ensaio com a substituta restrita e fora do âmbito do pedido,
o funcionário recebeu `not_in_effect` e o estudante `unverified`. `replaces` representa
uma substituição integral. Uma mudança parcial regista-se como `amends`.

### Testes desta intervenção

A segunda revisão analisou 2 771 testes. Acrescentaram-se 57 casos.

| Teste | Casos novos | Objetivo | Ponto |
| --- | --- | --- | --- |
| `test_restricted_change_only_counts_when_it_may_apply` | 32 | Âmbito, factos em falta, vigência, prova por verificar e autoridade, para `amends` e `refers_to` | R1 |
| `test_effect_date_and_proof` | 2 | `amends` sem data ou com a relação por verificar | R1 |
| `test_reference_without_demonstrated_effect_is_ignored` | 1 | Remissão sem prova ou sem prevalência | R1 |
| `test_restricted_change_outside_the_request_keeps_the_rule_applicable` | 2 | Pela API, na pesquisa e em `evaluate`, com estudante e funcionário | R1 |
| `test_irrelevant_proof_does_not_invalidate_a_single_service` | 20 | Dez provas irrelevantes, restritas ou visíveis por verificar | R2 |

Dois testes desta fase mudaram de expectativa, porque esperavam o quinto estado:
`test_restricted_proof_prevents_a_false_single_service` e
`test_competence_is_only_affirmed_when_missing_evidence_cannot_change_it`. Passaram a
exigir `not_documented` e uma resposta igual à de ausência de prova. Na primeira
correção, o caso `amends` de `test_effect_date_and_proof`, também desta fase, tinha
passado de `applicable` a `unverified`.

**Sensibilidade.** Contra as regras anteriores a esta intervenção, 18 destes testes
falham. Os restantes confirmam comportamentos que já estavam corretos.

### Resultados antes da revisão final

Referem-se ao agregado `eb398af4…e412`. Os da última bateria estão em
[Correção de I1](#correção-de-i1).

| Controlo | Resultado |
| --- | --- |
| Bateria de backend | 2 828 recolhidos, 2 828 aprovados, 0 falhados, 0 ignorados, 1 aviso por grupo |
| `docker compose config --quiet`, `pip check` e importação da aplicação | Passaram |
| `ruff check .` e `mypy app tests scripts` | Sem erros, 338 ficheiros |
| `alembic upgrade head`, `downgrade -1`, `upgrade head`, `current`, `heads` e `check` | Passaram, `c936e1f0a7b4` única, sem diferenças |
| Testes de não divulgação antes e depois das migrações (R5) | 50 aprovados em cada ordem |
| Quatro migrações seguidas (R5) | Um só handler. A mensagem de ensaio saiu uma vez |
| Fontes inativas (R3) e revogação concorrente, conta e público (R6) | Aprovados na bateria |

A bateria correu em 25-12-2026 (UTC), em Linux, com Python 3.12, PostgreSQL 17 com
pgvector e Tesseract, em quatro grupos paralelos, cada um com a sua base. Usou um clone
Git de `3658171` com os ficheiros da fase.

**Contagem da segunda revisão.** Os 2 771 testes são os mesmos nas duas execuções. Na
das primeiras correções, 2 770 foram aprovados e um foi ignorado, por falta do
Tesseract. A segunda revisão relata os 2 771 aprovados, porque tinha o Tesseract. Relata
também duas falhas iniciais, por faltar a base principal no seu ambiente, resolvidas ao
criá-la.

### Revisão final independente

Realizada em 24-12-2026 (Cabo Verde), só em leitura, sobre o agregado
`30a0bd2aeeff0b374511f7de82e9d4c46bdf41ea1304f02ac782988b6c2a0f74` dos 41 ficheiros.
Relata os 2 828 testes aprovados em Windows e confirma R1, R3, R5 e R6. Quanto a R2,
encontrou uma exceção.

**I1 · Falso serviço único.** `evaluate` apresentava um serviço como único quando a prova
do segundo era uma lei ou um regulamento sem data de início, afetada por uma alteração ou
substituição cujo documento foi desativado. Na Fase 1, o resultado era
`documented_several_services`.

### Correção de I1

Autorizada pelo investigador em 24-12-2026 (Cabo Verde).

**Causa.** Uma prova sem data de início mantém o motivo `unknown_start`, mesmo quando uma
relação não visível a afeta. A regra só tratava como duvidoso o motivo `unverified_evidence`
e ignorava a prova por completo.

**Alteração.** Uma condição em `_support`, no ficheiro `app/services/evidence_rules.py`. A
prova passa a contar como duvidosa e impede afirmar um serviço único. O resultado é
`not_documented`, com `missing_proof` e sem provas, igual em todos os campos à ausência de
prova. Os quatro estados, os esquemas e as rotas não mudaram.

| Teste novo | Casos | Objetivo |
| --- | --- | --- |
| `test_undated_proof_under_a_withheld_change_prevents_a_single_service` | 16 | `amends` e `replaces`, fonte inativa e fonte ativa restrita, lei e regulamento, prova verificada e por verificar |
| `test_change_unrelated_to_the_request_keeps_an_undated_proof` | 4 | Uma mudança futura, fora do âmbito, caducada ou sem efeito não retira a prova |
| `test_undated_proof_outside_the_request_keeps_the_single_service` | 2 | Uma prova sobre outra matéria ou fase não impede o serviço único |
| `test_inactive_change_to_an_undated_proof_prevents_a_false_single_service` | 2 | Pela API, com fonte inativa, para gestor, funcionário e estudante. A resposta é igual à de ausência de prova e não contém o identificador nem o texto da fonte |

Contra as regras anteriores, 14 destes 24 testes falham. Os outros dez confirmam
comportamentos que já estavam corretos. Nenhum teste existente foi alterado.

**Efeito nos restantes casos.** As regras anteriores e as novas foram comparadas em 12 960
combinações de datas, estados, relações, âmbitos e factos. Mudaram 54, todas com uma prova
sem data de início e uma relação não visível, e todas de `documented_one_service` para
`not_documented`. Nas restantes, a resposta completa é igual.

**Efeito numa substituição restrita e ativa.** Em 9 das 54 combinações, a fonte não está
inativa: é uma substituta que o requerente não pode ver. Quem a vê recebe corretamente um
serviço único. Quem não a vê recebia também esse resultado e passa a receber
`not_documented`. A prova com data de início já tinha este tratamento desde a correção de R2.

| Controlo | Resultado no estado final |
| --- | --- |
| Bateria de backend | 2 852 recolhidos, 2 852 aprovados, 0 falhados, 0 ignorados |
| `docker compose config --quiet`, `pip check` e importação da aplicação | Passaram |
| `ruff check .` e `mypy app tests scripts` | Sem erros, 338 ficheiros |
| `alembic upgrade head`, `downgrade -1`, `upgrade head`, `current`, `heads` e `check` | Passaram, `c936e1f0a7b4` única, sem diferenças |

O ambiente é o da bateria anterior.

**D1 e D2.** Ficam registados como
[questões obrigatórias do Momento 9](../ai/moments/moment-08.md#questões-obrigatórias-d1-e-d2),
com critérios de aceitação. A frase do [núcleo documental](../document-core.md) sobre o
serviço único foi corrigida, porque não indicava os casos de D2.

### Revisão independente das diferenças

Realizada em 25-12-2026 (UTC), só em leitura, sobre o agregado
`cad11f39dcda4109483b4053a0368244c46d22cdfa623332e4bc61056f78f6e4` dos 41 ficheiros.
Confirmou pela API que I1 deixou de ocorrer. Numa comparação própria de 13 888 combinações,
não encontrou pluralidades da Fase 1 apresentadas como serviço único, nem respostas não
neutras ou com o identificador de uma fonte não visível. A descrição da API é igual à do
estado anterior. Depois dessa revisão só mudaram documentos.

### Falha intermitente em Windows

A revisão executou a bateria em Windows: 2 852 recolhidos, 2 851 aprovados, 1 falhado e 0
ignorados. Falhou `test_concurrent_uploads_get_distinct_sequential_version_numbers`,
anterior à Fase 2, que faz dois carregamentos simultâneos para o mesmo documento.

- **Causa relatada.** Em Windows, o caminho do ficheiro temporário é por vezes devolvido com
  o prefixo `\\?\`. A verificação em `app/storage/local.py` conclui, por engano, que o
  caminho sai da pasta de armazenamento.
- **Origem.** O ficheiro é igual ao da `main`. Em 60 repetições de cada versão, a falha
  ocorreu 8 vezes na `main` e 9 na versão atual.
- **Efeito.** Um carregamento legítimo pode ser recusado. Não abre acesso indevido.

Não foi corrigida nesta fase. A correção exige autorização e um trabalho próprio.

### Ensaios de divulgação indireta

Dados fictícios e uma conta de estudante. Nenhuma resposta continha a fonte restrita.

| O que variou | Resultado observado |
| --- | --- |
| Factos: `phase` 3, `phase` 1 e sem facto | `applicable`, `unverified`, `unverified` |
| Data: véspera e dia de efeito | `applicable`, `unverified` |
| Versão: 1 e 2, para a mesma data | `applicable`, `unverified` |
| Competência, com `phase` 3 e `phase` 1 | `documented_one_service`, `not_documented` |
| Competência, juntando um segundo tipo de intervenção | A resposta passa a mostrar a prova visível do primeiro tipo |

A existência de algo não visível pode ser deduzida por comparação. O investigador
aceitou este risco só para o protótipo. O seu tratamento é
[condição anterior à disponibilização pública](../institutional-access.md#divulgação-indireta).

## Alterações

Caminhos relativos a `backend/`, salvo indicação.

| Ficheiros | Motivo |
| --- | --- |
| `alembic/versions/c936e1f0a7b4_…py`, `alembic/env.py`, `app/models/{document,evidence,institution,public_access}.py` | Marca pública, fragmentos, fuso, sessões e recusas |
| `app/services/access_context.py`, `app/services/public_session_service.py`, `app/api/routes/public.py`, `app/schemas/public.py`, `app/core/config.py`, `app/main.py` | Acesso público, separado do acesso com conta |
| `app/retrieval/provisions.py`, `app/services/provision_search_service.py`, `app/schemas/evidence.py`, `app/api/routes/evidence.py` | Pesquisa por disposição |
| `app/services/evidence_service.py`, `app/services/evidence_rules.py` | Fragmentos na publicação, autorização partilhada, substituta restrita e registo da recusa |
| `app/schemas/document.py`, `app/services/document_service.py`, `app/schemas/institution.py`, `app/services/institution_service.py`, `app/core/timezone.py` | Gestão da marca pública e do fuso |
| `tests/evidence_support.py` e quatro ficheiros de testes novos | Critérios de aceitação |
| Documentação, `README.md` e `.env.example` | [Constituição §1](../ai/01-project-constitution.md), esquema, permissões, contrato, guião e estado |

**Alterações não previstas na lista do plano.** São pequenas e não mudam o âmbito.

- `app/retrieval/lexical.py` e `app/models/document_chunk.py`: as expressões de
  pesquisa passaram a poder ler também os fragmentos. Evita uma segunda cópia do
  método. Os valores por omissão mantêm a pesquisa anterior.
- `app/models/institution.py`, `app/schemas/institution.py` e
  `app/services/institution_service.py`: exigidos pelo fuso horário da decisão 5.
- `requirements.txt`: `tzdata==2026.2`. Já era instalado em Windows com o `psycopg`.
  Fica explícito para que os fusos existam em qualquer servidor.
- Nomes finais: `models/public_access.py` reúne as sessões e as recusas.

Nenhum teste anterior à Fase 2 foi alterado ou removido.

## Decisões e fundamentos

| Decisão | Concretização | Fundamento |
| --- | --- | --- |
| 1 · Acesso público | `PUBLIC_INSTITUTION_ID` com o UUID | O código da instituição pode mudar e ser atribuído a outra. O UUID não. |
| 2 · Fragmentos | Criados na transação da publicação. `503` se a última configuração não os tiver | Distingue falta de índice de falta de evidência. Não recua para uma versão antiga. |
| 3 · Motivo neutro | `unverified_evidence`, com `evidence_status` coerente | Um motivo novo, ou um texto «verified» com este motivo, revelaria a restrição. |
| 4 · POL-00 | Autorização antes da pesquisa. `access_refusals` sem identificador do recurso | Há recusa efetiva quando a conta indica uma disposição existente que não pode ver. |
| 5 · Data | Fuso por instituição. O público não escolhe a data | Reduz a possibilidade de comparar datas para detetar uma restrição. |

## Testes focados

| Critério | Verificação |
| --- | --- |
| 1 e 6 · Papel, instituição e marcadores | `test_same_question_depends_on_the_role_and_never_crosses_institutions` confirma também que só as disposições autorizadas chegam ao índice |
| 2 e 8 · Público e revogação | `test_public_sees_only_what_is_marked_public`, `test_marking_a_document_public_requires_a_new_publication`, `test_revocation_applies_at_once_to_published_versions` |
| 3 · Fronteiras de vigência | `test_validity_is_reported_at_each_boundary_and_never_excludes` |
| 4 · Substitutas | `test_visible_successors_are_added_in_chain` |
| 4 · Substituta restrita | `test_restricted_replacement_is_neutral`, na pesquisa e em `evaluate`: véspera, dia de efeito e revogação posterior. Compara a resposta com a de uma norma com prova por verificar. `test_withheld_replacement_rules.py` cobre as regras |
| 5 · Artigo dividido | `test_long_article_is_returned_once_and_whole` |
| 7 · Sessões | `test_invalid_sessions_share_one_refusal`, `test_public_access_is_off_without_a_valid_institution` |
| 9 · Fluxos anteriores | Bateria anterior sem alterações |
| 10 · Migração | `test_search_round_trip` |
| 11 · Sem fragmentos | `test_configuration_without_fragments_is_reported_until_republished` executa o procedimento do guião |
| 12 · Meia-noite local | `test_local_midnight_changes_the_reference_date`, `test_search_uses_the_timezone_of_the_institution`: às 00:59 UTC ainda é a véspera em `Atlantic/Cape_Verde`, à 01:00 UTC muda o dia e a vigência |
| Decisão 4 · Recusa | `test_only_an_effective_refusal_is_recorded_without_the_resource` |

**Sensibilidade dos testes.** Antes das correções, em cópias temporárias, retiraram-se oito proteções,
uma de cada vez: relações vedadas em `evaluate` e na pesquisa, estado coerente,
marca pública atual e publicada, instituição e prazo da sessão, e fuso. Em todos os
casos, pelo menos um teste falhou.

## Requisitos

| Requisito | Nesta fase | Por concluir |
| --- | --- | --- |
| REQ-02 | Disposição inteira, com proveniência, vigência e motivo | Precedência entre resultados, Fase 3 |
| REQ-07 | Dados para ligar cada afirmação à disposição, versão, data e âmbito | Composição e apresentação, Fases 5 e 6 |
| REQ-10 | Âmbito público e controlo de divulgação na pesquisa e na avaliação | Fases 4, 5, 6 e 8 |

O REQ-07 foi acrescentado depois de comparar o plano com a matriz da Fase 0. A
correspondência com o capítulo 5 está no [Momento 8](../ai/moments/moment-08.md#correspondência-com-o-capítulo-5).

## Achados

| Observação | Estado |
| --- | --- |
| Reverter a migração deixaria ilegíveis as configurações publicadas na Fase 2, porque o contrato anterior recusa `is_public`. | Resolvido. A reversão retira a chave e o teste confirma o conteúdo restante. |
| Uma norma substituída de forma restrita e sem data de início ainda podia provar competência, pela exceção da Fase 1. | Resolvido nas regras, com teste. |
| `alembic/env.py` desativa os loggers da aplicação. Depois de um teste de migração, procurar um marcador nos logs passava sempre. | Resolvido em `alembic/env.py` (R5). |
| Pela mesma causa, `test_provider_error_is_converted_and_never_leaks_secret` falha se correr depois de uma migração. | Preexistente na referência. Resolvido por R5. |

## Limitações remanescentes

- **Comparação de datas.** Uma conta que consulte várias datas vê a norma passar de
  `applicable` a `unverified` na data de efeito. Nenhuma resposta indica a causa,
  mas a mudança é observável. O mesmo acontece ao público se guardar respostas de
  dias diferentes.
- **Comparação de versões.** Avaliar versões diferentes para a mesma data também
  pode mostrar essa mudança.
- **Artigos muito longos.** Os seus fragmentos podem esgotar os 100 candidatos e
  ocultar outras disposições. Num ensaio fictício com quatro disposições, foram
  encontradas todas com um artigo de 400 linhas e só uma com um de 600.
- **D1.** `evaluate` pode afirmar vários serviços quando uma prova restrita mostra que um
  só cobre todas as intervenções.
- **D2.** Uma entrada do catálogo por verificar, ou uma prova que depende de um facto não
  indicado, não impede afirmar um serviço único. D1 e D2 são
  [questões obrigatórias do Momento 9](../ai/moments/moment-08.md#questões-obrigatórias-d1-e-d2).
- **Competência e POL-00.** `not_documented` não distingue prova restrita, por
  verificar e inexistente. É uma
  [dependência obrigatória do Momento 9](../ai/moments/moment-08.md#dependência-obrigatória-do-momento-9),
  na Fase 3, que inclui o contrato com a futura política. A aplicação de POL-00 pertence
  à Fase 4.
- **Carregamentos simultâneos em Windows.** Podem falhar de forma
  [intermitente](#falha-intermitente-em-windows). O problema já existe na `main`.
- **Substituições restritas.** Não leem o âmbito da substituta, tal como as visíveis.
- **Fluxos anteriores.** `/ask`, `/decide` e `/retrieval/search` mantêm as datas do
  documento e a data em UTC.
- **Exposição pública.** Não há limite de pedidos nas sessões públicas, nem tratamento
  da divulgação indireta. Ambos são necessários antes de expor o serviço. Falta definir o prazo de
  conservação de `access_refusals`.
- **Configurações da Fase 1.** Têm de ser [publicadas de novo](../provision-review.md#publicar-de-novo-uma-configuração-anterior).
- **Método.** A pesquisa é lexical e não encontra uma norma descrita só por
  sinónimos. A sua qualidade não foi medida.

## O que falta verificar

| Trabalho | Estado |
| --- | --- |
| Implementação técnica e testes automáticos | Concluídos, com dados fictícios |
| Revisão final independente | Realizada. Encontrou I1 |
| Correção de I1, com testes e nova bateria | Concluída |
| Revisão independente das diferenças da correção | Realizada. Confirmou I1, sem problemas impeditivos |
| Falha intermitente em carregamentos simultâneos, em Windows | Registada. Correção por autorizar, em trabalho próprio |
| Conferência dos sete documentos institucionais reais | Pendente, do investigador |
| Avaliação científica E1–E5 | Não iniciada nesta fase |

## Comandos não executados

Não se correram os controlos do frontend, que não foi alterado. Não se consultaram
serviços externos nem se abriram ecrãs. A conferência dos documentos reais e E1–E5
ficam fora desta fase.

## Confirmações Git

| Ação | Estado |
| --- | --- |
| Ramo local | Criado a partir de `origin/main` |
| Commit, push, Pull Request ou merge | Nenhum |
| `reset`, `clean`, `stash` ou `restore` | Nenhum |
| Migration nova | `c936e1f0a7b4` |
| Base de desenvolvimento | Não alterada. Usou-se um contentor PostgreSQL próprio e descartável |
| Rede ou credenciais de fornecedores nos testes | Nenhuma |
| Documentos reais ou dissertação | Não usados nem alterados |
