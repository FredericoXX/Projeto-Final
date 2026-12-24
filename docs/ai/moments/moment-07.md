# Momento 7 — Documentos e catálogo de serviços

## Identificação

| Campo | Valor |
| --- | --- |
| Momento | 7 · Fase 1 do desenvolvimento · Secção 5.2 |
| Estado | Aprovado pelo investigador e implementado localmente em 24-12-2026. [Verificação técnica](../../relatorios/moment-07-verification.md) concluída. |
| Base | `v1.7` · `c1fdfa51e26844233fa8cb801785c493a4be1043` |
| Ramo | `feat/moment-07-phase-1` |
| Divisão em Pull Requests | Não decidida |
| Referências | Especificação da secção 5.2 de 23-12-2026, dissertação §§ 4.3.1, 4.6.2 e 4.7 e apêndice B |
| Requisitos | REQ-02, REQ-09, REQ-14 e REQ-16, na parte documental e de manutenção pela API |

## Problema

Um artigo pode atravessar duas páginas e ter uma data de início diferente da
do diploma que o introduziu. Hoje, o sistema separa o texto por página e aplica
as datas do documento. O catálogo indica o serviço associado ao tema, mas
não identifica a disposição que prova a competência para o ato pedido.

## Objetivo

Para um pedido, uma data e uma versão publicada, identificar as disposições
aplicáveis, explicar os restantes estados e indicar que intervenções têm
competência documentada. Repetir a consulta sobre a mesma versão deve
reproduzir o resultado e as respetivas fontes.

## Estado atual relevante

- A [segmentação por página](../../../backend/app/services/document_chunking_service.py)
  preserva os intervalos no texto extraído. Uma disposição pode reunir vários intervalos.
- As [datas e permissões](../../../backend/app/models/document.py) pertencem
  ao documento. Os [filtros C9 e C10](../../../backend/app/documents/retrievability.py)
  admitem limites em falta.
- O [catálogo v1.7](../../../backend/app/decision/catalog.py) resolve um
  destino por tema. A [API atual](../../../backend/app/api/routes/decision.py)
  exige `institution.manage` para publicar.
- A [matriz de permissões](../../../backend/app/core/permissions.py) atribui
  `documents.manage` ao gestor de conteúdos. Ver também o
  [estado do projeto](../02-current-state.md).

## Invariantes tocadas

Aplicam-se os §§ 1–4, 6–9 e 11 da [constituição](../01-project-constitution.md).
A instituição vem da sessão autenticada. Cada consulta verifica instituição
e permissões, incluindo as consultas de relações e fontes. As chaves compostas
impedem associações entre instituições. Os testes usam apenas dados fictícios.
A confirmação humana preserva a ligação ao texto extraído e à versão original.

## Âmbito

- Acrescentar ao documento os dados do diploma, do emitente e da prova de autoridade.
  Ligar cada disposição à versão de origem, ao localizador, aos intervalos de texto
  e às páginas do ficheiro e impressas.
- Propor a divisão `provision_v1` para leis, regulamentos, calendários e avisos.
  Assinalar ruído para revisão. Distinguir artigos aditados de meras citações.
- Registar âmbito, publicação, vigência, observação, relações documentadas ou
  por verificar, competência por tipo de intervenção e limites do encaminhamento.
- Disponibilizar ao gestor de conteúdos operações autenticadas de revisão,
  confirmação e publicação pela API. Registar quem confirmou e quando.
- Publicar versões imutáveis com disposições confirmadas, relações, catálogo,
  ordem dos factos materiais e limite configurável de alternativas, inicialmente três.
  Permitir selecionar uma versão para verificar vigência, precedência e competência.
- Preparar o guião de conferência local dos sete documentos pelo investigador.

## Fora do âmbito

Ficam para fases posteriores a pesquisa e a indexação por disposição, o acesso
público, o diagnóstico, a política, a composição de respostas, a ligação de cada
decisão à configuração publicada e os ecrãs de manutenção. Não se altera a
dissertação, não se liga à API da Universidade e não se executa a avaliação formal.

## Restrições

