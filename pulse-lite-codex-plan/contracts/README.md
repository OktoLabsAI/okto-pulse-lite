# Pulse Lite — contratos de construção 2.0-plan

Este diretório define o contrato proposto para implementar o Pulse Lite. **Não é um servidor MCP, uma migração de banco ou uma integração já publicada.** Os schemas e exemplos são verificáveis; regras que dependem do estado do projeto ainda precisam de implementação no serviço.

## Organização

| Arquivo ou diretório | Finalidade |
|---|---|
| `tools.json` | Catálogo de 19 ferramentas: nome, descrição e inputSchema. |
| `inputs/` | 19 contratos de entrada independentes, em JSON Schema 2020-12. |
| `outputs/` | Seis famílias de resposta, com todos os `$defs` locais necessários. |
| `domain/` e `domain.schema.json` | 13 entidades persistidas e sua união discriminada. |
| `registry.json` | Associação de cada ferramenta a seu input/output; orçamento de respostas. |
| `examples/` | Entradas completas e mínimas, entidades e todas as variantes de resposta. |
| `validation.json` | Casos positivos/negativos executados pelo gerador; contém os payloads. |
| `measurements.json` | Tamanho do catálogo compacto e dos contratos de resposta. |

As respostas usam `{ "status": "ok", "data": ... }` ou `{ "status": "error", "data": null, "error": ... }`. O corpo de sucesso é tipado por família; `pulse_read` tem variantes discriminadas por `view`. Não há entrada de mutação com payload JSON livre.

O adaptador normaliza as exceções internas para os códigos públicos do schema Error. Uma guarda de estágio, mudança material durante evaluate ou necessidade de reopen usa `invalid_transition`; conclusão com trabalho pendente usa `pending_work`; referência inexistente usa `not_found`; reply_to de tipo/assunto inadequado usa `invalid_arguments` ou `scope_mismatch`; vínculo corrects com tipo/escopo indevido usa `invalid_relation` ou `scope_mismatch`. `message` explica a correção necessária. Nomes internos de exceção da referência não se tornam novos códigos públicos automaticamente. Não há erro de perfil/RBAC neste domínio; falha de autenticação da conexão é tratada pelo transporte.

O catálogo padrão não anuncia `outputSchema`; o servidor deve validar os resultados contra o registry antes de devolvê-los. Isso evita repetir grandes uniões de resposta em cada definição de ferramenta. Um cliente pode transformar ou inserir informações adicionais no prompt: a economia efetiva deve ser medida no host e modelo escolhidos.

## Metadados e atualizações

Os IDs, referências, identidade declarada do autor, timestamps, revisão, estado, resultados derivados e hashes de documentos são preenchidos pelo serviço. `created_by`/`source` registram a origem local observada, sem alegação de assinatura ou prova independente. Não há `actor_id`, papel de autoridade, `issuer`, `proof`, recibo, aprovação ou percentual na entrada de progresso.

Não existem perfis funcionais, RBAC, nem separação obrigatória entre quem constrói e quem avalia. A identidade local serve para atribuição, conexão e isolamento de retries. Eventual autenticação de conexão pertence ao transporte; não seleciona quem pode perguntar, responder, avaliar ou concluir entidades.

Para um `*_save`, criação omite `id` e `expected_revision`. Atualização inclui ambos e usa a revisão inteira atual da entidade. Os campos centrais continuam obrigatórios, inclusive em updates: o agente escreve uma pequena entidade conhecida, em vez de montar um patch genérico.

Campos opcionais omitidos na criação recebem os defaults abaixo **no serviço**. O JSON Schema não materializa defaults. Omitidos no update preservam o valor atual. `[]` limpa uma lista; `null` limpa apenas um campo explicitamente nullable. Após aplicar essas regras, o estado resultante precisa satisfazer o schema de domínio e as invariantes do serviço.

| Ferramenta | Campos opcionais de conteúdo | Default na criação |
|---|---|---|
| `pulse_project_save` | `repository_paths`, `rules` | Listas vazias. |
| `pulse_discovery_save` | `approach`, `scope`, `source_id` | `null`; Refinement exige `source_id` de uma Ideation. |
| `pulse_spec_save` | `out_of_scope`, `source_id` | `[]`, `null`. |
| `pulse_card_save` | `defect` | `null` para Task; objeto obrigatório para Bug. |
| `pulse_resource_save` | `source_refs` | `[]`. |
| `pulse_decision_save` | `context`, `alternatives`, `requirement_ids` | `null`, `[]`, `[]`. |
| `pulse_knowledge_propose` | `supporting_refs` | `[]`. |
| `pulse_message_post` | `reply_to` | `null`; Answer exige ID da Question. |

