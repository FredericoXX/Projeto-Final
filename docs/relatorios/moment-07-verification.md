# Momento 7 — Verificação de documentos e catálogo de serviços

## Identificação

| Campo | Valor |
| --- | --- |
| Origem | [Momento 7](../ai/moments/moment-07.md) · Fase 1 · Secção 5.2 |
| Repositório | `FredericoXX/Projeto-Final` |
| Ramo | `feat/moment-07-phase-1` |
| Data local | 24-12-2026, Cabo Verde (UTC−01:00) |
| Base | `v1.7` · `c1fdfa51e26844233fa8cb801785c493a4be1043` |
| Estado testado | Alterações locais sem commit sobre a base indicada |
| Controlos | [Backend, migração e documentação](../ai/03-quality-gates.md), mais testes de regressão do frontend |

A base identifica o ponto de partida. O SHA-256 agregado dos 18 ficheiros
novos ou alterados em `backend/` na árvore testada é
`a4e78997e1426cb3f593afe91eafc5ef2e845dff03faf795dcf55ae8f3614a14`.
Para o reproduzir em Windows, ordenar os caminhos relativos à raiz Git com
`Sort-Object -Unique`, usando barras normais. Para cada ficheiro, concatenar
caminho, espaço e SHA-256 dos bytes em hexadecimal minúsculo. Juntar as linhas
por LF, sem quebra final, e calcular o SHA-256 do conjunto em UTF-8 sem BOM.
Uma conversão dos fins de linha altera o resultado.

## Veredicto

**Aprovado nos controlos técnicos da Fase 1.** T1–T14 passaram com dados
fictícios. A bateria completa reuniu 2 734 testes de backend e 120 de frontend
sem falhas. Os 19 testes focados já estão incluídos no total do backend.
A conferência local dos sete documentos reais permanece por executar pelo
investigador.

## Estado inicial

A árvore separada do ramo encontrava-se limpa antes de criar a especificação.
O investigador aprovou o Momento 7 e as cinco decisões antes da programação.
A revisão inicial do Alembic era `a8c4e2f6b1d9`. A pasta original, com
alterações de outro trabalho, ficou fora das medições.

## Baseline

A referência de 23-12-2026 corresponde ao SHA da base indicado acima, em
árvore limpa. A execução de 24-12-2026 inclui as alterações locais identificadas
no início deste relatório. O aviso de descontinuação de `httpx` no cliente
de testes da Starlette já ocorria na referência.

| Controlo | 23-12-2026 · base | 24-12-2026 · Fase 1 |
| --- | --- | --- |
| `docker compose config --quiet` | Passou | Passou |
| `python -m pip check` | Passou | Passou |
| Importação de `app.main:app` | Passou | Passou |
| `ruff check .` | Passou | Passou |
| `mypy app tests scripts` | 313 ficheiros sem erros | 325 ficheiros sem erros |
| `alembic upgrade head` | Passou | Passou |
| `alembic current` | `a8c4e2f6b1d9` | `b712ad507ed3` |
| `alembic heads` | Uma revisão final | Uma revisão final |
| `alembic check` | Sem operações novas | Sem operações novas |
| `python -m pytest -q` | 2 715 aprovados em 767,65 s, 1 aviso | 2 734 aprovados em 865,89 s, 1 aviso |
| `npm run test:run` | 120 aprovados em 25,17 s | 120 aprovados em 23,35 s, 12 ficheiros |

## Problema reproduzido

A inspeção do código base confirmou que as datas pertenciam ao documento,
que a divisão terminava em cada página e que o catálogo resolvia o destino
por tema. Os testes exercitaram com material fictício artigos aditados,
continuidade entre páginas, datas por grupo e competências com ou sem prova.
A conferência dos originais fica a cargo do investigador.

## Alterações

Os caminhos da tabela são relativos a `backend/`.

| Ficheiros | Motivo |
| --- | --- |
| [Revisão b712ad507ed3](../../backend/alembic/versions/b712ad507ed3_add_provision_registry.py), `alembic/env.py`, `app/models/document.py` e `app/models/evidence.py` | Metadados do diploma, disposições, relações, catálogo e versões imutáveis. |
| `app/schemas/evidence.py`, `app/api/routes/evidence.py` e `app/main.py` | Contratos e rotas autenticadas de gestão e consulta. |
| `app/services/provision_division.py` e `app/services/provision_service.py` | Propostas editáveis, proveniência, revisão e registo da confirmação. |
| `app/services/evidence_rules.py` e `app/services/evidence_service.py` | Regras determinísticas, publicação transacional, seleção explícita da versão e filtragem de acesso. |
| `app/services/provision_guard.py`, `app/services/document_service.py` e `app/services/document_processing_service.py` | Proteger documentos e versões que suportam disposições contra eliminação e reprocessamento. |
| Quatro ficheiros de testes identificados abaixo | Cobrir T1–T13 e validar a migração real. |

Na documentação, foram atualizados o [núcleo documental](../document-core.md),
o [esquema](../database.md), as [permissões](../institutional-access.md) e o
[estado atual](../ai/02-current-state.md). Foram acrescentados a especificação
do momento, o [guião local](../provision-review.md) e este relatório.