Preservar `structured_v1`, as datas por documento, o catálogo v1.7, as suas
permissões e os contratos existentes. Manter a extração, o OCR, o corpus piloto
e as experiências anteriores. Usar a estrutura atual de modelos, esquemas,
serviços e rotas, com uma migração Alembic aditiva e reversível.

O texto confirmado pode ter vigência por verificar. A publicação exclui
rascunhos e disposições sem confirmação. Qualquer alteração de uma expectativa
existente exige identificar o teste e justificar a mudança antes de pedir aprovação.
Uma falha técnica mantém-se distinta dos resultados das regras.

## Fases

Os blocos seguintes pertencem todos à Fase 1. O investigador aprovou as
[cinco decisões](#questões-em-aberto) antes da implementação.

| Bloco | Alteração prevista | Critério de paragem |
| --- | --- | --- |
| A · Dados | Criar `provisions`, `provision_relations`, `service_catalogs` e `evidence_configurations` e acrescentar os metadados ao documento. | Numa base descartável, subir, descer até `a8c4e2f6b1d9` e voltar a subir preserva os dados anteriores. Há uma única revisão final. |
| B · Divisão | Produzir propostas editáveis com proveniência e ligações aos diplomas. | T1–T4 passam. A divisão anterior produz os mesmos resultados. |
| C · Aplicabilidade | Avaliar âmbito, datas, relações e autoridade com indicação do motivo e de `missing_facts`. | T5–T8 passam, incluindo os limites temporais e a precedência por verificar. |
| D · Competência | Verificar a prova para cada intervenção e identificar os serviços que cobrem o pedido. | T9–T11 passam, mais o caso de dois serviços com competência integral após decisão 3. |
| E · Publicação | Validar a confirmação e publicar o conjunto numa transação por instituição. | T12–T13 passam. Uma publicação inválida mantém a versão anterior intacta. |
| F · Verificação | Executar os controlos, rever a compatibilidade e entregar o guião local. | T14 e os controlos de backend e migração passam. O relatório separa os testes automáticos da conferência humana. |

## Critérios de aceitação

Os resultados abaixo constituem os critérios aprovados.

1. **T1–T2.** Uma lei fictícia produz seis artigos principais e cinco aditados,
   ligados ao artigo introdutor e ao diploma de destino. A referência interna ao
   artigo 51.º não cria uma entrada. O artigo 28.º-A atravessa páginas como uma
   só disposição, com origem recuperável e sem cabeçalhos nem rodapés.
2. **T3–T4.** O regulamento produz vinte artigos com vigência por verificar.
   O calendário associa o ano do título e as datas corretas a cada atividade,
   época e grupo. Há duas disposições de matrícula por época, oito ao todo.
3. **T5–T6.** O artigo 11.º-A transita de `not_in_effect` para `applicable`
   entre 13 e 14 de agosto de 2026 para 2026/2027 e dá `out_of_scope` para
   2025/2026. Em DC2, o aviso continua aplicável após o termo do prazo.
4. **T7–T8.** Em DC4a, ambos os avisos são aplicáveis e a precedência fica
   `unverified`. A variante controlada com relação e autoridade documentadas
   produz `established`. Uma substituição sem prova mantém a norma anterior.
5. **T9–T11.** DC5 identifica um serviço competente. Para a divergência de DC4,
   o estado passa de `not_documented` a `documented_one_service` apenas quando
   se acrescenta a prova fictícia. A cobertura repartida produz
   `documented_several_services`. Um simples contacto é insuficiente.
6. **T12.** Alterar texto, datas, relações ou competências e republicar cria
   uma nova versão. A consulta da anterior reproduz os valores e motivos originais.
7. **T13.** O gestor autorizado confirma e publica. Outra instituição recebe
   o mesmo resultado que para um recurso inexistente. Um estudante não vê
   conteúdo interno, mesmo por intermédio de uma relação ou fonte do catálogo.
8. **T14.** A bateria existente continua a passar sem remover ou enfraquecer testes.
   O guião local indica para cada documento como comparar o resultado com T1–T13
   e registar diferenças fora do repositório.

## Riscos

| Risco | Probabilidade | Mitigação |
| --- | --- | --- |
| Confundir prazo com vigência ou confirmação com aplicabilidade, risco central | Alta | Separar os campos e testar as datas de fronteira e a falta de prova. |
| Perder a ligação entre texto revisto e original | Média | Guardar intervalos e ambas as numerações de página. Exigir revisão antes da publicação. |
| Alterar uma consulta histórica ao editar a fonte | Média | Fixar o conteúdo e as relações de cada versão e repetir T12 após a edição. |
| Expor um documento restrito através do catálogo | Média | Aplicar as permissões herdadas e testar referências indiretas em T13. |

## Rollback

- **F e E.** Suspender novas publicações e retirar as novas rotas. Conservar as
  versões publicadas para auditoria. O catálogo v1.7 continua disponível.
- **D, C e B.** Retirar os serviços de competência, as regras e o gerador de
  propostas pela ordem inversa. Preservar os documentos e segmentos anteriores.
- **A.** O regresso à revisão base remove as tabelas e colunas novas e perde
  o respetivo conteúdo. Ensaiar a reversão em base descartável. Antes de uma
  reversão com dados persistidos, salvaguardar e verificar as novas versões.

## Limitações

A revisão humana continua necessária, em particular para tabelas extraídas
fora de ordem. Os subconjuntos que dependem do regulamento consolidado das
propinas, da regulamentação do artigo 11.º-A ou da data de aprovação do
regulamento dos serviços ficam assinalados como não avaliáveis enquanto
faltar a respetiva prova. O guião local não substitui a conferência do investigador.

## Questões em aberto

O investigador aprovou os cinco pontos em 24-12-2026. Não há decisões
pendentes neste momento. A dissertação mantém-se em modo de leitura.

| N.º | Decisão aprovada | Consequência |
| --- | --- | --- |
| 1 | Usar o artigo e subdividir por número quando o âmbito, a vigência ou o efeito mudem. O sistema propõe a divisão e o gestor confirma. | A secção 4.6.2 descreve introdução manual. A divisão assistida exige esclarecer a redação, mantendo a confirmação humana. |
| 2 | Sem início comprovado, atribuir `unverified`. Admitir prova de competência expressa com a reserva registada. | A disposição não fundamenta uma afirmação normativa enquanto faltar a data. |
| 3 | Se dois serviços cobrirem individualmente todo o pedido, usar `documented_several_services`. | Evita escolher arbitrariamente um serviço. O capítulo 4 precisa de distinguir este empate da competência repartida. |
| 4 | Uma substituição documentada em efeito (`replaces`) retira a anterior de vigor. Uma alteração (`amends`) mantém ambas e dá precedência à alteração. Uma remissão (`refers_to`) exige prevalência expressa. | A precedência exige relação em efeito e autoridade documentada. A data mais recente, por si só, não decide. |
| 5 | Em avisos e calendários sem início explícito, usar a publicação ou assinatura. | Para leis e regulamentos, exigir início comprovado documentalmente. |

## Documentação a atualizar

No fecho, atualizar o [núcleo documental](../../document-core.md), o
[esquema de dados](../../database.md), as [permissões](../../institutional-access.md)
e o [estado do projeto](../02-current-state.md). Acrescentar o guião de
conferência local e o relatório de verificação. Manter os documentos reais
e os resultados da conferência fora do repositório.

## Plano de verificação

Na abertura, aplicar o controlo de documentação. Na implementação, correr
os testes focados de cada bloco e os [controlos de backend e migração](../03-quality-gates.md)
numa base isolada, sem serviços externos, credenciais de fornecedor ou documentos reais.
Incluir os casos sem intervenção, sem prova para um dos tipos, com factos em falta,
com relação de efeito futuro e com tentativa de publicar um rascunho.

O [modelo do relatório](../05-verification-template.md) orienta o registo da verificação. O relatório deve identificar
a data e o SHA, ligar cada critério ao teste executado, comparar com a Fase 0,
indicar os passos omitidos e registar separadamente a entrega do guião.