Uma mudança de discriminador também precisa ser coerente: ao converter Bug em Task, por exemplo, um `defect` anterior precisa ser explicitamente limpo. `rules` de projeto têm efeito imediato; não existe ativação humana separada. Regras required/advisory orientam o contexto, sem introduzir uma fila de aprovação.

`request_id` é opcional. O serviço registra a chave por identidade local, ferramenta, projeto e request_id, junto de um resumo determinístico do pedido e do resultado. A identidade vem da sessão/adaptador, sem novo campo na entrada. Um replay idêntico é reconhecido antes de verificar a revisão antiga e retorna a fotografia original com `replayed:true`. Reusar a chave para outro conteúdo gera `request_id_conflict`. O guia de um replay pertence à revisão original; para continuar trabalho posteriormente, o agente lê a situação atual. Isso é deduplicação de retries, sem protocolo de recibos ou reservas.

## Entidades, referências e relações

O domínio contém Project, Discovery, Spec, Requirement, Criterion, Scenario, Card, Resource, Relation, Message, Decision, KnowledgeProposal e ProgressReport. Cada registro pertence a um Project. O serviço rejeita referências de outros projetos e entidades de tipo inadequado.

Referências emitidas pelo serviço seguem `pulse-lite://projects/{project_id}/{collection}/{id}`. Project usa `pulse-lite://projects/{project_id}`. As coleções especiais são `discoveries`, `criteria`, `proposals` e `progress`; as demais usam o plural habitual. Uma revisão de recurso usa `/resources/{id}/revisions/{n}`. O workspace usa `pulse-lite://workspace`; textos operacionais usam `pulse-lite://protocol/{topic}@2.0-plan`. Eventos de histórico são lidos por `{entity_ref}/history/{event_id}`.

Referências são localizadores de registros. Um caminho de repositório ou URL em `source_refs` é informativo: não concede acesso, não executa conteúdo e não dispara download. O produto precisa de renderização segura para HTML e Mermaid, sem executar scripts ou carregar recursos remotos implicitamente.

| Relação | Origem → destino | Invariante proposta |
|---|---|---|
| `implements` | Card → Criterion | Mesmo Spec; no máximo um Card responsável por Criterion. |
| `corrects` | Card do tipo Bug → Criterion original | Mesmo Spec; aponta a correção sem transferir o `implements` original. |
| `depends_on` | Card → Card; Spec → Spec | Mesmo Project; sem autorrelação nem ciclo. |
| `uses_resource` | Discovery, Spec, Card ou Decision → revisão de Resource | Mesmo Project; revisão imutável explícita. |
| `constrains` | Decision → Requirement ou Criterion | Mesmo Spec; associação declarativa, sem gate próprio. |

Scenario pertence ao Spec e possui `criterion_ids` de 1 a 8 critérios do mesmo Spec. Não existe relação `verifies`, dono de Scenario nem Test Card. Requirement pertence ao Spec; Criterion deriva o Spec de seu Requirement. Decision guarda narrativa e requisitos associados. Uma relação criada/alterada deve ser validada contra os registros reais na mesma transação.

Um Bug que corrige uma falha de uma entrega anterior recebe seu próprio critério de correção via `implements`. O vínculo `corrects` aponta para o critério original da mesma Spec. Um Scenario pode cobrir o critério original e o critério da correção; seu resultado permanece único e aparece no escopo de ambos. Um Bug ativo pode relatar implementação de seus próprios critérios ou dos critérios originais explicitamente ligados por corrects ativo, e validar cenários que cubram qualquer um desses critérios. Isso não transfere o proprietário original nem reabre automaticamente o Card original. A mesma transação atualiza as revisões do Bug, dos Cards originais afetados e da Spec, e aplica as regras habituais de invalidação.