## Ficheiros deliberadamente não alterados

Não se alteraram as implementações de pesquisa, diagnóstico, política,
geração, interface, extração e OCR. Mantiveram-se as migrações anteriores,
os testes preexistentes, os workflows, os dados piloto e a dissertação.

## Testes focados

Em 24-12-2026, no estado local acima, o comando seguinte passou com **19 testes,
0 falhas, 0 omitidos e 1 aviso em 12,52 s**.

```powershell
python -m pytest -q tests/test_evidence_migration.py tests/test_provision_division.py tests/test_evidence_rules.py tests/test_evidence_api.py
```

| Critério | Verificação executada |
| --- | --- |
| Migração | [test_evidence_migration.py](../../backend/tests/test_evidence_migration.py) cria um documento na revisão antiga, sobe, verifica a imutabilidade, desce e volta a subir. Confere título, papel e data anteriores. |
| T1–T2 | [test_provision_division.py](../../backend/tests/test_provision_division.py) verifica os artigos, a indicação do diploma, o artigo introdutor, a citação interna e o texto contínuo com duas páginas. |
| T3–T4 | O mesmo ficheiro verifica as vinte propostas e os oito pares época/grupo. [test_evidence_api.py](../../backend/tests/test_evidence_api.py) confirma o estado das vinte disposições sem início conhecido. |
| T5–T6 | [test_evidence_rules.py](../../backend/tests/test_evidence_rules.py) verifica as fronteiras temporais, o ano letivo, os factos em falta, o prazo terminado e a data de assinatura. |
| T7–T8 | Verifica a ausência de prevalência implícita, a remissão expressa, a autoridade, a alteração e os efeitos de uma substituição futura ou sem prova. |
| T9–T11 | Verifica a reserva por ausência de data, a insuficiência de um contacto, a cobertura parcial, a repartição e o empate entre serviços completos. |
| T12 | [test_evidence_api.py](../../backend/tests/test_evidence_api.py) recusa rascunhos, publica duas versões e compara a resposta e a configuração antigas depois de alterar texto, vigência, relação, catálogo e limite de alternativas. |
| T13 | Exercita duas instituições, quatro papéis, referências diretas e indiretas, ausência de sessão, tentativa de enviar a instituição no pedido e revogação de acesso após publicação. |
| T14 | Passaram a bateria integral do backend e os testes do frontend, sem alterar os testes anteriores. |

## Validação completa

Os resultados por comando constam da tabela de comparação. Foi usado Python
3.12.10 com o ambiente virtual do backend e PostgreSQL 17 com pgvector num
contentor descartável. O ensaio de migração, a bateria de testes e a verificação
do guião usaram bases separadas. O ensaio repetiu a sequência
`a8c4e2f6b1d9 → b712ad507ed3 → a8c4e2f6b1d9 → b712ad507ed3`.

Os três exemplos JSON do guião foram lidos diretamente do ficheiro e submetidos
pela API de teste com uma fonte fictícia, substituindo o UUID ilustrativo pelo
real da disposição de ensaio. A consulta nessa base migrada devolveu
`applicable`, `not_applicable` para a precedência e `documented_one_service`
para a competência. Este ensaio acrescenta uma verificação da documentação
e não entra na contagem do pytest.

## Achados

| Observação | Tratamento |
| --- | --- |
| Um aviso de uma única linha em maiúsculas ficava sem proposta. | Corrigido no divisor. O teste T13 voltou a passar com o mesmo texto e as mesmas expectativas. |
| A primeira versão da proteção de escrita não impedia acrescentar uma competência a uma configuração antiga por SQL. | O PostgreSQL também restringe a inserção das provas à transação de publicação. Um teste verifica a recusa numa transação posterior. |
| Aviso do cliente de testes da Starlette | Preexistente. Sem alteração de dependências. |

## Limitações remanescentes

A divisão por padrões precisa de revisão humana, especialmente em tabelas sem
ordem de leitura fiável. Os valores do âmbito são comparados por igualdade.
É necessário indicar as disposições da mesma questão quando o conjunto
publicado cobre assuntos diferentes. A reprodução de uma consulta anterior
pressupõe as mesmas permissões. Uma revogação atual limita a leitura mesmo
quando a configuração antiga continua intacta.

A vigência desconhecida não autoriza afirmações normativas. Os subconjuntos
de propinas ou de competências sem prova suficiente continuam dependentes
dos documentos indicados no Momento 7. Não foram medidos resultados de E1–E5.

## Comandos não executados

Não se repetiram a instalação, o lint, a verificação de tipos e o build do
frontend, que passaram na Fase 0. A interface ficou inalterada. A conferência
dos documentos reais, a integração institucional e a avaliação formal ficam
fora desta execução.

## Confirmações Git

O trabalho ficou local, sem commit, push, Pull Request, merge ou alteração
direta da `main`. Há uma revisão nova. A etiqueta da Fase 0 permanece no
mesmo commit. Não se executaram operações de limpeza ou reposição da árvore.
A base de desenvolvimento ficou intacta. Os testes não recorreram a serviços
externos, credenciais de fornecedores ou documentos reais.
