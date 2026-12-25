# Conferência local de disposições e competências

Este guião destina-se ao investigador. A conferência compara os sete documentos
arquivados do apêndice B com o registo do protótipo. Serve para detetar erros
de extração, associação de datas, âmbito e proveniência. Os resultados ficam
separados dos testes automáticos e da avaliação da dissertação.

## Preparar uma instalação isolada

1. Seguir o [manual de configuração](ManualConfiguracao.md) num ambiente local
   de conferência. Usar uma base exclusiva, uma instituição de ensaio e contas
   fictícias. Configurar `DOCUMENT_STORAGE_PATH` para uma pasta **fora do
   repositório**. Manter os originais e as notas também fora da árvore Git.
2. Em `backend/`, com o ambiente virtual ativo e a ligação apontada à base
   de conferência, executar `alembic upgrade head` e `alembic current`.
   A revisão esperada é `d1a9e4c7b052` (Momento 9).
   Iniciar a aplicação com `python -m uvicorn app.main:app --host 127.0.0.1`.
3. Abrir [a documentação interativa local](http://127.0.0.1:8000/docs).
   Usar `POST /api/v1/auth/login` e autorizar a sessão local de
   `knowledge_manager`. Nunca guardar credenciais na folha de conferência.
   Não são necessários modelos externos, chaves de fornecedor ou a API institucional.
4. Confirmar que a conta é da instituição de ensaio. Usar as permissões
   adequadas a cada fonte desde o carregamento. Uma lista de papéis vazia
   permite leitura a todas as contas autenticadas dessa instituição. A consulta
   sem conta exige `is_public: true` no documento, antes de publicar.

## Carregar e comparar

Usar as rotas indicadas com o prefixo `/api/v1`. Substituir os identificadores
dos exemplos pelos devolvidos pela instalação. Trabalhar com uma fonte de cada vez.

1. Criar o documento em `POST /documents` e carregar o ficheiro em
   `POST /documents/{document_id}/versions`. Para uma página web, conservar
   a cópia original localmente e carregar a transcrição de texto suportada pelo
   [núcleo documental](document-core.md). Registar a data de consulta.
2. Guardar o identificador de versão e verificar `processing_status=processed`.
   Consultar `GET /documents/{document_id}/versions/{version_id}/content`.
   Se houver truncatura, avançar `offset` até `total_characters`. Comparar o
   texto com o original, incluindo as quebras de página. Resolver falhas de
   extração antes de registar disposições. Uma versão com disposições, mesmo
   em rascunho, fica protegida contra reprocessamento.
3. Em `PUT /evidence/documents/{document_id}/instrument`, indicar
   `instrument_type` (`law`, `regulation`, `calendar` ou `notice`), `issuing_body`
   e o número, se existir. Atribuir `authority_status=documented` apenas se
   `authority_source` identificar prova da autoridade na matéria. A mera assinatura
   do documento não determina a precedência.
4. Pedir `GET /evidence/versions/{version_id}/proposals`. Guardar localmente
   a contagem inicial, as advertências e as divergências. Verificar também
   `excluded_spans`, para detetar conteúdo útil assinalado como ruído.
   A consulta não grava linhas.
5. Comparar cada proposta com a lista abaixo. Verificar o localizador, a
   continuidade entre páginas, o grupo, a data e o texto. Cada par em
   `source_span` mede caracteres no texto extraído, com início incluído e
   fim excluído. Para uma correção, manter os intervalos da fonte que
   justificam o texto corrigido. Preencher `printed_pages` pela paginação
   impressa. O servidor calcula `file_pages` a partir dos intervalos.

| Fonte do apêndice B | Conferência antes de confirmar | Referência |
| --- | --- | --- |
| Lei de agosto | No excerto da lei, verificar seis artigos principais e cinco aditados. Conferir o artigo 28.º-A entre páginas e a citação ao 51.º. No registo dos domínios bastam os artigos 5.º, 6.º e 11.º-A. | T1, T2 e T5 |
| Regulamento dos serviços | Conferir vinte artigos. Manter a falta de data de início e verificar a reserva na prova de competência. | T3 e T9 |
| Calendário de candidaturas | Conferir o ano, quatro épocas e duas linhas de matrícula por época. Verificar cada data contra o grupo visual da tabela, sobretudo quando o texto extraído enumera os grupos primeiro. | T4 e DC3 |
| Aviso de 21 de agosto | Distinguir selecionados e suplentes da segunda fase. Comparar as datas com o calendário. | DC3 |
| Aviso de 15 de setembro | Separar a indicação de contacto, a remissão para o calendário e a prova de competência para resolver uma divergência. | T7 e T10 |
| Aviso de 16 de setembro | Distinguir os dois grupos da terceira fase e remover menus. A data final da matrícula dos efetivos pertence ao texto do aviso. | T6, T9 e DC1–DC2 |
| Aviso de 30 de setembro | Conferir a abertura da fase complementar. Não inferir um fecho nem uma substituição pela data de publicação. | T7, T10 e DC3d |

Se o ficheiro reunir vários diplomas, comparar as contagens no intervalo
do diploma relevante. O divisor propõe entradas também fora dos domínios.
Registar separadamente omissões, falsos artigos e correções manuais.

## Rever e confirmar

Usar `POST /evidence/versions/{version_id}/provisions`. Copiar apenas o objeto
`data` da proposta para o campo homónimo. O exemplo seguinte é fictício.
Os intervalos devem ser ajustados ao texto efetivamente carregado.

```json
{
  "data": {
    "locator": "Matrícula, grupo A",
    "kind": "notice_section",
    "text": "Atendimento no balcão de ensaio.",
    "source_span": [[0, 32]],
    "printed_pages": [1],
    "scope": {"academic_year": "2026/2027", "phase": "3", "group": "a"},
    "published_on": "2026-09-16"
  },
  "confirm": false
}
```

- Rever o rascunho com `GET /evidence/versions/{version_id}/provisions`.
  Para um artigo aditado, registar primeiro o artigo introdutor. Usar o seu
  UUID em `introduced_by` e indicar o diploma de destino em `target_instrument`.
  O campo `introduced_by_locator` da proposta é uma pista para a revisão.
- Corrigir e reenviar o corpo **completo** em
  `PUT /evidence/versions/{version_id}/provisions/{provision_id}`, com
  `confirm: true`. Uma edição sem confirmação volta a rascunho. Se a
  prova permanecer incerta, marcar também `unverified: true`.
- Verificar `confirmed_by`, `confirmed_at` e `evidence_status`. Uma norma
  sem início comprovado permanece `unverified` mesmo com texto confirmado.
  Para avisos e calendários, rever a publicação e a assinatura. Quando as datas
  diferirem e houver fundamento para escolher outra, explicitar `effective_from`.
- Uniformizar os valores de `scope` antes de publicar. A comparação de factos
  usa as chaves e os valores exatos. Conservar o prazo de inscrição no texto.
  Reservar `effective_until` para o termo da vigência.

## Publicar e consultar

Em `POST /evidence/configurations`, enviar a seleção **completa** das disposições
confirmadas, das relações e das competências dessa versão. O exemplo usa um UUID
fictício. Substituí-lo nas duas posições pelo identificador da disposição que prova
a competência. Remover a entrada de serviço se a prova faltar.

```json
{
  "provision_ids": ["00000000-0000-4000-8000-000000000001"],
  "material_facts": ["academic_year", "phase", "group"],
  "max_alternatives": 3,
  "relations": [],
  "services": [{
    "service_id": "desk",
    "name": "Balcão de ensaio",
    "email": "desk@example.org",
    "matter": "enrollment",
    "intervention_kind": "act",
    "scope": {"phase": "3"},
    "source_provision": "00000000-0000-4000-8000-000000000001",
    "status": "documented",
    "routing_limits": "Primeira matrícula"
  }]
}
```

Uma relação aponta de `from_provision` para `to_provision` ou
`external_instrument`. Registar o tipo em `relation_type`, a fonte em
`stated_in`, a data em `effective_from` e o estado em `status`. Numa
remissão, preencher `prevails` apenas se houver prevalência expressa.
A publicação devolve o número da versão. Verificar o conjunto com
`GET /evidence/configurations/{number}`.

Em `POST /evidence/configurations/{number}/evaluate`, usar uma conta com
papel autorizado para ler as fontes. Indicar em `provision_ids` apenas as
disposições a comparar para a mesma questão. A omissão seleciona todas as
disposições visíveis e pode juntar assuntos distintos. Para consultar só a
vigência e a precedência, fornecer `interventions: []`.

```json
{
  "reference_date": "2026-10-01",
  "provision_ids": ["00000000-0000-4000-8000-000000000001"],
  "facts": {"academic_year": "2026/2027", "phase": "3", "group": "a"},
  "matter": "enrollment",
  "interventions": ["act"]
}
```

### Pesquisar

Em `POST /evidence/search`, enviar por exemplo
`{"query": "matrícula", "reference_date": "2026-10-01"}`. Conferir o estado, o
motivo e a `configuration_version`. Uma norma fora de vigor deve aparecer
assinalada, acompanhada da substituta visível.

### Publicar de novo uma configuração anterior

As configurações publicadas antes do Momento 8 não têm fragmentos. Continuam
consultáveis em `evaluate`, mas a pesquisa responde `503`. As versões são
imutáveis, pelo que não se acrescentam fragmentos a uma versão existente.

1. Confirmar os papéis de cada documento e marcar com `is_public` os que podem
   ser consultados sem conta, em `PATCH /documents/{document_id}`.
2. Obter a versão em `GET /evidence/configurations/{number}`.
3. Enviar em `POST /evidence/configurations` um corpo com `provision_ids` (os
   valores `id` de `provisions`) e com `relations`, `services`, `material_facts`,
   `max_alternatives`, `procedures` e `restricted_subjects` copiados sem alterações.
4. Confirmar que foi criada uma versão com número novo e repetir a pesquisa.

A nova versão usa o texto, os papéis e os metadados **atuais**. Se uma disposição
tiver sido revista depois da publicação anterior, a alteração é incluída. Se
estiver em rascunho ou o documento estiver inativo, a publicação é recusada com
`409`. A versão anterior mantém-se para auditoria.

### Publicar procedimentos e assuntos reservados

O diagnóstico exige pelo menos um procedimento na versão publicada. São dois campos
opcionais do corpo de `POST /evidence/configurations`. Os valores são fictícios:

```json
{
  "material_facts": ["phase"],
  "procedures": [{
    "code": "enrollment",
    "label": "Inscrição",
    "domain": "academic",
    "matters": ["enrollment"],
    "facts": [{
      "code": "phase",
      "label": "Fase",
      "options": ["1", "2", "3"],
      "safe_supply": "yes"
    }]
  }],
  "restricted_subjects": [{
    "code": "other_person",
    "label": "Dados de outra pessoa",
    "roles": ["staff"]
  }]
}
```

- `matters` usa os mesmos valores do campo `matter` dos serviços.
- Os factos seguem a ordem em que seriam pedidos e têm de constar de `material_facts`.
- `options` enumera todas as respostas possíveis, sem repetir um valor com outra grafia.
- Cada facto e valor do âmbito (`scope`) de uma disposição tem de constar das `options` de
  um procedimento. Os de um serviço, e da disposição que o prova, têm de constar de todos
  os procedimentos com o seu `matter`. A grafia tem de ser a mesma: `Norte` e `norte` não
  passam. Caso contrário, a publicação é recusada com 422 e indica o facto.
- Uma versão já publicada que não cumpra continua pesquisável. Só o diagnóstico fica
  indisponível, até ser publicada uma versão corrigida.
- `safe_supply` indica se o requerente conhece o facto e o pode indicar sem expor
  informação reservada: `yes`, `no` ou `undetermined`.
- `roles` enumera os papéis autorizados. Uma lista vazia não autoriza ninguém, e o
  público nunca é autorizado. A designação do assunto é enviada ao modelo e não pode
  descrever um documento restrito.

### Interpretar a avaliação

| Verificação | Como interpretar |
| --- | --- |
| T5 | Avaliar 13 e 14 de agosto de 2026 para 2026/2027. Esperar `not_in_effect` e depois `applicable`. Mudar para 2025/2026 e conferir `out_of_scope`. |
| T6 | Consultar a 1 de outubro. O aviso continua `applicable` apesar de o prazo dos efetivos ter terminado. |
| T7–T8 | Selecionar os dois avisos da fase complementar. Confirmar vigência de ambos e precedência `unverified`. A variante com autoridade e prevalência construídas só pode ser exercitada em dados fictícios. |
| T9–T11 | Para o ato de matrícula, conferir o serviço e a origem da prova. Para resolver a divergência, usar `resolve_uncertainty`. Verificar a falta de competência documentada no conjunto real. Conservar as competências inventadas e a cobertura repartida nos testes sintéticos. |
| T12 | Comparar versões antes e depois de uma correção legítima, repetindo a mesma consulta na anterior. Não alterar o registo real para forçar diferenças. |
| T13–T14 | Usar apenas fontes e contas fictícias para provocar recusas de acesso. Verificar a regressão pelo [relatório técnico](relatorios/moment-07-verification.md). |

## Registo local da conferência

Para cada verificação, guardar fora do repositório a data, a versão do ficheiro,
a versão da configuração, o localizador e páginas, o caso, os factos e data
de referência, o esperado, o observado, a correção e o responsável.
Separar a proposta automática do resultado revisto. Usar as classificações
«conforme», «corrigido manualmente», «divergente» ou «não avaliável».
Se faltar a regulamentação ou a data necessária, indicar a prova em falta
e os subconjuntos afetados. Não completar normas com exemplos inventados.