`corrects` permite que o guia encaminhe a pendência original ao Bug ativo que a trata. A pendência e os percentuais do alvo original continuam refletindo os resultados atuais; o encaminhamento não transforma falha em sucesso. Os denominadores do Bug continuam correspondendo ao seu próprio escopo; pendências dos originais assumidos aparecem adicionalmente e precisam ser resolvidas antes de complete do Bug. A Spec continua contando cada critério/cenário uma vez. Sem `corrects`, não há inferência por texto/título sobre qual Bug trata aquela falha. Um Bug sem critério original rastreável pode existir e concluir normalmente com seus próprios critérios e validações: o vínculo é opcional; quando declarado, assume explicitamente aquelas pendências originais.

KnowledgeProposal registra `impacts`, `contradicts` ou `supersedes`. `pulse_transition` com `apply` ou `dismiss` registra a disposição escolhida pelo chamador; não requer humano. Aplicar altera somente a relação semântica declarada. Não reescreve requisitos, não muda escopo nem altera percentuais. O serviço projeta Working/Canonical a partir das fontes e do lifecycle; falha da projeção é estado explícito, não uma busca vazia bem-sucedida.

## Lifecycle sem aprovação

| Entidade | Estados |
|---|---|
| Project | `active` |
| Discovery | `draft`, `evaluate`, `done`, `cancelled` |
| Spec | `draft`, `evaluate`, `in_progress`, `done`, `cancelled` |
| Card | `not_started`, `in_progress`, `blocked`, `done`, `cancelled` |
| Requirement, Criterion, Scenario, Resource, Relation, Decision | `active`, `retired` |
| KnowledgeProposal | `open`, `applied`, `dismissed` |
| Message | `active` |
| ProgressReport | `recorded` |

Project, Discovery, Spec e Card têm `archived:boolean` separado do estado. `archive` aplica esse overlay; `restore` o remove e preserva o estado anterior. Nas demais entidades `archived` permanece false. Para folhas, `pulse_retire` muda active→retired e `restore` faz retired→active. Não há remoção física ou cascata implícita.

As ações de `pulse_transition` são `evaluate`, `revise`, `start`, `block`, `resume`, `complete`, `reopen`, `cancel`, `archive`, `restore`, `apply`, `dismiss`. O schema aceita a forma comum e restringe evaluate/revise a Discovery e Spec. O serviço valida o estado de origem atual, a revisão e as demais condições de domínio:

- `evaluate`: Discovery ou Spec draft→evaluate. `revise`: evaluate→draft nessas mesmas entidades.
- `start`: Spec evaluate→in_progress; Card not_started→in_progress, com a Spec já em in_progress. Spec draft não pode pular diretamente para in_progress.
- `block`: Card not_started/in_progress→blocked, com motivo. `resume`: blocked→in_progress.
- `complete`: Discovery evaluate→done; Spec in_progress→done; Card not_started/in_progress/blocked→done. Discovery draft e Spec draft/evaluate não podem pular diretamente para done. Spec/Card exigem as condições técnicas abaixo. Complete de Card blocked pode ir diretamente a done e limpa seu impedimento.
- `reopen`: Discovery done/cancelled→draft; Spec done/cancelled→in_progress; Card done/cancelled→in_progress.
- `cancel`: Discovery/Spec/Card em estado não terminal→cancelled, com motivo. Cancelar ou arquivar um Card preserva sua relação `implements` e sua responsabilidade. Um critério ainda pendente aparece com `criterion_owner_inactive`; retomar o Card ou reatribuir explicitamente a relação resolve essa situação. A responsabilidade nunca é liberada silenciosamente, nem o critério vira concluído.
- `archive`/`restore`: aplicam/removem o overlay nos quatro containers. Para uma folha retired, restore reativa o registro apenas se suas referências continuarem válidas.
- `apply`/`dismiss`: KnowledgeProposal open→applied/dismissed.

Reportar progresso não altera lifecycle automaticamente. Um Card pode estar com os dois percentuais em 100 e o guia indicar a ação `complete`. Complete exige métricas conhecidas de implementação/validação em 100, critérios e cenários aplicáveis, cobertura estrutural e dependências resolvidas. Uma lacuna de Scenario continua pendência mesmo que os denominadores existentes deem 100. Spec complete exige também todos os Cards ativos em done. Não há reviewer, aceite humano ou aprovação adicional.

