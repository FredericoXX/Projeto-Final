# Momento 8 — Pesquisa por disposição e acesso

## Identificação

| Campo | Valor |
| --- | --- |
| Momento | 8 · Fase 2 do desenvolvimento |
| Estado | Aprovado pelo investigador e implementado localmente em 24-12-2026. [Verificação técnica](../../relatorios/moment-08-verification.md). |
| Base | `main` · `3658171ad122b9f1603fa73c10276bf37a3df9a5` (merge do Pull Request #71) |
| Ramo | `feat/moment-08-phase-2` |
| Divisão em Pull Requests | Não decidida |
| Referências | Dissertação, capítulo 4 (§§ 4.4 e 4.6), e matriz de requisitos da Fase 0 |
| Requisitos | REQ-02, REQ-07 e REQ-10, na parte da pesquisa e do acesso |

## Problema

- A pesquisa devolve segmentos do documento e filtra pelas datas do documento.
  Uma norma fora de vigor desaparece sem explicação, e um artigo caducado passa
  se o documento não tiver datas.
- Um estudante vê como `applicable` uma norma já substituída, quando a substituta
  é de acesso restrito, porque a relação é retirada antes de avaliar a vigência.
- Não existe acesso sem conta. No código, a ausência de papel dá acesso a todos
  os documentos sem restrição, que são internos.
- A data de referência é UTC. Em Cabo Verde, o dia muda uma hora mais cedo.

## Objetivo

Entregar ao futuro diagnóstico disposições inteiras, com proveniência, vigência e
motivo, limitadas ao que o requerente pode ver.

## Estado atual relevante

As disposições, relações e configurações imutáveis vêm do [Momento 7](moment-07.md).
O [método lexical](../../../backend/app/retrieval/lexical.py) é o único ativo.

## Invariantes tocadas

O §1 da [constituição](../01-project-constitution.md) foi alterado, com
autorização, para distinguir a sessão pública da sessão autenticada. Aplicam-se
também os §§ 2 a 4.

## Âmbito

- Marca pública por documento e contexto de acesso explícito.
- Sessão pública sem conta, com código aleatório, guardado em resumo, e prazo.
- Pesquisa lexical sobre fragmentos do texto confirmado, criados na publicação.
- Vigência assinalada em cada resultado, com as substitutas e alterações visíveis.
- Tratamento neutro da substituta restrita, na pesquisa e em `evaluate`.
- Registo interno das recusas efetivas de acesso.
- Fuso horário por instituição.

## Fora do âmbito

`/ask`, `/decide` e `/retrieval/search`, o método de pesquisa, o diagnóstico, a
política, a composição de respostas, os ecrãs e as conversas públicas guardadas.
A precedência entre resultados passa para a Fase 3, porque exige saber se tratam
da mesma questão. A dissertação mantém-se em modo de leitura.

## Restrições

Preservar os contratos e testes existentes. Se um teste anterior tiver de mudar,
parar e mostrar qual. Usar só dados fictícios e bases isoladas. Commit, push e
Pull Request dependem de um novo pedido do investigador.

## Requisitos e fases

A matriz da Fase 0 (`phase-0-c1fdfa5.md`) atribui à Fase 2 três requisitos. O plano
apresentado indicava REQ-02 e REQ-10 e referia REQ-01 e REQ-12 como preparação.
A comparação acrescentou o REQ-07. Não alterou o âmbito aprovado, porque a
pesquisa já previa devolver a disposição, a versão, as datas e o âmbito.

| Requisito | Fases na matriz | Contributo desta fase | O que falta |
| --- | --- | --- | --- |
| REQ-02 · Proveniência, vigência e precedência | 1, 2 e 3 | Disposição autorizada inteira, com estado e motivo, inclusive fora de vigor | Precedência entre resultados (3) |
| REQ-07 · Resposta fundamentada | 2, 5 e 6 | Cada resultado identifica disposição, versão, páginas, datas e âmbito | Ligar cada afirmação à fonte (5) e apresentá-la (6) |
| REQ-10 · Autorização e divulgação | 2, 4, 5, 6 e 8 | Âmbito público explícito, sessões, fontes, erros e registos verificados com marcadores fictícios | POL-00 (4), controlo da saída (5), ecrãs (6) e verificação final (8) |
| REQ-01 · Contexto do pedido | 3 e 6 | Não atribuído a esta fase. Fica disponível a data de referência no fuso da instituição | Origem da data e dos factos |
| REQ-12 · Reconstrução segura | 1, 5, 7 e 8 | Não atribuído a esta fase. A resposta indica a versão da configuração | Registo completo da decisão |

## Correspondência com o capítulo 5

Aprovada pelo investigador quanto à secção 5.4.1. Serve de plano de trabalho e
não altera a dissertação.

| Secção | Conteúdo desta fase |
| --- | --- |
| 5.2.2 · Authentication and Session Handling | Sessão pública e sessão autenticada |
| 5.2.3 · Decision and Evidence Logging | Registo de recusas e versão da configuração |
| 5.3.3 · Validity and Precedence Metadata | Estado e motivo por disposição, substituta restrita e fuso horário |
| 5.3.4 · Embedding and Indexing | Fragmentos do texto confirmado. Não há vetores densos |
| 5.4.1 · Search and Filtering | Pesquisa por disposição e filtros de acesso por papel e público |
| 5.4.3 · Source Presentation | Dados de proveniência devolvidos. A apresentação é da Fase 6 |
| 5.8.1 · Unit and Integration Tests | Testes desta fase |

A secção 5.5.2 trata da autorização dos dados da API institucional, e não dos
filtros documentais por papel.

## Fases

| Bloco | Alteração | Critério de paragem |
| --- | --- | --- |
| A · Acesso | `is_public` e contexto público ou autenticado | O público não vê documentos sem marca. |
| B · Sessão pública | Instituição do servidor, código em resumo e prazo | As sessões inválidas recebem a mesma recusa. |
| C · Pesquisa | Fragmentos na publicação e resultados por disposição | Um artigo dividido aparece uma vez e inteiro. |
| D · Vigência | Estado por resultado, cadeias, substituta restrita e fuso | As fronteiras de datas passam na pesquisa e em `evaluate`. |
| E · Verificação | Testes, controlos, documentação e relatório | Os controlos de backend e migração passam. |

## Critérios de aceitação

1. A mesma pergunta sobre um documento interno devolve conteúdo ao funcionário e
   nada ao estudante nem ao público.
2. Um documento sem restrição e sem marca pública é visível às contas e invisível
   ao público.
3. Uma disposição fora de vigor é devolvida com estado e motivo, na véspera, no
   próprio dia e com data em falta.
4. Uma norma substituída vem com a substituta visível, incluindo cadeias. Se esta
   for restrita, aplica-se a decisão 3.
5. Um artigo dividido em fragmentos aparece uma só vez, inteiro, com versão,
   localizador e páginas.
6. Marcadores fictícios de outra instituição ou de acesso restrito não aparecem em
   respostas, erros nem logs.
7. Uma sessão pública expirada, inventada ou de outra instituição é recusada da
   mesma forma. O cliente não consegue indicar a instituição.
8. Retirar a marca pública ou o acesso tem efeito imediato, mesmo em versões já
   publicadas.
9. `/ask`, `/decide` e `/retrieval/search` mantêm o comportamento, sem alterar
   testes existentes.
10. A migração sobe, desce e volta a subir sem perder dados anteriores, e passam
    os controlos de backend.
11. Uma configuração sem fragmentos é distinguida de uma pesquisa sem resultados,
    e o procedimento de nova publicação funciona.
12. A data de referência muda à meia-noite de `Atlantic/Cape_Verde`.

## Riscos

| Risco | Probabilidade | Mitigação |
| --- | --- | --- |
| Revelar uma fonte restrita por um código, uma relação ou um registo, risco central | Média | Reutilizar um motivo já existente e comparar a resposta com a de uma norma por verificar. |
| Tratar o público como conta sem papel | Média | Tipos distintos para público e conta, com testes próprios. |
| Interpretar falta de índice como falta de evidência | Média | Responder `503` e documentar a nova publicação. |
| Uso abusivo do acesso sem conta | Média | Acesso desligado por omissão. A limitação de pedidos pertence à instalação. |

## Rollback

Deixar `PUBLIC_INSTITUTION_ID` vazio desliga o acesso público sem alterar código.
O regresso a `b712ad507ed3` elimina fragmentos, sessões, recusas, marcas públicas e
fusos horários. As configurações publicadas mantêm-se, sem a chave `is_public`.
Ver o [esquema](../../database.md).

## Limitações

- Quem puder consultar várias datas em `evaluate` ou em `/evidence/search` vê a
  norma passar de `applicable` a `unverified`. Nenhuma resposta indica a causa, mas
  a mudança é observável. O público não pode escolher a data.
- Comparar versões da configuração em `evaluate`, para a mesma data, também pode
  mostrar essa mudança.
- Variar os factos ou os tipos de intervenção também pode mostrar que existe algo
  não visível. Ver a [divulgação indireta](../../institutional-access.md#divulgação-indireta).
- `not_documented` não distingue ausência de prova, prova insuficiente e prova
  restrita. Ver a dependência do Momento 9, abaixo.
- `evaluate` pode afirmar vários serviços, ou um só, sem assinalar uma incerteza. Ver as
  questões D1 e D2, abaixo.
- Um artigo muito longo pode esgotar os 100 fragmentos candidatos e ocultar outras
  disposições. Num ensaio fictício, aconteceu com 600 linhas e não com 400.
- `/ask`, `/decide` e `/retrieval/search` continuam a usar a data UTC.
- Em Windows, dois carregamentos simultâneos podem falhar. O problema já existe na `main`.
  Ver o [relatório](../../relatorios/moment-08-verification.md#falha-intermitente-em-windows).
- Não há limite de pedidos nem prazo de conservação das recusas registadas.
- A conferência dos sete documentos reais continua pendente.

## Questões em aberto

O investigador aprovou as cinco decisões em 24-12-2026.

| N.º | Decisão aprovada | Concretização |
| --- | --- | --- |
| 1 | Uma instituição por instalação pública, definida no servidor. Sem configuração válida, acesso desativado. | `PUBLIC_INSTITUTION_ID` recebe o UUID. O código da instituição pode ser alterado e reutilizado, pelo que não serve de referência segura. |
| 2 | Pesquisa lexical sobre fragmentos do texto confirmado, criados na publicação. | Uma disposição que caiba no limite de segmento fica num só fragmento. As maiores usam a divisão existente. |
| 3 | `unverified` com motivo neutro, na pesquisa e na avaliação. | Usa `unverified_evidence`, já existente, e apresenta `evidence_status` coerente. |
| 4 | Autorizar antes de pesquisar. Registar a decisão e o fundamento de uma recusa efetiva, sem procurar nem identificar conteúdo vedado. | Tabela `access_refusals`. |
| 5 | Fuso por instituição, UTC por omissão. | `institutions.timezone`, com nomes IANA. |

**POL-00.** Exige saber se um elemento necessário está vedado. A pesquisa não produz
essa informação, por causa da decisão 4. A sua origem, o mecanismo e o contrato
definem-se no desenho do diagnóstico (Momento 9, Fase 3). A via autorizada a indicar pertence à Fase 4. Ver
[Recusas e POL-00](../../institutional-access.md#recusas-e-pol-00).

## Decisões após as revisões independentes

O investigador autorizou em 24-12-2026 a correção de R1, R2, R3, R5 e R6. A primeira
correção de R2 criou um quinto estado de competência, `unverified`, que não estava
aprovado. Depois da segunda revisão, decidiu em 24-12-2026 (Cabo Verde):

| Ponto | Decisão |
| --- | --- |
| R2 · Competência | Opção C. O quinto estado foi removido. Mantêm-se `not_applicable`, `not_documented`, `documented_one_service` e `documented_several_services`. |
| R2 · Mudança face à Fase 1 | Uma segunda prova visível, por verificar e relevante impede afirmar um serviço único. Na Fase 1 era ignorada, o que apresentava como certa uma conclusão que essa prova podia alterar. |
| R2 · Motivo e provas | `missing_proof`, sem apresentar a prova visível em `evaluate`. O gestor continua a consultar as provas na [versão publicada](../../provision-review.md) e na revisão das disposições. |
| R1 · Relações restritas | Só afetam a norma visível se puderem aplicar-se ao pedido. A falta de informação não as afasta: uma alteração sem data, ou com a relação por verificar, deixa a norma `unverified`. |
| R1 · Substituições | Mantém-se a regra da Fase 1. Uma substituição documentada e em efeito retira a anterior de vigor, seja qual for o âmbito da substituta. É uma substituição integral; uma mudança parcial regista-se como `amends`. |
| Entradas restritas por verificar | Regra alterada em 25-12-2026, por decisão expressa do investigador no [Momento 9](moment-09.md#decisões-q1-a-q5). Uma entrada de competência restrita, relevante e por verificar passa a impedir um serviço único. As visíveis mantêm a regra em `evaluate`. |
| Provas com início futuro | Regra alterada em 25-12-2026, por decisão expressa do investigador no [Momento 9](moment-09.md#p1-e-p2--dúvidas-e-datas-de-início). Uma prova por verificar que só vigora depois do dia do pedido deixa de impedir um serviço único, como já acontecia com uma já terminada. |
| Divulgação indireta | Canais: factos, datas, versões e tipos de intervenção do pedido. Risco aceite só para o protótipo. O seu tratamento é condição anterior à disponibilização pública. |
| R4 | Limitação documentada, sem alterar a pesquisa. |

**Revisão final.** Encontrou um problema impeditivo em R2, I1. O investigador autorizou a
correção local em 24-12-2026 (Cabo Verde), sem alterar os quatro estados, e o registo de D1
e D2 para o Momento 9. A [correção](../../relatorios/moment-08-verification.md#correção-de-i1)
está aplicada e foi confirmada por uma revisão independente das diferenças.

As regras estão no [núcleo documental](../../document-core.md) e os resultados no
[relatório](../../relatorios/moment-08-verification.md#correções-após-as-revisões-independentes).

## Dependência obrigatória do Momento 9

Textos aprovados pelo investigador em 24-12-2026 (Cabo Verde).

Quando a única prova de competência é restrita, `evaluate` devolve `not_documented`, tal
como quando não existe prova. O mesmo valor cobre a prova relevante mas insuficiente
para afirmar a competência única de um serviço. O investigador aceitou este
comportamento a título provisório.

O desenho do diagnóstico, no Momento 9 (Fase 3), tem de definir como distinguir
internamente prova restrita, prova por verificar e prova inexistente, bem como o
mecanismo e o contrato através dos quais a informação necessária será disponibilizada à
futura política de decisão, em particular a POL-00.

A solução deve preservar o princípio de autorização antes da pesquisa, não confundir
recusas efetivas de autorização com insuficiência documental e não revelar informação
restrita ao requerente.

A aplicação de POL-00 pertence à Fase 4. O plano do Momento 9 não pode ser aprovado sem
uma decisão fundamentada sobre esta dependência.

### Critério de aceitação do Momento 9

Para pedidos equivalentes, o diagnóstico distingue internamente, quando sustentado por
informação admissível, prova restrita, prova por verificar e prova inexistente.

A informação disponibilizada à futura política de decisão deve permitir aplicar POL-00
sem confundir ausência ou insuficiência documental com uma recusa efetiva de
autorização.

Os resultados acessíveis ao requerente não devem revelar conteúdo, identificadores ou
metadados restritos, nem indicar injustificadamente a existência de provas ou serviços
não autorizados.

Os testes devem abranger contas autorizadas, contas não autorizadas e sessões públicas,
incluindo situações em que não existe informação suficiente para estabelecer a causa da
insuficiência de prova.

Os riscos de divulgação indireta já identificados devem permanecer documentados e ser
avaliados antes da disponibilização pública.

A aplicação efetiva de POL-00 e a validação das respetivas ações pertencem à Fase 4.

### Questões obrigatórias D1 e D2

Objetivos validados pelo investigador em 25-12-2026 (UTC), com condições. O plano do
Momento 9 tem de resolver estas questões.

A identificação das condições e o contrato de informação com a política pertencem ao
Momento 9 (Fase 3). A seleção efetiva das ações pertence à Fase 4. Os quatro estados de
competência aprovados mantêm-se. Qualquer proposta de alteração do contrato é
apresentada previamente para aprovação.

**D1 · Distribuição das competências.** O requerente vê prova do serviço A para um tipo
de intervenção e do serviço B para outro. Uma prova restrita mostra que A cobre ambos.
Hoje, o estudante recebe `documented_several_services` e o funcionário
`documented_one_service`.

Critérios de aceitação:

1. O diagnóstico distingue a distribuição de competências sustentada pela evidência
   admissível da possibilidade de estabelecer uma conclusão definitiva sobre a
   competência de um ou vários serviços.
2. Reconhece a incerteza quando esta for sustentada por informação admissível. Não
   presume a existência de provas restritas, não pesquisa conteúdo não autorizado e não
   revela informação vedada.
3. Os testes distinguem:
   - competência única;
   - competência repartida, em que cada serviço cobre só parte das intervenções;
   - empate entre serviços integralmente competentes;
   - impossibilidade de estabelecer uma conclusão.
4. No caso descrito, os testes confirmam que a informação acessível ao estudante não
   contém conteúdo, identificadores ou metadados da prova restrita, nem indica que ela
   existe.

**D2 · Factos em falta e provas por verificar.** Hoje, `evaluate` pode devolver
`documented_one_service` quando a entrada do segundo serviço está marcada como
`unverified` no catálogo, ou quando a segunda prova depende de um facto que o pedido não
indica.

Critérios de aceitação:

1. O diagnóstico distingue:
   - factos materiais em falta que o requerente pode esclarecer;
   - provas documentais por verificar;
   - ausência de prova;
   - restrições de autorização, quando sustentadas por informação admissível.
2. Quando um facto em falta puder alterar a conclusão sobre a competência, o diagnóstico
   identifica esse facto e avalia as consequências das respostas plausíveis.
3. Uma prova irrelevante para o pedido não invalida uma competência demonstrada.
4. Uma prova relevante, mas não confirmada, não é tratada automaticamente como
   inexistente.
5. Os testes incluem um caso para cada uma das quatro situações do critério 1, um facto
   em falta que altera a conclusão e outro que não a altera.

## Documentação a atualizar

[Constituição §1](../01-project-constitution.md), [estado atual](../02-current-state.md),
[núcleo documental](../../document-core.md), [esquema](../../database.md),
[permissões](../../institutional-access.md), [guião](../../provision-review.md) e
`.env.example`.

## Plano de verificação

[Controlos de backend, migração e documentação](../03-quality-gates.md), em bases
descartáveis, com comparação com a base `3658171`. O frontend não é alterado.
O relatório segue o [modelo](../05-verification-template.md).
