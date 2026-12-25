# Momento 9 — Diagnóstico do pedido e da evidência

Plano aprovado sem alterações pelo investigador em 25-12-2026 (01:50 UTC), com as cinco
decisões recomendadas, e implementado localmente. A [verificação](../../relatorios/moment-09-verification.md)
indica os resultados. As diferenças face ao plano estão em [Ajustes durante a implementação](#ajustes-durante-a-implementação).

Uma revisão independente encontrou problemas a corrigir. O investigador autorizou as
correções em 25-12-2026 (03:01 UTC). As [decisões após a revisão](#decisões-após-a-revisão-independente)
prevalecem sobre as secções anteriores, onde forem diferentes.

## Resumo e decisões aprovadas

O Momento 9 produz um registo estruturado do que se sabe sobre um pedido e a sua evidência. A futura política lê esse registo. O diagnóstico não escolhe nem sugere ações.

| N.º | Decisão | Solução aprovada | Consequência |
| --- | --- | --- | --- |
| 1 | D1: como distinguir a distribuição das competências da certeza da conclusão | Manter os quatro estados e juntar-lhes uma base: distribuição, conclusão estável ou em aberto, e lacunas | O estudante do caso D1 continua a ver competência repartida. Nada indica que existe uma prova restrita. |
| 2 | D2: quando se pode registar um serviço único | Só quando nenhuma resposta plausível e nenhuma prova visível por verificar o puder alterar | Há menos encaminhamentos, mas nenhum assenta numa dúvida conhecida. Afasta-se da letra do § 4.3.4 da dissertação ([contradição B](#contradições-encontradas)). |
| 3 | De onde vem a informação para POL-00 | De um registo de acesso separado do diagnóstico, preenchido só com recusas efetivas | Uma lista vazia ou `not_documented` nunca se transforma em recusa. |
| 4 | Alterar o contrato de publicação | Acrescentar procedimentos, factos e assuntos reservados, com uma migração reversível | É preciso publicar de novo a configuração para a poder diagnosticar. |
| 5 | Guardar o diagnóstico na base de dados | Só na Fase 5, com a decisão. Nesta fase é devolvido com as versões, sem rota HTTP | A falha técnica é um resultado próprio e fica no log. Ainda não há histórico consultável. |

## Identificação

| Campo | Valor |
| --- | --- |
| Momento | 9 · Fase 3 do desenvolvimento |
| Estado | Aprovado, implementado, revisto e corrigido em 25-12-2026 (UTC). Commit e Pull Request autorizados. Falta conferir P1 e P2 e autorizar a integração |
| Base analisada | `main` · `330b12318a42b129bfc374795354ceb4a93b08f2` (merge do Pull Request #72) |
| Base atual | `97f600eefb0a2cc28ec910f0c34efb88c43c4d1d` (merge do Pull Request #75) |
| Ramo | `feat/moment-09-phase-3`, local; a junção está em `feat/moment-09-base-97f600e`, também local |
| Divisão em Pull Requests | Um só, salvo indicação contrária |
| Referências | Dissertação, §§ 3.7.1, 4.2 a 4.4 e 4.6, e apêndice B; Momento 8; matriz da Fase 0 |

## Problema

- A pesquisa entrega disposições com vigência, mas nada regista que afirmações apoiam, que factos faltam ou que conflitos existem.
- `evaluate` exige que quem consulta já indique o assunto, os factos e os tipos de intervenção.
- `not_documented` cobre quatro situações diferentes: prova ausente, por verificar, dependente de um facto e restrita.
- `evaluate` pode afirmar um serviço único apesar de uma dúvida visível (D2).

Reproduzi estes casos com as regras da `main` e dados fictícios, sem alterar o repositório:

| Caso | Resultado atual |
| --- | --- |
| D1, estudante | `documented_several_services`, igual em todos os campos com e sem a prova restrita |
| D1, funcionário | `documented_one_service`, serviço A |
| D2, entrada de B por verificar | `documented_one_service`, serviço A, sem aviso |
| D2, B depende de um campus não indicado | `documented_one_service`, serviço A, sem aviso |
| A provado nas fases 2 e 3, fase não indicada | `not_documented` |
| Só A é visível e existe uma prova restrita de B | `not_documented`, igual à ausência de prova |
| DC4c com os três documentos avaliados em conjunto | Precedência `unverified`; o apêndice B espera `established` |
| DC4c, só o aviso de 15 de setembro e o calendário | Precedência `established` |

## Objetivo

Produzir, para um pedido, uma data e um requerente, o registo da tabela 13 da dissertação: cinco dimensões e dados complementares, cada valor com a sua base. Os casos DC1 a DC7, com modelos simulados, têm de dar os valores do apêndice B.

## Requisitos abrangidos

| Requisito | Contributo desta fase | O que falta |
| --- | --- | --- |
| REQ-01 · Contexto | Domínio, procedimento, data e sua origem, factos observados, declarados ou desconhecidos | Ecrãs e fontes de factos (6) |
| REQ-02 · Vigência e precedência | Precedência só entre disposições da mesma questão | Conferência dos sete documentos reais |
| REQ-03 · Conflito | Conflito ausente, aparente, resolvido ou por resolver, com as duas fontes | Apresentação (5) |
| REQ-04 · Suficiência | Apoio por afirmação, lacuna e quem a pode suprir | Avaliação E1 |
| REQ-05 · Ambiguidade | Factos em falta e apoio sob cada resposta plausível | Escolha e redação da pergunta (4 e 5) |
| REQ-09 · Serviço competente | Tipos de intervenção e competência, com a base de D1 e D2 | Encaminhamento (4 e 5) |
| REQ-10 · Autorização | Registo de acesso para POL-00 e testes de não divulgação | Aplicação de POL-00 (4) e controlo da saída (5) |
| REQ-15 · Respostas delimitadas | Utilidade, segurança e reconhecimento | Regras (4) |
| REQ-11 e REQ-12 | Preparação: aceita um facto fictício autorizado (DC6) e indica as versões usadas | Adaptador (6) e registo completo (5) |

## Decisões fundamentadas

### 1. D1 · Distribuição das competências

O valor de competência mantém os quatro estados aprovados. A base que o acompanha tem três campos novos:

| Campo | Valores | Significado |
| --- | --- | --- |
| `distribution` | `single`, `split`, `tied`, `partial`, `none`, `undetermined` | Como a evidência admissível distribui os tipos de intervenção |
| `conclusion` | `settled`, `open` | Se algum elemento admissível por esclarecer pode alterar o valor ou a repartição entre serviços |
| `gaps` | Lista | O que falta e que efeito teria |

`settled` quer dizer «nenhum elemento admissível por esclarecer altera este valor nem a [repartição entre os serviços](#c3a--repartição-que-depende-de-um-facto)». Não quer dizer «não existe outra prova».

| Situação | Valor | Distribuição | Conclusão |
| --- | --- | --- | --- |
| Competência única | `documented_one_service` | `single` | `settled` |
| Repartida: A trata o ato, B a determinação | `documented_several_services` | `split` | `settled` |
| Empate: A e B tratam, cada um, tudo | `documented_several_services` | `tied` | `settled` |
| Falta prova para um dos tipos | `not_documented` | `partial` | `open` |
| Nenhuma prova visível | `not_documented` | `none` | `open` |
| Causa por estabelecer | `not_documented` | `undetermined` | `open` |

**No caso D1**, o estudante obtém `split` e `settled`; o funcionário, `single` e `settled`. A diferença é aceitável. O estudante não é encaminhado para um serviço errado e o seu registo é igual ao que teria sem a prova restrita.

**Alternativas rejeitadas:**

- Marcar o caso do estudante como `open`. A dúvida só existiria quando há prova restrita, e por isso revelava-a.
- Um quinto estado. Já foi recusado no Momento 8.
- Alterar `evaluate`. O contrato foi aprovado há pouco e dois casos de teste existentes fixam o comportamento de D2.

### 2. D2 · Factos em falta e provas por verificar

O diagnóstico volta a aplicar a regra de competência existente a cada resposta plausível e, à parte, a cada conjunto de provas visíveis por verificar que possa vir a ser confirmado. Depois compara os resultados.

| Resultado da comparação | Valor registado |
| --- | --- |
| Todas as hipóteses dão o mesmo serviço único | `documented_one_service`, `settled` |
| Todas as respostas plausíveis dão os mesmos vários serviços, mas uma prova por verificar pode mudar isso, ou a repartição entre eles varia | `documented_several_services`, `open` |
| Outro caso | `not_documented`, `open`, com as lacunas e o resultado de cada resposta |

A regra é mais exigente para o serviço único porque só esse valor permite `ESCALATE` (POL-02).

**Exemplo.** A trata a matrícula em todos os campus. B trata-a só no Campus Norte. O pedido não indica o campus.

| Resposta plausível | Competência |
| --- | --- |
| Norte | A e B, em empate |
| Sul | Só A |

O valor é `not_documented`, `open`, com o facto `campus` e as duas consequências. Se B só tratasse de propinas, o campus não mudaria nada e o valor seria `documented_one_service`.

**Respostas plausíveis.** São as opções que a instituição configurar para o facto, mais os valores que constem do âmbito das disposições e competências visíveis. As opções contam mesmo que nenhuma prova visível use o facto (I1). A publicação exige opções para todos os valores dos âmbitos. Se, ainda assim, não existirem, avalia-se também a hipótese de o valor ser outro. No apoio às afirmações, um conjunto que não se possa delimitar dá `undetermined`, como na dissertação. Os valores de fontes restritas nunca entram. Com vários factos em falta, avaliam-se as combinações até um [limite técnico](#ajustes-durante-a-implementação). Acima dele, a conclusão fica `open`.

**Pergunta ao requerente.** Cada facto é avaliado também isoladamente, como pede o § 4.4 da dissertação. Se só dois factos juntos permitissem responder, nenhum justifica por si uma pergunta.

### 3. Prova restrita, por verificar e inexistente

| Situação | Quando se regista | Onde | Código |
| --- | --- | --- | --- |
| Facto em falta | Uma prova visível depende de um facto que o pedido não indica | Diagnóstico | `missing_fact` |
| Prova por verificar | A entrada ou a disposição é visível, relevante e está por verificar | Diagnóstico | `unverified_proof` |
| Ausência de prova | Não há prova admissível para esse tipo e assunto | Diagnóstico | `absent_proof` |
| Causa por estabelecer | A conclusão não se sustenta e nenhuma causa visível o explica | Diagnóstico | `undetermined` |
| Restrição | Houve uma recusa efetiva de autorização | Registo de acesso | Fundamento da recusa |

Três regras delimitam estas situações:

1. `absent_proof` descreve a evidência admissível. Não afirma que a instituição não tenha outra prova.
2. O sistema não verifica se há provas restritas para explicar uma ausência. Contá-las seria procurar conteúdo vedado.
3. Uma entrada do catálogo sem disposição de origem não é uma prova por verificar. Não prova nada e continua excluída.

**Caso já aprovado no Momento 8.** Quando uma prova restrita impede afirmar que A é o único serviço, o valor é `not_documented`. O diagnóstico regista então `undetermined`, sem serviços nem provas. A resposta ao requerente tem de ser igual à de uma ausência de prova. Este código é interno, e quem lesse o diagnóstico poderia estranhá-lo. Por isso não há rota que o devolva.

### 4. Contrato com a futura política

A política recebe dois objetos separados, como nos §§ 4.2 e 4.6.4 da dissertação.

**Diagnóstico.** Contém os campos da tabela 13, a base de cada valor e as versões. Não contém condições derivadas, regras ou ações. A base da competência explica o valor e não é uma nova entrada das regras: POL-02 continua a ler só os quatro estados.

**Registo de acesso.** Só para POL-00:

| Campo | Valores | Regra |
| --- | --- | --- |
| `needed_item_unauthorized` | `yes`, `not_established` | `yes` exige uma recusa efetiva. Não existe `no`, porque o sistema não pode garantir que nada está vedado. |
| `separable_answer` | `yes`, `no`, `undetermined`, `not_applicable` | Indica se há uma afirmação sustentada só por fontes admitidas e não ligada à recusa. |
| `refusals` | Lista | Fundamento e afirmações afetadas, sem o recurso nem o seu identificador |

Há três fundamentos possíveis para uma recusa:

| Fundamento | Exemplo | Origem |
| --- | --- | --- |
| Referência direta | A conta indica uma disposição que não pode ver | Já existe em `evaluate` |
| Assunto reservado | «Qual é a situação de matrícula da minha colega?» | Lista publicada pela instituição, com os papéis autorizados |
| Fonte institucional | A fonte de registos recusa o acesso | Resultado `ACCESS_DENIED`, já existente. Simulado nesta fase |

O modelo de linguagem só indica se o pedido cabe num assunto reservado. É o backend que decide o acesso, antes da pesquisa. As designações dos assuntos têm de poder ser públicas e não podem descrever documentos restritos.

| O que aconteceu | POL-00 pode aplicar-se? |
| --- | --- |
| Pesquisa sem resultados, `not_documented` ou fonte desativada | Não |
| Prova restrita que altera a conclusão sem o requerente a ter pedido | Não. O motivo interno é `undetermined`. |
| Pedido dos dados de outro estudante | Sim |

A via autorizada a indicar e a escolha da ação ficam para a Fase 4.

### 5. O que decidem as regras e o que estima o modelo

| Valor | Quem o produz |
| --- | --- |
| Vigência, precedência e competência | Regras existentes |
| Âmbito, procedimento, tipos de intervenção, afirmações e interpretações | Modelo, só com códigos publicados na configuração |
| Factos declarados | Modelo, com o excerto do pedido. O backend confirma que o excerto existe. |
| Apoio do texto a cada afirmação | Modelo propõe; as regras retiram o apoio de fontes fora de vigor ou por verificar |
| Conflito | Modelo indica afirmações incompatíveis; as regras classificam o conflito |
| Fornecimento seguro do facto | Configuração da instituição |
| Apoio dependente da resposta | Regras, a partir do apoio sob cada resposta |
| Utilidade, segurança, reconhecimento e dispensa do serviço | Modelo, com base registada |

Uma saída inválida, uma fonte desconhecida ou um código fora da configuração é uma falha técnica. Não é corrigida nem convertida em `ABSTAIN`.

**Precedência.** Compara-se por afirmações incompatíveis e não por todos os documentos encontrados. No DC4c, o aviso de 30 de setembro concorda com o calendário. Hoje, só por estar no conjunto, impede reconhecer a precedência sobre o aviso de 15 de setembro.

## Ajustes durante a implementação

Nenhum altera as decisões aprovadas.

| Ajuste | Razão |
| --- | --- |
| Avaliar todos os conjuntos de provas por verificar, e não só todas confirmadas | A enumeração mostrou casos em que confirmar só uma prova dá um serviço único e confirmar todas volta a dar vários |
| Limite de 256 avaliações, em vez de 64 combinações de respostas | O limite passa a contar também os conjuntos de provas. É uma escolha técnica e não o resultado de uma medição |
| Até 20 disposições por interpretação, sem as que os factos conhecidos situam noutro caso | Com 5, um calendário fictício de oito linhas perdia fases. A resposta em falta passaria por resposta sem apoio. É também uma escolha técnica, a rever na Fase 8 |
| Regras da competência num ficheiro próprio | Separar as duas regras puras |

## Decisões após a revisão independente

As correções são locais. Os quatro estados, as rotas e a dissertação não mudam. O esquema
do diagnóstico passa a `diagnosis_v2`, porque os mesmos campos têm agora regras diferentes.

### Problemas corrigidos

| Ponto | Regra |
| --- | --- |
| I1 · Factos em falta | O serviço único é também avaliado com cada opção configurada dos factos em falta, mesmo que nenhuma prova visível os use. Foi escolhida a alternativa A1. Os valores de fontes restritas continuam fora |
| I2 · Grafia | «Norte» e «norte» são o mesmo valor. Só se ignoram maiúsculas, espaços repetidos e a composição Unicode. Não há equivalências por semelhança: «Março» e «Marco», ou «1» e «1.ª», são diferentes. Um valor observado fora das opções fica registado, mas conta como desconhecido |
| I3 · Registo neutro | Se a salvaguarda das provas restritas alterar o resultado de alguma resposta, o registo inteiro é `undetermined`, sem cobertura, resultados ou lacunas que denunciem a causa |
| Q4 · Respostas por delimitar | Sem opções configuradas nem hipóteses no pedido, o apoio é `undetermined`, salvo se uma resposta já o garantir. A ambiguidade é `material` e não se geram alternativas |

A tabela 13 da dissertação só admite dois valores de ambiguidade. Por isso, `undetermined`
aplica-se ao apoio dependente da resposta, e não à ambiguidade.

### Critérios de publicação

Só se aplicam a configurações com procedimentos. O [código](../../../backend/app/services/fact_values.py)
exige que:

1. cada facto e valor do âmbito de uma disposição conste das opções de um procedimento;
2. os do âmbito de um serviço, e da disposição que o prova, constem de todos os
   procedimentos com o seu assunto;
3. as opções, os âmbitos e os assuntos usem uma só grafia.

Uma publicação que não cumpra é recusada com 422. Só o gestor, que já vê as fontes,
recebe o código do facto. A verificação só lê a configuração da própria instituição.

**Configurações já publicadas.** Não são alteradas nem retiradas. A pesquisa, `evaluate` e
a consulta pelo gestor continuam iguais. O diagnóstico responde que está indisponível
(503), da mesma forma para todos os perfis. O motivo, `scopes_not_covered`, fica no log
sem indicar o facto. Volta a estar disponível com uma nova publicação.

### Decisões Q1 a Q5

| Ponto | Decisão do investigador | Implementação |
| --- | --- | --- |
| Q1 | Aprovado. **Altera a regra do Momento 8** | Uma entrada de competência restrita, relevante e por verificar impede afirmar um serviço único, como uma disposição restrita por verificar. Também vale em `evaluate`. Não há estado nem motivo novos |
| Q2 | Aprovado | Com mais de uma interpretação em aberto, não há serviço único. O contrato só guarda um assunto e um conjunto de intervenções, e por isso não permite demonstrar que são comuns |
| Q3 | Aprovado | Uma relação visível que possa afetar a prova é uma lacuna `unverified_proof`. Ver a tabela seguinte |
| Q4 | Aprovado | Ver acima |
| Q5 | Aprovado com condições | O DC3e verifica `conflict` igual a `none`. A lacuna é `unresolved_conflict` se o conflito subsistir só entre fontes verificadas, e `unverified_evidence` se só existir por causa de fontes por verificar. `conflict` e o estado de cada fonte em `validity` conservam as duas causas, sem mudar o contrato |

| Relação visível sobre a prova | Efeito na competência |
| --- | --- |
| `replaces` documentada e em efeito | Retira a prova, seja qual for o âmbito ou a vigência da fonte, como antes |
| `replaces` por verificar ou sem data | Prova em dúvida, também quando a fonte está fora do âmbito ou de vigor |
| `amends` documentada ou por verificar | Prova em dúvida, exceto se a fonte estiver comprovadamente fora do âmbito ou de vigor. Nesse caso, nenhum |
| `refers_to` que declara prevalência, documentada ou por verificar | Em dúvida só a que cede, com a mesma exceção de `amends` para a que prevalece |
| `refers_to` sem prevalência | Nenhum |
| Qualquer relação com data de efeito futura | Nenhum |

`replaces` é mais prudente do que `amends` porque representa uma substituição integral, que
não depende do âmbito da fonte.

Esta regra só se aplica ao diagnóstico da competência. As afirmações mantêm as regras de
vigência e conflito, sem considerar as relações visíveis por verificar, e `evaluate` mantém o contrato do Momento 8 para o que é visível.

Mantém-se a exceção das leis e dos regulamentos sem data de início. O serviço fica
indicado com reservas. Se POL-02 as aceita é uma decisão da Fase 4.

### Correções após a segunda revisão

A revisão das diferenças confirmou I1, I2 e I3 e pediu quatro correções, autorizadas em
25-12-2026 (03:53 UTC):

| Ponto | Regra |
| --- | --- |
| C1 · Versões guardadas | O esquema recusa só opções exatamente iguais. As grafias equivalentes, como «Norte» e «norte», são recusadas na publicação (422) e fecham só o diagnóstico (503). Uma versão já guardada continua a abrir e não é alterada |
| C2 · Causa do conflito | A regra está em Q5, na [tabela anterior](#decisões-q1-a-q5) |
| C3 · Base da competência | As provas da base são as que sustentam o valor registado, em cada resposta. Uma prova só em dúvida com certas respostas conta nas outras. Se o valor ficar em aberto, a base mostra só o que já está assente |
| C4 · Tabela de Q3 | Passou a distinguir `amends` de `replaces`. O código não mudou |

### C3a · Repartição que depende de um facto

A revisão de C1 a C4 encontrou um resto de C3, corrigido com autorização de 25-12-2026
(04:32 UTC). Os serviços podem ser os mesmos em todas as respostas e tratar de coisas
diferentes em cada uma:

| Campus | Ato | Determinação |
| --- | --- | --- |
| Norte | A | B |
| Sul | B | A |

O registo dizia que a conclusão estava assente e mostrava só a repartição do Norte. As
regras passam a ser estas, para qualquer facto:

- A comparação das respostas inclui o que cada serviço cobre, quando há vários serviços.
- Se a repartição variar, o valor mantém-se `documented_several_services`, a conclusão fica
  `open` e o facto que a altera é decisivo.
- A cobertura mostra só o que vale em todas as respostas. No exemplo, fica vazia.
- `tied` só se usa se cada serviço cobrir tudo em todas as respostas. Se houver empate numa
  e repartição noutra, fica `split`.
- Uma prova **visível** por verificar que possa alterar a repartição segue a mesma regra.
- Uma prova **restrita** que só alterasse a repartição não muda o registo. Fica igual ao que
  o requerente teria sem ela, como no caso D1. Marcá-lo como `open` ou neutro revelaria a
  existência dessa prova.

Não há estados, campos nem valores novos.

### P1 e P2 · Dúvidas e datas de início

Uma avaliação só em leitura, sobre a `main` em `4513124`, encontrou dois problemas. O
investigador autorizou a correção de ambos em 25-12-2026:

| Ponto | Problema | Regra |
| --- | --- | --- |
| P1 | Uma prova visível sem data de início, afetada por uma relação restrita, desaparecia da base sem lacuna. Com vários serviços, a conclusão ficava `settled` | É uma dúvida `unverified_proof`, como uma prova com data. A conclusão fica `open` se ela a puder alterar |
| P2 | Uma prova por verificar que só vigora no futuro impedia um serviço único | Não conta antes do seu início, visível ou restrita. Vale também em `evaluate` e **altera a regra do Momento 8** |

O início é o da regra da vigência: `effective_from` ou, só nos avisos e calendários, a
publicação ou a assinatura. Uma fonte **restrita** por verificar que altere uma prova visível
continua a contar, seja qual for a data alegada: é a regra R1, que não mudou.

Não há estados, campos nem valores novos.

### Valores aprovados que o apêndice B não indica

São decisões de implementação, fundamentadas nas definições da dissertação:

| Caso | Valores |
| --- | --- |
| DC1 e DC2 | Competência `not_applicable`, por não haver intervenção necessária |
| DC3e | Afirmação `unresolved`, conflito `none`, lacuna `unverified_evidence`, apoio `undetermined`, competência `not_documented` |

### Dependências obrigatórias da Fase 4

Ficam registadas, sem antecipar a política.

| Ponto | Condição |
| --- | --- |
| F1 · POL-02 | Só pode ser ativada com as correções de competência confirmadas, a configuração verificada, um diagnóstico `diagnosis_v2`, sem interpretações em aberto e com o acesso confirmado antes de encaminhar. **Impeditivo:** as [relações restritas sem efeito demonstrado](#limitações) ainda permitem um serviço único sem fundamento. A alteração da regra R1 do Momento 8 tem de ser decidida expressamente no plano da Fase 4. Se uma condição falhar, a regra não se aplica |
| F2 · POL-00 | Uma recusa vinda do sistema não se pode perder por erro do modelo. Hoje perde-se, se nenhuma afirmação for marcada como dependente de um registo. Ver a [proposta](#propostas-aprovadas-para-a-fase-4) |
| F3 · Pesquisa incompleta | A política tem de distinguir uma pesquisa cortada de uma ausência de evidência. Ver a [proposta](#propostas-aprovadas-para-a-fase-4) |
| F4 · Contradição C | Decidir, no plano da Fase 4, se se pode perguntar um facto que só muda o serviço |
| F5 · Não divulgação | A lacuna `undetermined`, `explicit_reference` e qualquer dado que permita inferir uma fonte restrita não podem chegar ao requerente, ao modelo que redige respostas ou a registos que o utilizador consulte. Inclui os valores das opções configuradas que só constem de fontes restritas: a publicação obriga a listá-los, e apresentá-los ao requerente podia revelá-los |
| Limite de 256 avaliações | O gestor tem de ser informado quando a configuração o possa exceder. Hoje não é. Ver as [limitações](#limitações) |

A [contradição B](#contradições-encontradas) mantém-se documentada e tem de ser harmonizada antes da avaliação formal.

### Propostas aprovadas para a Fase 4

Aprovadas pelo investigador em 25-12-2026 (03:53 UTC). Mudam contratos e **não estão
implementadas**.

**F2.** `Refusal` exige pelo menos uma afirmação afetada. Passa a permitir uma lista vazia
só em `institutional_source`, com o significado «recusa efetiva, afirmação por atribuir», e
registar então `separable_answer` como `undetermined`. O modelo deixaria de poder apagar a
recusa. Um teste fixa o comportamento atual.

**F3.** É possível registar o corte de forma determinística e sem contar fontes restritas,
porque a pesquisa só recebe disposições já autorizadas:

| Limite | Como se deteta |
| --- | --- |
| 20 disposições por interpretação | Há mais disposições encontradas do que as devolvidas |
| 100 fragmentos | Pedir 101 à base e usar 100. Com exatamente 100 devolvidos, não se sabe hoje se havia mais |

Solução: um campo `search_limits` no diagnóstico, por interpretação, com valores
`complete` e `truncated` para cada limite. Os limites não mudariam. O corte dos 100
acontece antes de se excluírem as linhas de outros casos, e deve ser registado nesse ponto.

«Sem corte» só significa que a pesquisa não foi truncada. Não demonstra que toda a evidência
relevante foi encontrada. O sinal é interno e não pode chegar ao requerente.

## Contradições encontradas

A dissertação não é alterada. As três exigem uma decisão antes ou durante a fase indicada.

| | Trechos | Impacto | Proposta |
| --- | --- | --- | --- |
| **A** | Momento 8: «o diagnóstico distingue internamente […] prova restrita». Dissertação, tabela 15: «Access record, outside the diagnosis»; § 4.6.4: registo «separate from the diagnosis» | Pôr a restrição no diagnóstico levaria informação de acesso aos executores e ao modelo | Decisão 3: a fase produz os dois objetos, separados |
| **B** | Dissertação, § 4.3.4: «If any kind in the set lacks documented competence, the value is not documented.» As regras aprovadas em R2 e propostas em D2 dão `not_documented` mesmo com A provado, se houver uma dúvida relevante | Um revisor que siga a dissertação pode registar «documentada para um serviço». Conta como divergência na avaliação complementar | Manter a regra prudente e preparar uma frase para o § 4.3.4 e o guia dos revisores, sujeita a autorização |
| **C** | Critério 2 de D2: identificar o facto que muda a competência. Tabela 15, POL-03: só se pergunta se uma resposta levar a uma resposta apoiada | No exemplo do campus, perguntar permitiria encaminhar, mas nenhuma regra o prevê. Com as regras atuais, o resultado seria abster-se | O diagnóstico regista o facto. A decisão sobre a política fica para a Fase 4 |

Mantém-se também uma frase em falta, já assinalada na especificação da 5.2: o § 4.3.4 não prevê o empate entre dois serviços completos.

## Invariantes tocadas

Constituição, §§ 1 a 7. O maior risco está nos §§ 1 e 2 (isolamento e privacidade) e no § 6 (o texto dos documentos é tratado como dado e nunca como instrução).

## Âmbito

- Contratos do diagnóstico e do registo de acesso.
- Configuração publicada de procedimentos, factos, opções e assuntos reservados.
- Estimador com contrato neutro, simulado nos testes, e um adaptador para o fornecedor atual.
- Regras de suficiência, conflito, factos em falta e competência.
- Serviço que junta análise, autorização, pesquisa e avaliação.
- Catorze variantes de DC1 a DC7, com documentos fictícios.

## Fora do âmbito

POL-00 a POL-05, executores, escolha da pergunta, composição de respostas, rotas, ecrãs, conversas, adaptador da API da Universidade, método de pesquisa e escolha do modelo. Também ficam de fora a correção da issue #73, a execução com um modelo real, a conferência dos sete documentos e E1–E5.

## Restrições

- `evaluate`, `/evidence/search`, `/public/search`, `/ask`, `/decide` e `/retrieval/search` mantêm respostas e testes.
- `evidence_rules.py` só muda no ponto Q1, autorizado depois da revisão. As regras são reutilizadas.
- Só um teste anterior ao Momento 9 foi alterado, porque fixava a regra que Q1 mudou.
- O modelo recebe só disposições admitidas. Nunca recebe relações retiradas, fontes restritas ou a lista de recusas.
- Nenhum bloqueio da base de dados fica ativo durante a chamada ao modelo. O acesso é confirmado de novo no fim. Se uma fonte admitida deixar de estar acessível, o diagnóstico é descartado.
- Só dados fictícios e bases isoladas. Commit, push e Pull Request dependem de um novo pedido.

## Alterações por ficheiro

Caminhos em `backend/`.

| Ficheiro | Alteração |
| --- | --- |
| `app/schemas/diagnosis.py` | Novo. Contratos do pedido, do diagnóstico, do registo de acesso e da falha técnica |
| `app/services/diagnosis_rules.py`, `app/services/diagnosis_competence.py` | Novos. Regras puras das afirmações e da competência |
| `app/services/fact_values.py`, `app/core/text_normalization.py` | Grafia dos valores e critérios de publicação (novo e acrescento) |
| `app/services/evidence_rules.py` | Q1: entradas restritas por verificar. P2: provas com início futuro |
| `app/services/access_record_service.py` | Novo. Decisão e registo das recusas |
| `app/services/diagnosis_service.py` | Novo. Sequência completa |
| `app/decision/estimators/diagnosis.py` | Novo. Contrato e validação do estimador |
| `app/decision/estimators/diagnosis_prompts.py` | Novo. Prompts com versão |
| `app/decision/estimators/providers/openai_diagnosis.py` | Novo. Adaptador |
| `app/decision/estimators/dependencies.py` | Acrescenta a escolha do novo estimador |
| `app/schemas/evidence.py`, `app/models/evidence.py`, `app/services/evidence_service.py` | Acrescentam procedimentos e assuntos reservados à publicação |
| `app/services/provision_search_service.py` | Separa a recolha da resposta HTTP, sem mudar o resultado |
| `alembic/versions/` | Nova migração, que só acrescenta |
| `tests/test_withheld_replacement_rules.py` | Q1: a entrada restrita por verificar passa a contar. P2: provas com início futuro |
| `tests/test_diagnosis_*.py`, `tests/test_fact_values.py`, `tests/diagnosis_support.py` | Novos |

**Contrato de publicação.** Dois campos opcionais, vazios por omissão:

- `procedures`: código, designação, domínio, assuntos e lista ordenada de factos. Cada facto tem designação, opções e indicação de fornecimento seguro (`yes`, `no` ou `undetermined`).
- `restricted_subjects`: código, designação e papéis autorizados. Uma lista de papéis vazia não autoriza ninguém.

`material_facts` e `max_alternatives` mantêm-se. Os dois campos também passam a constar da consulta da configuração pelo gestor. Uma configuração sem procedimentos continua pesquisável, mas o diagnóstico responde que está indisponível.

## Fases

| Bloco | Trabalho | Critério de paragem |
| --- | --- | --- |
| A · Contratos | Esquemas, configuração e migração | A migração sobe, desce e volta a subir. As publicações antigas leem-se sem alteração. |
| B · Competência | D1, D2 e as lacunas | Passam todos os casos das decisões 1 a 3. |
| C · Acesso | Registo de acesso e não divulgação | As recusas distinguem-se das ausências, sem marcadores restritos na saída. |
| D · Afirmações | Estimador, suficiência, conflito e respostas plausíveis | As saídas inválidas são falhas técnicas. |
| E · Casos | DC1 a DC7 do pedido ao diagnóstico | Os valores do apêndice B coincidem. |
| F · Verificação | Controlos, documentação e relatório | Todos os controlos aplicáveis executados e registados. |

## Critérios de aceitação

**Diagnóstico**

1. Todos os campos da tabela 13 têm valor, aplicabilidade e base. Não há ações, regras nem condições da tabela 15.
2. As catorze variantes de DC1 a DC7 dão os valores decisivos do apêndice B. Os valores que o apêndice não indica foram [aprovados](#valores-aprovados-que-o-apêndice-b-não-indica) depois da revisão.
3. No DC4c, a precedência fica estabelecida com os três documentos. No DC4a, o conflito fica por resolver.
4. O DC3 produz os quatro valores de apoio dependente da resposta: `yes`, `no`, `undetermined` e `not_applicable`.
5. Uma saída inválida do modelo dá uma falha técnica com código estável, sem diagnóstico parcial.
6. Cada diagnóstico indica as versões do esquema, dos prompts, do modelo e da configuração, a data de referência e a sua origem.

**D1**

7. Os testes distinguem competência única, repartida, empate, parcial, ausente e por estabelecer.
8. No caso D1, o diagnóstico e o registo de acesso do estudante são iguais com e sem a prova restrita.

**D2**

9. Há um caso para cada uma das quatro situações: facto em falta, prova por verificar, ausência de prova e restrição.
10. Um facto que altera a conclusão é identificado, com o resultado de cada resposta. Um facto que não a altera não muda o valor.
11. Uma prova irrelevante por assunto, tipo, âmbito ou data não invalida uma competência demonstrada.
12. Uma prova relevante por verificar fica registada como tal e impede um serviço único, se o puder alterar.
13. Se todas as respostas plausíveis derem o mesmo serviço único, o facto em falta não impede afirmá-lo. Sem opções configuradas, inclui-se a hipótese de outro valor.

**Acesso e não divulgação**

14. `needed_item_unauthorized` só é `yes` nos três fundamentos de recusa. Uma pesquisa vazia, uma fonte desativada ou `not_documented` dão `not_established`.
15. Os testes abrangem conta autorizada, conta não autorizada e sessão pública, incluindo a causa por estabelecer.
16. Nenhum marcador restrito aparece no diagnóstico, no registo de acesso, nos erros, nos logs ou no que é enviado ao modelo simulado.
17. Os factos e as respostas plausíveis de fontes restritas nunca aparecem.
18. Uma instituição não alcança a configuração, os assuntos ou as disposições de outra.

**Preservação**

19. Os testes existentes passam sem alterações, exceto o que fixava a regra alterada por Q1. As respostas das rotas de pesquisa mantêm-se. As de `evaluate` só mudam por Q1 e [P2](#p1-e-p2--dúvidas-e-datas-de-início).
20. A migração é reversível e há uma única revisão final.
21. O código não contém nomes, assuntos ou regras próprios do caso académico.

## Testes previstos

| Ficheiro | O que verifica |
| --- | --- |
| `test_diagnosis_competence.py` | D1, D2, combinações de factos e limite de combinações |
| `test_diagnosis_rules.py` | Suficiência, conflito, precedência por afirmação e apoio sob cada resposta |
| `test_diagnosis_access.py` | Três fundamentos de recusa, perfis, isolamento, marcadores fictícios e revogação durante a chamada |
| `test_diagnosis_estimator.py` | Validação, falhas, instruções escondidas em documentos e versões dos prompts |
| `test_diagnosis_cases.py` | As catorze variantes de DC1 a DC7, com base de dados |
| `test_fact_values.py` | Grafia, critérios de publicação e recusa |
| `test_diagnosis_migration.py` | Subida, descida, nova subida e leitura de publicações antigas |

A regra de competência é também verificada por enumeração de combinações pequenas, comparando o diagnóstico com uma avaliação direta de todas as respostas. O modelo é sempre simulado. Estes testes mostram conformidade técnica e não medem a qualidade do diagnóstico, que pertence a E1.

## Riscos

| Risco | Probabilidade | Mitigação |
| --- | --- | --- |
| Revelar uma prova restrita pela base da competência, risco central | Média | Lacunas calculadas só com o que é visível, ausência de rota e testes com e sem a prova restrita |
| O modelo não reconhecer um assunto reservado | Média | A autorização das fontes não depende do modelo. O que falha é o motivo da recusa, e não o acesso |
| O modelo assinalar uma reserva que não existe | Média | Só códigos configurados, com excerto do pedido. A medir com os casos de desenvolvimento |
| Demasiados `not_documented` com a regra de D2 | Média | Só contam dúvidas que mudam o resultado. O relatório indica os casos |
| Configuração incompleta dos factos | Média | A publicação recusa âmbitos com valores fora das opções. Uma versão anterior que não cumpra não pode ser diagnosticada |
| Conflito com outras alterações em curso | Baixa | Partir da `main` atualizada e não editar os mesmos ficheiros em paralelo |

## Rollback

Nenhuma rota usa o diagnóstico, pelo que reverter o código não afeta funcionalidades. A descida da migração elimina procedimentos e assuntos reservados. As disposições, os serviços e as versões publicadas mantêm-se.

## Limitações

- A divulgação indireta do Momento 8 mantém-se. Tem de ser tratada antes da disponibilização pública.
- Um assunto reservado que a instituição não declare não dá origem a POL-00.
- Um artigo muito longo ainda pode ocultar outras disposições na pesquisa.
- **Relações restritas sem efeito demonstrado.** Uma substituição restrita por verificar ou
  sem data, ou uma precedência restrita por verificar, não põe em dúvida a prova visível. É
  a regra R1 do Momento 8, que Q3 não altera. O requerente vê um serviço único e a conta
  autorizada vê a dúvida. Um teste fixa os três casos, e uma enumeração de 82 040
  configurações encontrou 144. Impede a ativação de POL-02 até à decisão na Fase 4.
- Quando a repartição entre vários serviços depende de um facto, `outcomes` indica o valor e
  os serviços de cada resposta, mas não o que cada um trata. Guardá-lo exigia um campo novo.
  Com o facto conhecido, a cobertura fica completa.
- Um facto que só altera a repartição também conta em `changes_competence` e torna a
  ambiguidade `material`. Se justifica uma pergunta é a [contradição C](#contradições-encontradas).
- Se uma prova restrita alterar só a repartição, o requerente vê a que resulta das fontes a
  que tem acesso, sem aviso. É a regra aprovada para o caso D1.
- As opções configuradas são tratadas como uma lista completa. Se a instituição omitir um
  valor que nenhuma fonte use, o diagnóstico não o pode detetar.
- **Limite de 256 avaliações.** Conta agora também os factos configurados que nenhuma prova
  visível usa. Com cinco factos em falta e quatro opções cada, a competência fica em aberto,
  mesmo que nenhum a altere. O erro é prudente, mas reduz os encaminhamentos possíveis.
- A neutralização mostra a quem consulta o diagnóstico que há uma causa interna. Por isso o
  registo não pode sair do sistema (F5).
- O corte da pesquisa aos 20 resultados e aos 100 fragmentos ainda não fica registado (F3).
- `explicit_reference` não pode ser comunicada ao requerente. A resposta a uma disposição
  vedada tem de ser igual à de uma inexistente. A Fase 4 tem de respeitar este limite.
- Uma lacuna `unverified_proof` numa prova verificada e sem data de início, sem outra causa
  visível, permite supor uma relação restrita a quem conheça a regra. Omiti-la também o
  permitia e dava a conclusão por assente. O registo não pode sair do sistema (F5).
- O adaptador do modelo só foi exercitado com um cliente simulado.
- O diagnóstico depende da qualidade do registo: uma alteração não registada não é detetada.
- A escolha do modelo, a medição da qualidade e o custo ficam para as fases seguintes.
- Outra instituição tem de fornecer os seus procedimentos, factos e assuntos. Essa instalação não é validada aqui.

## Questões em aberto

| Questão | Quem decide e quando |
| --- | --- |
| Perguntar um facto que só muda o serviço competente (contradição C) | Investigador, no plano da Fase 4 |
| Frases a propor para o § 4.3.4: dúvida relevante e empate | Investigador, quando autorizar alterações à dissertação |
| Modelo, repetições e configuração da pesquisa | Fase 8, com os casos de desenvolvimento |

## Documentação atualizada

[Estado atual](../02-current-state.md), [núcleo documental](../../document-core.md), [base de dados](../../database.md), [acesso](../../institutional-access.md), [guião](../../provision-review.md) e [relatório](../../relatorios/moment-09-verification.md). A constituição não mudou.

## Plano de verificação

Controlos de backend, migração e documentação de `docs/ai/03-quality-gates.md`, em bases descartáveis e sem rede. O frontend não é alterado. O relatório compara com a base, indica o commit, a data e as alterações locais testadas, e separa resultados técnicos, documentos reais e avaliação experimental.