`evaluate` identifica uma etapa de análise do próprio artefato; não identifica um perfil, uma pessoa ou uma aprovação externa. O mesmo agente pode redigir, avaliar, revisar e seguir o fluxo. Card conserva seu lifecycle direto, sem um ciclo evaluate obrigatório. Reabrir uma Spec concluída/cancelada retoma in_progress, para tratar trabalho adicional; não força repetir a etapa de avaliação inicial.

Durante evaluate, a versão material em análise fica estável. Para alterar problema, abordagem, escopo, requisitos, critérios, cenários ou outros elementos materiais da Discovery/Spec e de sua subárvore, executar `revise` e editar em draft. Ajustes de apresentação, notas, perguntas e respostas continuam livres. A guarda compara o conteúdo efetivamente alterado e seu escopo; não usa perfis, autoria nem um schema de patch genérico. Uma Spec em in_progress aceita novas Tasks, Bugs, critérios e cenários diretamente, preservando seu estado e recalculando as pendências. Isso não força retorno a draft/evaluate.

Question e KnowledgeProposal são orientação e contexto; sua existência não cria um gate de entrega. Uma incerteza que afeta escopo precisa ser traduzida pelo agente em requisito, cenário ou impedimento relevante, sem transformar toda pergunta em bloqueio obrigatório.

### Perguntas e respostas

`pulse_message_post` permite que o mesmo agente/autor faça uma Question e registre sua Answer. A única ligação exigida da resposta é `reply_to`: deve existir, ter `kind=question` e pertencer ao mesmo `project_id` e `subject_ref`. Uma resposta a uma Note, a uma Answer, a outro assunto/projeto ou a um ID inexistente é rejeitada pelo serviço. Identidade e timestamp são metadados automáticos; não há campo de perfil ou avaliador no pedido. O serviço atualiza `answered` da pergunta a partir das respostas registradas. A existência de uma Question aberta não bloqueia evaluate, start ou complete.

## Progresso e concorrência

`pulse_report_progress` recebe a revisão atual do Card e patches parciais de implementação/validação, com até 20 itens por lista. Pelo menos um item ou um `summary` com conteúdo não branco é necessário. Campos omitidos e listas vazias não apagam resultados anteriores. Todos os IDs precisam ser únicos dentro de cada lista, ativos e pertencentes ao escopo calculado daquele Card: critérios próprios, ou critérios originais ligados por corrects quando o alvo é um Bug ativo. Cenários elegíveis cobrem pelo menos um desses critérios. O serviço valida os vínculos atuais antes de gravar; não aceita um critério arbitrário apenas porque está na mesma Spec.

Patches de implementação ou validação exigem Spec in_progress. Um relato somente com summary, sem patches, é uma nota permitida nos estágios não inativos. Não é obrigatório executar Card.start antes de um report: Card not_started pode registrar trabalho e depois concluir quando as condições estiverem resolvidas. Report não muda lifecycle. Um Card done, dentro de Spec in_progress, pode registrar nova validação; uma mudança efetiva de implementação nele exige reopen. A exceção é o reparo explícito submetido por um Bug ativo com corrects, que atualiza o critério original sem reabrir seu Card histórico.

Status de implementação: `not_started`, `in_progress`, `done`. Status de validação informados: `not_run`, `passed`, `failed`, `blocked`. `stale` é derivado pelo serviço. `note`, `command`, `files_changed` e `summary` são contexto opcional; não são provas autenticadas nem comandos a serem executados pelo Pulse.

O serviço valida todo o pedido, aplica primeiro as mudanças de implementação e depois os resultados de validação, dentro da mesma transação. Uma mudança real de status invalida resultados anteriores dos cenários relacionados. Repetir o mesmo status não invalida; summary isolado também não. `done` e `passed` no mesmo pedido deixam o resultado atualizado. Um `passed` também pode ser registrado antes de done, inclusive em TDD: as duas métricas são independentes.

Alterações relevantes em requisitos/critérios reiniciam a implementação dos critérios afetados e invalidam seus resultados de validação; alterações relevantes em cenários invalidam os resultados desses cenários. A revisão dos Cards afetados também aumenta. Uma associação de critérios, transferência de dono ou cenário compartilhado deve atualizar as revisões dos Cards impactados. Assim `expected_revision` protege contra progresso submetido sobre uma estrutura antiga, sem exigir um manifesto de autoridade.

