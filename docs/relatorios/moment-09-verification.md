# Momento 9 — Verificação do diagnóstico do pedido e da evidência

## Identificação

| Campo | Valor |
| --- | --- |
| Origem | [Momento 9](../ai/moments/moment-09.md) · Fase 3 |
| Repositório | `FredericoXX/Projeto-Final` |
| Ramo | `feat/moment-09-base-97f600e`, local |
| Data | 25-12-2026 (UTC) |
| Commit de referência | `97f600eefb0a2cc28ec910f0c34efb88c43c4d1d` (merge do Pull Request #75) |
| Referência do desenvolvimento | `330b12318a42b129bfc374795354ceb4a93b08f2` (merge do Pull Request #72) |
| Estado testado | Alterações locais sem commit sobre a referência |
| Ambiente | Cópia isolada em Linux, Python 3.12.3, PostgreSQL 17.12 com pgvector 0.8.1, Tesseract |
| Controlos | [Backend, migração e documentação](../ai/03-quality-gates.md) |
| SHA-256 agregado dos 26 ficheiros de `backend/` | `c4153d78809ebdf1892d76d86c2914ba8bffef56a40cc3c7229682a3d1e6df66`, com [P1 e P2](#correções-p1-e-p2) |
| Estado antes de P1 e P2 | 26 ficheiros de `backend/`, `69124faae1c332c8f44e9ef4940e313f80dc26a4d0e2948faa3fb2bde5cc6cfb` |
| Estado visto pela terceira revisão | 26 ficheiros de `backend/`, `fbc8251708feef15c970003b15475da843c9ea1abc2ed9314e040d5477fec8c7`; 34 no total, `51302a3853f52731f9975c57dce14fa1529b9705920971b73818e135f0f8a534` |
| Estado visto pela segunda revisão | 26 ficheiros de `backend/`, `ef1f29da9c05b620747b303ce80af73f0d0a7ff09638b4bc793575ee8f8382b9` |
| Estado visto pela primeira revisão | 21 ficheiros de `backend/`, `da758faf224dcb1048744efd71bbf0f737ef2cd2415b1ec7fe8d4fa3d7e038dc` |

O agregado segue o método do [relatório anterior](moment-08-verification.md#identificação).
A documentação foi escrita depois da bateria completa, sem mudar o código testado. O
manifesto da entrega inclui também os ficheiros de documentação.

## Veredicto

| Nível | Resultado |
| --- | --- |
| Testes técnicos | **Aprovados.** Com P1 e P2, 3 253 testes em Windows, em seis partes. Antes, 3 223 testes recolhidos e aprovados numa só execução, sobre a base atual, 0 falhados e 0 ignorados. 210 são posteriores à referência. Um teste do Momento 8 mudou, [por causa de Q1](#alterações-a-testes) |
| Contrato funcional | Os 21 critérios do plano têm verificação, indicada [abaixo](#critérios-de-aceitação). A revisão independente encontrou três problemas impeditivos, entretanto [corrigidos](#correções-após-a-revisão-independente). A segunda revisão confirmou-os e pediu [quatro correções](#correções-c1-a-c4), já feitas. A terceira confirmou-as, exceto [um caso](#correção-c3a), já corrigido. A revisão de C3a não encontrou impeditivos. A avaliação seguinte encontrou [P1 e P2](#correções-p1-e-p2), já corrigidos. Falta a conferência independente dessas duas correções |
| Conferência dos documentos reais | Não realizada |
| Avaliação experimental E1–E5 | Não realizada. Nenhum modelo real foi chamado |
| Integração na `main` | Não autorizada |

O estimador é simulado. Os testes mostram que o diagnóstico regista os valores esperados
quando o modelo interpreta bem o texto. Não mostram com que frequência isso acontece.

## Trabalho realizado e decisões

As cinco decisões foram aprovadas pelo investigador em 25-12-2026. Os fundamentos e as
alternativas estão no [Momento 9](../ai/moments/moment-09.md#decisões-fundamentadas).

| Decisão | Implementação |
| --- | --- |
| 1 · D1 | Quatro estados mantidos, com distribuição, conclusão e lacunas |
| 2 · D2 | Serviço único só se nenhuma resposta plausível nem prova visível por verificar o puder alterar |
| 3 · POL-00 | Registo de acesso separado, com três fundamentos de recusa efetiva |
| 4 · Publicação | `procedures` e `restricted_subjects`, com migração reversível |
| 5 · Persistência | Sem rota nem registo do diagnóstico. A falha técnica é um resultado próprio |

Quatro [ajustes](../ai/moments/moment-09.md#ajustes-durante-a-implementação) foram feitos
durante o trabalho, sem alterar estas decisões.

### Problemas encontrados pelos testes novos e corrigidos

| Problema | Correção |
| --- | --- |
| A primeira versão comparava só «nenhuma prova confirmada» com «todas confirmadas». Com duas provas por verificar, confirmar uma podia dar um serviço único sem a conclusão ficar `open` | Avaliam-se todos os conjuntos. Uma enumeração de 625 combinações compara o resultado com uma avaliação direta |
| Com 5 disposições por pesquisa, um calendário de oito linhas perdia fases, que passariam por respostas sem apoio | Até 20 por interpretação, sem as que os factos conhecidos situam noutro caso |
| Uma pesquisa só com pontuação, vinda do modelo, passava por ausência de fontes | É uma falha técnica (`invalid_analysis`) |

## Correções após a revisão independente

Autorizadas pelo investigador em 25-12-2026, 03:01 UTC. As regras estão no
[Momento 9](../ai/moments/moment-09.md#decisões-após-a-revisão-independente).

| Ponto | Correção | Testes |
| --- | --- | --- |
| I1 | Avalia cada opção configurada dos factos em falta. A publicação exige que os âmbitos usem essas opções | `test_configured_options_are_assessed…`, `test_restricted_proof_that_depends_on_a_missing_fact`, `test_publication_requires_covered_scopes` |
| I2 | Uma só grafia por valor, sem outras equivalências | `test_only_spelling_is_ignored`, `test_configured_replies_are_delimited_and_ignore_spelling` |
| I3 | Registo neutro se a salvaguarda alterar qualquer resposta | `test_safeguard_never_contradicts_the_visible_part_of_the_record` e enumerações |
| Q1 | Entrada restrita por verificar conta como dúvida | `test_restricted_entry_…`, `test_evaluate_applies_the_same_safeguard…` |
| Q2 | Sem serviço único com interpretações em aberto | `test_open_interpretations_…` (regras e serviço) |
| Q3 | Relações visíveis que possam afetar a prova | `test_visible_relation_over_the_proof`, 12 combinações |
| Q4 | Respostas por delimitar ficam `undetermined`, sem alternativas | `test_replies_that_cannot_be_delimited…`, `test_unsupported_replies…` |
| Q5 | Causa e conflito registados em conjunto, com a distinção de [C2](#correções-c1-a-c4); DC3e com `conflict` igual a `none` | `test_unverified_source_keeps_a_conflict_open…`, `test_dc3e_unverified_calendar` |
| Versões anteriores | Só o diagnóstico fica indisponível | `test_nonconforming_published_configuration_is_kept_but_not_diagnosable` |

### Procura de outros serviços únicos sem fundamento

Cada serviço único de quem não vê tudo foi comparado com o resultado de quem vê tudo. São
regras aplicadas a uma grelha fictícia. Os números não medem pedidos reais nem eficácia.

| Enumeração | Combinações | Serviços únicos | Sem fundamento |
| --- | --- | --- | --- |
| Da revisão, antes das correções | 1 296 | 50 | 28 |
| A mesma, depois | 1 296 | 22 | **0** |
| Com relações, factos e dúvidas (nova) | 425 | 23 | **3** |

Os 22 serviços únicos corretos mantiveram-se. Na grelha de 1 296, o registo de quem não vê tudo é sempre neutro
ou igual ao que teria sem a fonte restrita.

Os três casos restantes têm a mesma origem: uma relação **restrita** sem efeito demonstrado
sobre a prova visível. É uma substituição por verificar, uma substituição sem data ou uma
precedência por verificar. São também a causa dos 144 casos da
[enumeração maior](#correções-c1-a-c4). A regra R1 do Momento 8 trata-as como avaliação normal, e a
decisão Q3 abrange só as visíveis. Não foram corrigidos, porque isso altera uma regra
aprovada. **Impedem a ativação de POL-02** até à decisão expressa no plano da Fase 4.

### Ramos sem cobertura (M1)

Os quatro ramos indicados pela revisão têm agora testes. Alterei cada um numa cópia
descartável, e também dois ramos novos (alternativas por delimitar e valor observado fora
das opções). As seis alterações foram detetadas.

### Alterações a testes

**Um teste anterior mudou, por causa de Q1.** Em `test_withheld_replacement_rules.py`,
`test_irrelevant_proof_does_not_invalidate_a_single_service` incluía a entrada marcada
`unverified` entre as provas sem efeito, visível ou restrita. A versão restrita fixava a
regra que o investigador mandou alterar, e falhou na primeira execução completa (3 048
aprovados, 1 falhado). O caso passou para `test_entry_to_verify_only_counts_when_restricted`:

- entrada **restrita**: exige agora `not_documented`, sem serviços nem provas;
- entrada **visível**: exige o mesmo resultado que antes.

O teste ficou mais exigente quanto à restrição. Os outros nove casos não mudaram e nenhum
outro teste anterior ao Momento 9 foi alterado.

Mudaram também quatro testes do próprio Momento 9:

| Teste | Mudança |
| --- | --- |
| `test_restricted_proof_that_depends_on_an_unknown_fact_stays_undisclosed` | Fixava o problema I1. Foi substituído por um teste que exige o registo neutro |
| `test_restricted_scopes_never_create_a_missing_fact_or_a_reply` | Usava um valor fora das opções, que já não se pode publicar. Verifica agora que as respostas vêm da configuração |
| `test_dc3e_unverified_calendar` | Verifica também o conflito, a precedência e as formas de resposta |
| `test_unverified_source_keeps_a_conflict_open_and_never_prevails` | Verifica também as duas causas |

### Comparação com o estado da primeira revisão

| | Primeira revisão | Estado corrigido |
| --- | --- | --- |
| Ficheiros | 28 | 34 |
| De `backend/` | 21 | 26 |
| Testes | 3 002 | 3 062 |
| Esquema do diagnóstico | `diagnosis_v1` | `diagnosis_v2` |
| Migração | `d1a9e4c7b052` | A mesma |

Entraram `fact_values.py`, `test_fact_values.py`, `text_normalization.py`,
`evidence_rules.py`, `test_withheld_replacement_rules.py` e `moment-08.md`. O manifesto anterior foi preservado.

## Correções C1 a C4

A segunda revisão independente não encontrou problemas impeditivos e recomendou quatro
correções. O investigador autorizou-as em 25-12-2026, 03:53 UTC.

| Ponto | Problema | Correção | Teste |
| --- | --- | --- | --- |
| C1 | Uma versão guardada com «Norte» e «norte» deixava de abrir na pesquisa, na consulta e em `evaluate` | O esquema recusa só opções exatamente iguais. A publicação recusa as equivalentes com 422, e o diagnóstico responde 503 | `test_stored_equivalent_options_only_close_the_diagnosis`, `test_equivalent_options_stay_readable…` |
| C2 | Um conflito entre fontes verificadas podia aparecer como falta de verificação | O conflito é avaliado de novo sem as fontes por verificar. Se subsistir, a lacuna é `unresolved_conflict` | `test_conflict_between_verified_sources…` |
| C3 | A distribuição e a cobertura podiam contradizer o valor | A base usa as provas que sustentam o valor em cada resposta | `test_base_shows_the_proofs…`, `test_base_of_several_services…` |
| C4 | A tabela de Q3 não distinguia `amends` de `replaces` | Só a [tabela](../ai/moments/moment-09.md#decisões-q1-a-q5) mudou | Não aplicável |

Os cinco testes novos falham com o código anterior. O DC3e mantém os valores aprovados. O
diagnóstico não é uma rota: o 503 é o da exceção `ServiceUnavailableError`, que a aplicação
já converte nesse código.

**Enumeração de 82 040 configurações.** Repetida com o mesmo gerador, as mesmas sementes e
os mesmos totais da revisão (1: 17 254; 2: 14 767; 11: 16 249; 12: 17 370; 13: 16 400).

| | Antes | Depois |
| --- | --- | --- |
| Registos incoerentes | 17 | **0** |
| Serviços únicos | 9 512 | 9 512 |
| Sem fundamento, pela causa conhecida | 144 | 144 |
| Sem fundamento, por outra causa | 0 | 0 |
| Registos alterados por uma prova restrita, sem relações vedadas | 0 | 0 |

Comparei também cada registo antes e depois. O valor, os serviços, a conclusão, as lacunas
e os resultados por resposta são iguais nos 82 040. A distribuição mudou em 17. A
base mudou em 552, sempre com o valor assente: nos restantes 535, nenhuma prova foi
retirada e entraram provas ou reservas que faltavam.

A enumeração de 1 296 mantém 22 serviços únicos e nenhum sem fundamento. A coerência do
registo é agora verificada em todos os testes da competência, incluindo os casos antes
excluídos. Nenhuma destas contagens mede a eficácia em pedidos reais.

**Testes alterados.** `test_repeated_options_are_rejected`, do Momento 9, exigia a recusa
de grafias equivalentes no esquema. Exige agora a de opções iguais, e um teste novo cobre as
equivalentes. Nenhum teste anterior ao Momento 9 mudou nesta ronda.

## Correção C3a

A revisão independente confirmou C1, C2 e C4 e os 17 casos de C3. Encontrou um resto: com
vários serviços, a [repartição podia mudar com a resposta](../ai/moments/moment-09.md#c3a--repartição-que-depende-de-um-facto)
e o registo mostrava a da primeira como assente. O investigador autorizou a correção em
25-12-2026, 04:32 UTC.

| Ficheiro | Alteração |
| --- | --- |
| `app/services/diagnosis_competence.py` | `_key` inclui o que cada serviço cobre (`_cover`), só com vários serviços. `supporting` devolve só a cobertura comum a todas as respostas. `_value` e o cálculo de `settled` acompanham |
| `app/schemas/diagnosis.py` | Só comentários. O contrato não mudou e mantém-se `diagnosis_v2` |
| `tests/test_diagnosis_competence.py` | Oito casos novos e o avaliador direto da enumeração de 625 |

| Teste novo | O que verifica |
| --- | --- |
| `test_coverage_that_depends_on_a_missing_fact_stays_open` | O exemplo do Norte e do Sul, com o facto desconhecido e conhecido, para o campus e para outro facto |
| `test_equal_coverage_in_every_reply_stays_settled` | Controlo: a mesma repartição, ou o mesmo empate, com provas diferentes em cada campus |
| `test_only_the_coverage_common_to_every_reply_is_shown` | Repartição no Norte e empate no Sul, pelas duas ordens |
| `test_unverified_proof_that_changes_the_coverage_is_decisive` | Prova visível por verificar que altera a repartição, e uma que não a altera |
| `test_restricted_proof_that_only_changes_the_coverage_is_not_disclosed` | 72 combinações: o registo é igual ao que existiria sem a prova restrita |

Com o código anterior falham cinco dos oito casos novos. Os outros três são controlos e a
não divulgação, que já se verificava.

**Teste alterado.** `test_value_agrees_with_the_direct_evaluation_of_every_reply`, do
Momento 9, compara 625 combinações com uma avaliação direta. Essa avaliação ignorava a
repartição e por isso esperava `settled` em dois casos que são C3a: repartição num campus e
empate no outro. Passou a contar o que cada serviço cobre. Falhou primeiro com o código
novo, e só foi alterada por fixar a regra que se mandou corrigir. Nenhum teste anterior ao
Momento 9 mudou.

**Enumeração de 82 040 configurações**, com as mesmas sementes e os mesmos totais:

| | Antes | Depois |
| --- | --- | --- |
| Repartição que varia com a resposta | 7: 6 assentes, 1 em aberto | 7, todas em aberto |
| Registos incoerentes | 0 | 0 |
| Serviços únicos | 9 512 | 9 512 |
| Sem fundamento, pela causa conhecida | 144 | 144 |
| Sem fundamento, por outra causa | 0 | 0 |
| Registos alterados por uma prova restrita, sem relações vedadas | 0 | 0 |

Comparados um a um, mudaram 12 registos, sem mudar o valor nem os serviços de nenhum:

- os 7 anteriores;
- 1 em que a repartição depende de uma prova visível por verificar, que passou a `open`;
- 4 `not_documented`, já em aberto, em que o campus também passou a decisivo.

A enumeração de 1 296 mantém 22 serviços únicos e nenhum sem fundamento. Uma enumeração
nova, com três tipos de intervenção e 20 000 configurações (sementes 21 a 24), encontrou 90
com repartição variável, todas em aberto, sem incoerências nem divulgação. Teve 139 serviços
únicos, um deles sem fundamento pela causa conhecida. Nenhuma contagem mede a eficácia em
pedidos reais.

**Dependência da Fase 4.** Os 144 casos resultam da regra R1 do Momento 8, que não foi
alterada. Continuam a impedir a ativação de POL-02.

## Atualização da base

A `main` avançou durante o trabalho, com as correções de segurança (Pull Request #74) e a
avaliação da política v1.7 (Pull Request #75). O investigador autorizou a atualização para
`97f600eefb0a2cc28ec910f0c34efb88c43c4d1d` em 25-12-2026, 04:48 UTC, com a condição de a
revisão de C3a não encontrar impeditivos. A revisão não encontrou nenhum.

O patch aprovado foi aplicado num ramo novo, numa cópia separada. A árvore original, o patch
e os manifestos anteriores ficaram intactos.

| Condição | Resultado |
| --- | --- |
| Referência da `main` | Confirmada antes de aplicar: `97f600e…4d1d` |
| Conflitos | Um, em `docs/ai/02-current-state.md`. Ficaram as duas secções: a de segurança sem alterações, a do Momento 9 com a base atualizada |
| `docs/document-core.md` | Sem conflito. As alterações do Momento 9 são as mesmas e o parágrafo da `main` sobre `access_roles` mantém-se |
| Código e testes | Os 26 ficheiros de `backend/` têm o SHA-256 aprovado, `69124faa…6cfb` |
| Outros ficheiros da `main` | Nenhum mudou. Dos 40 alterados pelos dois Pull Requests, só estes dois são comuns |
| Proteções do Pull Request #74 | Presentes. Com um ambiente de produção, a aplicação recusou a chave JWT vazia e a de exemplo, o token e a palavra-passe de exemplo. O Compose publica a porta só em `127.0.0.1`. Os testes de segurança passaram |
| Fins de linha | Os ficheiros comparados estão em LF, no Git e em disco. Em Windows, com CRLF, é preciso normalizar antes de comparar |
| Ambiente | Python e bases de dados novos e descartáveis, com as dependências da `main`, incluindo `markdown-it-py==4.4.0` |

**Primeira execução com uma falha.** O ambiente novo tinha sido criado, por engano, com
Python 3.13: 3 222 testes aprovados e 1 falhado,
`test_diagnostics_reads_the_trace_from_the_contract_not_by_introspection`. O teste é anterior
ao Momento 9 e compara o texto de uma função, que essa versão do Python apresenta de outra
forma. O projeto e a CI usam a 3.12. Recriei o ambiente com a 3.12.3, sem alterar código nem
testes, e repeti a bateria inteira: 3 223 aprovados numa só execução.

**Referência intermédia.** Prevêem-se mais alterações na `main` (Pull Requests #76 e #77). A
atualização final fará de novo estas verificações sobre o commit que delas resultar.

Só os documentos mudaram face ao estado aprovado: os dois acima, `moment-09.md` e este
relatório.

## Correções P1 e P2

Uma avaliação só em leitura encontrou dois problemas. O investigador autorizou a correção em
25-12-2026. As regras estão no
[Momento 9](../ai/moments/moment-09.md#p1-e-p2--dúvidas-e-datas-de-início).

| Ponto | Correção | Teste |
| --- | --- | --- |
| P1 | `diagnosis_competence.py`: uma prova sem data de início, afetada por uma relação vedada, conta como dúvida | `test_withheld_change_to_an_undated_proof_keeps_the_conclusion_open` |
| P2 | `evidence_rules.py` e `diagnosis_competence.py`: uma disposição por verificar não conta antes do seu início. Muda também `evaluate` | `test_provision_that_starts_later_…`, `test_proof_to_verify_only_counts_from_its_start` |

São 22 casos novos. Com o código anterior falham 15; os outros sete são controlos. Um teste
anterior ao Momento 9, `test_irrelevant_proof_does_not_invalidate_a_single_service`, ganhou
dois desses casos. Nenhum caso existente foi alterado ou retirado.

**Comparação aleatória.** Em cinco sementes e 12 679 configurações fictícias houve 1 238
serviços únicos. Destes, 23 não tinham fundamento, todos com uma relação restrita do tipo R1,
a limitação já conhecida. Nenhum identificador restrito apareceu nos registos. Estes números
não medem pedidos reais.

| Controlo, em Windows | Resultado |
| --- | --- |
| Estado testado | `4513124cc637f70a88fc52f5c3f80b0aa7cea88c` com as alterações locais. Python 3.12.10, PostgreSQL 17 |
| Bateria | 3 253 testes distintos aprovados, 0 falhados, 0 ignorados. Seis partes simultâneas, com bases descartáveis |
| Antes das correções | 3 231 aprovados, também em seis partes, numa execução separada |
| `ruff check .` e `mypy app tests scripts` | Sem erros; 364 ficheiros no mypy |
| Alembic: subir, descer, subir, `heads` e `check` | Passou, sem operações novas |
| `pip check` | Passou |

Depois da bateria, o ramo recebeu a `main` em `a65a8d4` (Pull Request #76), que só altera
`docs/ai/02-current-state.md`. O código testado não mudou.

## Baseline e validação completa

Cada coluna corresponde a uma só execução. As durações não são comparáveis: a referência
usou PostgreSQL 16 e as outras usaram PostgreSQL 17, a versão da CI.

| Controlo | Referência `330b123` | Momento 9 sobre `330b123` | Sobre `97f600e` |
| --- | --- | --- | --- |
| `python -m pytest -q` | 2 852 aprovados em 444,91 s, 1 aviso | 3 062 aprovados em 466,09 s, 1 aviso | 3 223 aprovados em 523,84 s, 1 aviso |
| `ruff check .` | Não repetido | Passou | Passou |
| `mypy app tests scripts` | Não repetido | 355 ficheiros sem erros | 364 ficheiros sem erros |
| `python -m pip check` | Não repetido | Passou | Passou |
| Importação de `app.main:app` | Passou | Passou | Passou |
| `docker compose config --quiet` | Não repetido | Passou, com avisos de variáveis por definir porque não existe `.env` | Passou, com valores fictícios |
| `alembic upgrade head`, `current` e `heads` | `c936e1f0a7b4` é a base da revisão nova | `d1a9e4c7b052`, única | `d1a9e4c7b052`, única |
| `alembic check` | Passou | Sem operações novas | Sem operações novas |
| Subir, descer e voltar a subir | Não aplicável | Passou, com uma publicação anterior preservada | Passou |
| `git diff --check` | Não aplicável | Passou | Passou |

**Aviso.** `StarletteDeprecationWarning` sobre `httpx`, já registado na Fase 0.

A CI da `main` em `330b123` estava aprovada. A CI não correu sobre estas alterações, porque
não houve push.

## Testes focados

| Ficheiro | Testes | O que verifica |
| --- | --- | --- |
| `test_diagnosis_competence.py` | 62 | D1, D2, provas restritas, relações, limite e enumerações |
| `test_diagnosis_rules.py` | 24 | Suficiência, conflito, precedência e apoio sob cada resposta |
| `test_diagnosis_access.py` | 20 | Recusas, configurações anteriores, não divulgação, isolamento, revogação e bloqueios |
| `test_diagnosis_estimator.py` | 58 | Validação, falhas, texto hostil, versões e adaptador |
| `test_fact_values.py` | 14 | Grafia e critérios de publicação |
| `test_diagnosis_cases.py` | 21 | As catorze variantes de DC1 a DC7, respostas e interpretações por delimitar |
| `test_diagnosis_migration.py` | 11 | Publicação e migração |

## Critérios de aceitação

Todos executados em 25-12-2026 com as alterações locais, sobre `330b123` e sobre `97f600e`.

| Critérios | Resultado | Verificação |
| --- | --- | --- |
| 1 · Campos da tabela 13, sem ações nem regras | Cumprido | `test_the_diagnosis_never_contains_actions_or_rules` e inspeção do contrato |
| 2 a 4 · Casos DC1 a DC7 | Cumpridos | `test_diagnosis_cases.py`; ver os [valores aprovados](#valores-aprovados) |
| 5 e 6 · Falhas técnicas e versões | Cumpridos | `test_diagnosis_estimator.py` |
| 7 e 8 · D1 | Cumpridos | `test_d1_distinguishes_every_distribution` e o caso D1 com e sem a prova restrita |
| 9 a 13 · D2 | Cumpridos, com a [limitação das relações restritas](#procura-de-outros-serviços-únicos-sem-fundamento) | Testes `test_d2_*`, I1, I2, Q3 e enumerações |
| 14 a 18 · Acesso e não divulgação | Cumpridos. A recusa que se perde por erro do modelo (F2) é uma dependência da Fase 4 | `test_diagnosis_access.py` e DC6 |
| 19 · Preservação | Cumprido | Bateria completa; só mudou o teste da regra alterada por [Q1](#alterações-a-testes) |
| 20 · Migração | Cumprido | `test_diagnosis_migration.py` e `alembic heads` |
| 21 · Sem valores do caso académico | Cumprido nos prompts e no código novo | Teste dos prompts e inspeção |

### Valores aprovados

O apêndice B não indica estes valores. O investigador aprovou-os em 25-12-2026 como
decisões de implementação, fundamentadas nas definições da dissertação:

- **DC1 e DC2:** sem intervenção necessária, a competência é `not_applicable`.
- **DC3e:** afirmação `unresolved`, conflito `none`, lacuna `unverified_evidence`, apoio
  `undetermined` e competência `not_documented`. Não é um conflito normativo.

O pressuposto do DC4c é construído, como na dissertação: uma relação fictícia dá prevalência
ao calendário.

## Requisitos

| Requisito | Coberto nesta fase | Em falta |
| --- | --- | --- |
| REQ-01 | Domínio, procedimento, data, origem e factos | Ecrãs e fontes de factos |
| REQ-02 e REQ-03 | Precedência e conflito por afirmação | Documentos reais |
| REQ-04 e REQ-05 | Apoio, lacunas, factos em falta e efeito de cada resposta | Escolha da pergunta e E1 |
| REQ-09 | Tipos de intervenção e competência com base | Encaminhamento |
| REQ-10 | Registo de acesso | Aplicação de POL-00 |
| REQ-15 | Utilidade, segurança e reconhecimento | Regras da política |
| REQ-11 e REQ-12 | Facto observado simulado e versões usadas | Adaptador e registo completo |

## Alterações

| Grupo | Ficheiros | Razão |
| --- | --- | --- |
| Contratos | `schemas/diagnosis.py`, `schemas/evidence.py`, `models/evidence.py`, migração `d1a9e4c7b052` | Diagnóstico, registo de acesso e publicação |
| Regras | `diagnosis_rules.py`, `diagnosis_competence.py`, `fact_values.py`, `text_normalization.py` e, por Q1, `evidence_rules.py` | Avaliação sem acesso à base de dados |
| Serviços | `diagnosis_service.py`, `access_record_service.py`, `evidence_service.py`, `provision_search_service.py` | Sequência completa e reutilização da pesquisa |
| Estimador | `estimators/diagnosis.py`, `diagnosis_prompts.py`, `providers/openai_diagnosis.py`, `dependencies.py` | Contrato neutro, prompts com versão e adaptador |
| Testes e documentação | Ficheiros novos de teste e oito documentos | Verificação e registo |

**Não alterados, de propósito.** O contrato das rotas, `/ask`, `/decide`,
o frontend, a constituição, a dissertação e a falha da issue #73.

## Limitações remanescentes

- **Relações restritas sem efeito demonstrado.** Três situações ainda permitem um serviço
  único sem fundamento, [descritas acima](#procura-de-outros-serviços-únicos-sem-fundamento).
- **Repartição por resposta.** Se depender de um facto, `outcomes` não diz o que cada serviço
  trata em cada resposta. Exigia um campo novo.
- **Opções incompletas.** O diagnóstico confia nas opções que a instituição configurar.
- **Modelo real.** O adaptador só correu com um cliente simulado. A aceitação dos esquemas
  pelo fornecedor não foi confirmada.
- **Limites técnicos.** 20 disposições por interpretação e 256 avaliações da competência são
  escolhas, e não medições. Acima do segundo limite, a conclusão fica `open`. Este conta
  agora todos os factos configurados em falta: cinco factos com quatro opções excedem-no.
- **Pesquisa truncada.** Acima de 20 disposições ou de 100 fragmentos, uma resposta pode
  parecer sem apoio. O corte ainda não fica registado. O registo é possível, mas exige um
  campo novo ([proposta](../ai/moments/moment-09.md#propostas-aprovadas-para-a-fase-4)).
- **Divulgação indireta** do Momento 8. Mantém-se e tem de ser tratada antes da
  disponibilização pública.
- **Execução única.** Com P1 e P2, a bateria correu em seis partes, e não numa só execução.
- **Prova sem data sob relação restrita.** A lacuna de P1 permite uma
  [inferência](../ai/moments/moment-09.md#limitações) a quem conheça a regra.

## Decisões pendentes

| Questão | Quando |
| --- | --- |
| Perguntar um facto que só muda o serviço competente (contradição C) | Plano da Fase 4 |
| Frases para o § 4.3.4 sobre a dúvida relevante e o empate (contradição B) | Quando forem autorizadas alterações à dissertação |
| Relações restritas sem efeito demonstrado (regra R1) | Plano da Fase 4, antes de ativar POL-02 |
| Aplicar as propostas F2 e F3, já aprovadas | Fase 4 |
| Informar o gestor quando a configuração possa exceder as 256 avaliações | Fase 4 |
| Serviços com reservas em POL-02 | Plano da Fase 4 |

## Notas factuais para o capítulo 5

- O diagnóstico e o registo de acesso são dois objetos separados.
- O modelo é chamado em três etapas. A vigência, a precedência, a competência e o acesso são
  decididos por regras.
- As catorze variantes do apêndice B foram exercitadas com documentos fictícios e estimador
  simulado. Não são resultados de avaliação.

## Comandos não executados

Frontend, porque este trabalho não o altera. Execução com um modelo real, conferência dos sete
documentos e E1–E5, por estarem fora do âmbito.

## Confirmações Git

| Ação | Estado |
| --- | --- |
| Commit, push e Pull Request | Autorizados pelo investigador em 25-12-2026, depois de P1 e P2 |
| Merge na `main` | Não autorizado |
| Migração | Uma nova; nenhuma anterior alterada |
| Base de desenvolvimento | Não usada; só bases descartáveis |
| Documentos institucionais reais ou dados pessoais | Nenhum |
| Dissertação | Não alterada |
| Ficheiros fora do âmbito declarado | Nenhum |