Código alterado fora das ferramentas não é observado automaticamente. O agente deve informar rework/status atualizado e/ou marcar cenários afetados `not_run` antes de confiar em resultados antigos. Não há coletor ou executor obrigatório no Lite.

Implementação do Card conta seus critérios ativos; validação conta os cenários ativos únicos que cobrem esses critérios. Spec conta todos os critérios/cenários ativos do Spec, inclusive critérios sem Card. Resultados compartilhados não são somados duas vezes na agregação do Spec. Percentuais são `floor(100*concluídos/total)` e `floor(100*passed_atual/total)`; zero denominador retorna percent null/status unknown, sem alegar 100. Guia inactive não autoriza concluir um alvo cancelado/arquivado.

O contrato completo do guia é importado de `../design/guide.output.schema.json`. O cálculo de referência e seus testes ficam em `../reference/`. Equações, freshness, deduplicação, relação entre lifecycle e métrica, atomicidade e concorrência são invariantes de domínio; JSON Schema sozinho não as demonstra.

## Respostas e contexto limitados

Orçamentos propostos do JSON compacto em UTF-8: `pulse_next` e `pulse_list` até 8KiB; `pulse_report_progress` e `pulse_read` até 16KiB; knowledge_search e demais mutações até 8KiB. Wrappers do transporte/host são custo adicional a medir. `maxLength` conta caracteres Unicode, não bytes; o adaptador precisa medir a resposta serializada.

O adaptador reduz o número de itens retornados ou o tamanho do chunk para respeitar o orçamento. Nunca reduz os denominadores, o total de pendências ou o conteúdo sem avisar. Se nem os metadados mínimos puderem ser devolvidos, retorna erro explícito em vez de uma resposta parcialmente válida.

- `pulse_next` retorna o cálculo da população inteira, uma página de pendências e até três próximas ações. `pulse_report_progress` devolve esse mesmo guia, primeira página, calculado sobre a revisão gravada na própria transação.
- `pulse_list` retorna EntitySummary. `page.total_is_exact` distingue total conhecido de desconhecido; `has_more`/`next_cursor` indicam outras páginas.
- `pulse_read` com `context` retorna alvo, projeto, Spec e uma enumeração determinística de referências a obrigações/contexto pertinente, com paginação. `detail_policy=read_all_obligations_before_execution` obriga ler os conteúdos completos relevantes, inclusive regras do Project, antes da execução. Isso pode exigir chamadas adicionais; o benchmark deve contabilizá-las. Busca top-k não substitui esse contexto.
- `content` retorna a entidade tipada inteira quando cabe. Resource grande usa `resource_content`: metadados mais um chunk do texto. Qualquer documento maior, inclusive metadados de Resource, pode usar `content_chunk` com JSON canônico completo em partes.
- Chunks usam intervalos `[start,end)` em codepoints Unicode, `total`, `has_more` e cursor. O JSON de `content_chunk` é validado contra o schema completo do documento antes de ser serializado. O hash identifica esse documento completo, não uma prova de execução. O cliente só obtém o JSON completo após juntar todas as partes.
- Um cursor liga escopo, revisão/snapshot e posição. Se a revisão necessária deixou de estar disponível, retornar `cursor_expired` e orientar reinício; nunca concatenar partes de revisões diferentes. Histórico e revisões de Resource são imutáveis.
- Progresso e histórico listam resumos com referência para o detalhe. `summary_has_more`/`note_has_more` tornam explícito quando o texto é um excerpt. Protocol resources são curtos e retornam o texto integral com versão e hash; os oito textos reais são validados separadamente.

Os formatos de resposta são completos para implementação, mas as invariantes de paginação e os byte caps ainda precisam de um serializador no backend. Os exemplos exercitam a forma dos contratos e alguns limites; não representam uma medição do custo de inferência de modelos locais.

## Validação reproduzível

Com Python 3.11+ e `jsonschema` instalado:

```sh
python scripts/build_contracts.py
python scripts/validate_contracts.py
```

O primeiro comando regenera os contratos a partir deste plano e importa o guia da referência; o segundo verifica os artefatos existentes sem regenerá-los. A validação cobre schemas, fixtures positivos/negativos, todos os discriminadores de leitura, outputs tipados e integração GuideResult/ProgressResult. SQLite, transações reais, SDK MCP, transporte, deduplicação persistida e execução com modelos locais pertencem ao plano de implementação e aos seus critérios de aceite.
