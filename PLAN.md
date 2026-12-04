# Pulse Lite — Especificação de reconstrução subtrativa (R5 / baseline 0.4.3)

**Status:** especificação normativa de execução; requer inventário automatizado completo dos repositórios no checkout antes da primeira alteração de código.  
**Data:** 18/11/2026  
**Destino:** Codex  
**Princípio:** o Pulse Lite é o Pulse 0.4.3 com um *delta fechado e verificável*, e não uma reimplementação inspirada no Pulse.

> **REGRA INEGOCIÁVEL — DEFAULT KEEP.** Cada linha de código, componente, interação, modelo, rota, contrato, persistência, visualização, tema, recurso, verificação determinística e comportamento presente no baseline 0.4.3 é `KEEP` até que o manifesto versionado o classifique explicitamente como `MODIFY` ou `REMOVE`. A ausência de menção no plano **nunca** autoriza remoção, reconstrução, redesenho ou substituição.

## 0. Hierarquia de autoridade, baseline e condições de início

1. Este documento, a [adenda R5-A1](PULSE_LITE_R5_ADENDA_PRESERVACAO_FUNCIONAL.md),
   o manifesto `CHANGE_MATRIX.csv`, `MCP_CONTRACTS.md` e os testes de preservação
   formam a especificação da R5. Para as áreas previstas na adenda, prevalecem
   suas regras específicas e os aceites A69–A92 somam-se aos A01–A68. As duas
   mudanças adicionais autorizadas são a autoria de novos diagramas
   arquiteturais em Mermaid com fonte versionado e preview, e a retirada da
   definição de métricas customizadas de Guidelines. O grafo interativo de
   lineage/dependencies e `precedes`, os editores de recursos existentes, as
   métricas nativas e o histórico de Guidelines permanecem sob DEFAULT KEEP.
   A R5 e a adenda prevalecem sobre orientações conflitantes de R3/R4. O código anterior do Lite tem valor histórico.
2. Os dois repositórios de origem são **`OktoLabsAI/okto-pulse-core`** (motor) e **`OktoLabsAI/okto-pulse`** (edição Community: frontend, CLI, persistência e adaptadores). **Referência `v0.4.3` em ambos**, conforme verificado no GitHub. Não confundir o segundo com a cópia antiga `TechridyAI/okto-pulse-community`, cujo `v0.4.3` não foi localizado.
3. Na primeira execução, registrar os SHAs completos e hashes das árvores de ambos os tags, dependências travadas, versionamento real e testes existentes em `BASELINE_LOCK.md`. O conector confirmou os tags e arquivos citados, mas **não foi feita uma enumeração exaustiva de todo o checkout nem execução local dos testes** nesta autoria; o inventário do Codex é obrigatório para fechar a cobertura.
4. **Código atual de `okto-pulse-lite`: não reutilizar como baseline.** Criar uma árvore limpa, copiar/refatorar o 0.4.3 e migrar apenas alterações expressamente aprovadas nesta especificação. Não apagar branches ou históricos dos repositórios de origem. Para qualquer exclusão destrutiva do checkout de trabalho, usar uma branch de reconstrução isolada e preservar o estado anterior em referência Git.
5. Separar: (a) catálogo exposto aos agentes; (b) capacidades da aplicação; (c) UI; (d) serviços/REST; (e) domínio; (f) armazenamento; (g) gates e políticas. **Cortar MCP não implica cortar UI, API, entidade ou serviço.**
6. A estratégia preferida é **transplantar o código e testar o delta**, não reescrever componentes semelhantes. Qualquer refatoração exigida pela fusão de projetos deve ser mecânica e comprovadamente comportamentalmente equivalente.
7. Se uma decisão não estiver coberta, registrar `UNDECIDED_BLOCKING` e **não modificar a superfície**. Incertezas devem bloquear apenas a modificação, nunca provocar remoção implícita.

## 1. Objetivos e não objetivos

**Objetivos**: manter a experiência visual e funcional do Pulse 0.4.3; reduzir drasticamente custo de ferramentas MCP e fricção do agente; manter validações estruturais/determinísticas e rastreabilidade; simplificar apenas formalidades de governança aprovadas; preservar autoria humana, recursos de projeto, configuração de board, guidelines, design system e visualizações; unificar Core e Community em uma instalação Python local-first com UI/API/MCP.

**Não objetivos**: reconstruir UI do zero; eliminar etapas opcionais apenas porque o agente pode pular; transformar o produto num CRUD de Cards/Specs; substituir todos os gates por um `is_done`; reduzir grafos de relações a listas; confundir analytics local com telemetria externa; converter schemas completos em simples strings; remover recurso porque deixou de ter tool MCP dedicada.

## 2. Inventário mandatório antes de implementar

O Codex deve gerar `inventory/` automaticamente a partir dos dois tags com, no mínimo:

- `ui_components.csv`: path, export, rota/aba/ponto de entrada, uso, screenshot baseline, API dependente, disposição `KEEP|MODIFY|REMOVE` e justificativa.
- `api_routes.csv`: método, rota, DTO request/response, serviço, status/gate, frontend consumidor, disposição.
- `mcp_tools.csv`: todas as ferramentas reais do Core; nome, descrição, JSON Schema, implementação, domínio alterado, candidatos Lite e mapeamento `old_tool -> new_tool/REST-only/removed`; a contagem original deve ser **medida do checkout**, não inferida da documentação (READMEs têm números históricos divergentes).
- `domain.csv`: entidades, subtipos, campos, enums, estados, transições, relações, constraints, gates, persistência e migrações.
- `resources.csv`: documentos operacionais MCP, KB, assets, anexos, mockups, diagramas, guidelines, design systems e paths de UI/serviço.
- `architecture.csv`: portas Core, adaptadores Community, dependências concretas, composição e exclusões planejadas.
- `test_baseline.csv`: testes unitários, integração, visual/browser e cobertura por funcionalidade.

Cada item recebe ID estável e classificação. A soma da matriz deve satisfazer `total_inventory = KEEP + MODIFY + REMOVE + UNDECIDED_BLOCKING`, e `UNDECIDED_BLOCKING == 0` para o subconjunto a ser alterado. Guardar `feature-preservation-coverage.json` com todas as superfícies inventariadas e evidências de teste; comparar em CI.

## 3. Matriz normativa de preservação (KEEP)

| ID | Superfície | Obrigação de preservação |
|---|---|---|
| K01 | Layout/identidade visual | Mesmos componentes e hierarquia, spacing, tema claro/escuro, responsividade, atalhos, menus, modais, estados vazios/loading/erro; sem redesign. |
| K02 | Abas de estágio | **Stories, Ideations, Refinements, Specs, Tasks**: manter rótulos, ordem, acesso, painéis, cadastros, listagens e detalhamento. Stories não foram autorizadas a desaparecer. |
| K03 | Linha SDLC | Visualização ponta a ponta da cadeia e lineage: Story→Ideation→Refinement→Spec→Task/Test/Bug, inclusive saltos e relacionamentos reais. |
| K04 | Ordem e dependência | Relação `precedes` e demais tipos suportados: direção, handles, múltiplos nós, caminhos, sobreposições, filtros, zoom, minimap e navegação para entidade. Não confundir precedência com ordem de criação. |
| K05 | Modelos determinísticos de rastreabilidade | Persistência consistente de relações, cobertura, órfãos, lacunas e cenários compartilhados; mesmos identificadores e semântica. |
| K06 | Settings de board | Preservar cadastro e edição integral dos campos/settings do baseline; tratar controles associados a permissões removidas como `MODIFY` pontual, não reduzir modal. |
| K07 | Guidelines | Catálogo global/local, revisões, associação/escopo, hierarquia/precedência, consulta, edição, histórico, aplicação ao agente e gates relacionados. |
| K08 | Design system | Cadastro completo, revisão/versionamento, defaults, associação ao board, consumo por mockups e outros artefatos aplicáveis. |
| K09 | Resources/Knowledge | KB, upload/attachment, arquitetura/diagramas, Mermaid, mockup HTML/Tailwind, prévia, edição, versionamento e pontos de acesso contextuais; preservar variantes efetivamente existentes no baseline. |
| K10 | Help / About | Preservar menus, painel de ajuda central e contextual, conteúdo atualizado apenas para regras Lite; manter About e informações de versão/licença. |
| K11 | Cards e Kanban | Tasks, Tests, Bugs; colunas, filtros, detalhes, vínculos, dependências, operações determinísticas, critérios e cenários. |
| K12 | Autoria rica | Especificação, requisitos funcionais/técnicos, decisões, perguntas e respostas, cenários, recursos e relações; não achatar em descrição genérica. |
| K13 | Diagram Canvas | Editor e visualização com coordenadas, drag, zoom, minimap, focus, scroll, read-only, arestas; comportamento descrito em `docs/DIAGRAM_CANVAS_AND_LINEAGE_UI.md`. |
| K14 | Busca, filtros e navegação | Busca e seleção de entidades, filtros e navegação contextual, deep links e histórico de modais. |
| K15 | Integridade de estado | Revisão otimista, transação, integridade referencial, histórico e não alteração de dados só por navegar. |
| K16 | Fluxos operacionais | Criar board, trocar board, editar entidades, acompanhar workflow, status e pendências; simplificação de autorização não elimina comandos. |
| K17 | Recursos não expostos por MCP | Preservar serviços/rotas/UI que permanecem úteis ao humano mesmo que não façam parte das 19 ferramentas. |
| K18 | Identidade do produto | Preservar experiência Pulse como referência; atualizar rótulos/versões e nomes binários exclusivamente quando necessário ao Lite. |

**Verificações específicas confirmadas no código 0.4.3:** `frontend/src/App.tsx` declara as cinco abas e modais de Help/linhagem; `frontend/src/components/layout/Header.tsx` importa `GuidelinesPanel`, `DesignSystemPanel`, `BoardSettingsForm`, `HelpPanel` e mantém estado de About; `frontend/src/components/traceability/LineageGraphModal.tsx` usa React Flow, modos de lineage/dependencies e relações como `precedes`; `frontend/src/components/analytics/AnalyticsPage.tsx` tem múltiplas visões; `docs/DIAGRAM_CANVAS_AND_LINEAGE_UI.md` registra requisitos de geometria e regressão.

## 4. Matriz fechada de modificações (MODIFY)

| ID | Alvo | Delta autorizado | O que NÃO muda |
|---|---|---|---|
| M01 | Distribuição | Monorepo `okto-pulse-lite`, **um `pyproject.toml`** na raiz, uma distribuição, módulos internos `src/core` e `src/pulse_lite`, um processo local UI+API+MCP, CLI `pulse-lite`. | Responsabilidades Core/adapter, dados, fluxos e componentes não são reduzidos por essa reorganização. |
| M02 | Exposição MCP | Camada fina de 19 operações agregadas com schemas completos; 8 resources operacionais, lazy-loading; mapear toda tool antiga a nova, REST/UI-only ou remoção autorizada. | Toda função humana e domínio não especificamente removidos. |
| M03 | Agent lifecycle | Mesmo agente pode criar, perguntar, responder, avaliar, executar, reportar e validar; `evaluate` continua etapa disponível; `revise` para mudança material. | Dados, histórico e rastreabilidade, UI e validações determinísticas. |
| M04 | Aprovações | Remover exigência obrigatória de segunda identidade/humano para prosseguir; manter ações de review e feedback opcionais onde fizer sentido. | Qualidade e regras de integridade. |
| M05 | Progresso | `pulse_next` e `pulse_report_progress` com métricas independentes de implementação e validação, escopo ativo, pendências e guia. | Cards, critérios, scenarios, relações, UI completa. |
| M06 | Evolução de escopo | Permitir critérios, scenarios, tasks e bugs em Spec `in_progress` sem reset global; recálculo correto. | Histórico, ownership, requisitos e relações. |
| M07 | Bugs corretivos | Relação `corrects`; Bug com critérios próprios; preservação de ownership do original; cenários compartilhados sem contagem dupla; resultados explícitos. | Fluxo de Bugs, traceability e regression UI. |
| M08 | Gates | Manter motor e configuração de board; alterar **apenas** as condições que dependam de aprovação formal, recibo, identidade segregada ou mecanismos removidos. Atualizar mensagens, validação e UI de settings em conjunto. | Gates de schema, cobertura, critérios, relações, estados, evidência informativa, concorrência e integridade. |
| M09 | Contexto do agente | Resolver guidelines/global+board, design system, recursos, decisões, gates e pendências relevantes determinística e versionadamente, com budget de tokens e paginação. | Hierarquia e semântica originais dos artefatos. |
| M10 | Analytics | Preservar entrada, organização visual e drilldown onde aplicáveis; simplificar somente métricas avançadas com dependência de automações removidas. Mínimo: board overview, coverage, delivery, progresso, status e pendências; remover somente painéis explicitamente aprovados na matriz final. | Não eliminar área de analytics nem substituir por números soltos. |
| M11 | KG / knowledge | Reusar mecanismos existentes de conhecimento necessários a search/proposals, recursos e rastreabilidade. Reduzir automações/cognitive governance somente por remoção explícita e dependência comprovada. | Não remover visualização de linhagem SDLC, que não equivale ao KG cognitivo. |
| M12 | Local startup | `pulse-lite serve [--home]` com auto-init não destrutivo; `pulse-lite init`; diretório `~/.pulse-lite`; lock, migrations, backup e compatibilidade reportada. | Não mexer nos stores 0.4.3 originais nem realizar conversão silenciosa. |
| M13 | Conteúdo Help/About | Atualizar instruções, tool names, versão, gates simplificados e licença do Lite. | Mesmos pontos de acesso e UX. |
| M14 | Segurança local | Remover RBAC/identidade por papel de agente; substituir guardas por modelo local simples explicitado e manter validação/isolamento de dados. | Não remover autenticação necessária para proteger um listener exposto na rede sem decisão específica. Default bind loopback. |

Para qualquer `MODIFY`, produzir um `before/after` de schema, regras, telas afetadas e testes; mudar apenas campos/fluxos listados. Campos de origem não usados pelo MCP mas usados pelo frontend continuam persistidos.

## 5. Remoções EXPLÍCITAS (REMOVE)

| ID | Escopo a remover | Limite e substituição |
|---|---|---|
| R01 | Gate obrigatório de aprovação humana | Substituir por avaliação/opinião opcional e gates determinísticos. |
| R02 | Segregação mandatória autor≠avaliador≠executor | Mesmo agente autorizado em toda a cadeia; manter autoria/revisão auditável. |
| R03 | Recibos formais, assinaturas e reservas de papéis | Manter revisão/histórico, idempotência e audit trail técnico. |
| R04 | RBAC complexo de agentes, equipes, grants e presets | Não eliminar entidade de board, configurações, dados nem operações humanas. |
| R05 | Coletores **obrigatórios** de evidência formal e emissores de recibo | Resultados, cenários, comandos/arquivos opcionais continuam registráveis; não apagar testes/evidências visuais. |
| R06 | Test Cards independentes | Decisão posterior do produto. Criar e executar testes como cenários da Spec. Preservar os Test Cards existentes para consulta e a rastreabilidade dos resultados. |
| R07 | Publicação de Core e Community como dois pacotes/distribuições Lite | Código incorporado ao monorepo, sem duas wheels ou path dependency. |
| R08 | Exposição MCP de centenas de operações antigas | Substituir por catálogo Lite, **não eliminar seus serviços internos ou funções UI**. |

**Não autorizadas:** remoção de Stories, Sprint, lineage, diagramas, guidelines, design system, resources, Help/About, board gates, analytics base, KB, assets, UI original. Se um subsistema (ex.: grafos avançados, telemetria, Sprint, sharing) parecer custoso, marcá-lo `KEEP` e registrar proposta de alteração separada; não cortar silenciosamente.

## 6. Fluxos de domínio e transição Lite

- Ideation e Refinement: `draft → evaluate → done`; `evaluate → draft` por revisão material; cancelamento permitido em estados não finais segundo regras da origem adaptadas.
- Spec: `draft → evaluate → in_progress → done`; revisão de avaliação retorna `draft`; reabrir concluída pode ir diretamente a `in_progress`; novos Cards/critério/scenario em andamento sem voltar à avaliação.
- Task/Bug: `not_started → in_progress → done`, incluindo blocked/resume/cancel/reopen conforme contratos; `report_progress` não muda automaticamente estado; pode registrar em `not_started` quando Spec `in_progress`; concluir bloqueado quando resolvido.
- Scenario novo em Card `done` com Spec em andamento pode receber validação sem reabrir; retrabalho material leva à reabertura ou Bug corretivo.
- Nenhuma transição pode apagar lineage, approvals históricas, decisões ou referências; caso exista migração sem significado Lite, preservar dados legados como histórico somente leitura.
- Gate de conclusão é função determinística de `board_policy + active_scope + revisions + progress + unresolved_blockers`, não um booleano codificado nem média de percentuais.

## 7. Progresso e semântica de cálculo

`implementation.percent = floor(100 * completed_active_criteria / active_criteria)` e `validation.percent = floor(100 * passed_current_unique_scenarios / active_unique_scenarios)`; denominador zero devolve `unknown` com numerador/denominador. `failed|blocked|not_run|stale` não são `passed`. Scenarios compartilhados contam uma vez na Spec; Card usa seu escopo. Critérios ainda sem Card entram no denominador da Spec; lacuna de critério sem Card ou Card sem critério é pendência estrutural, não progresso inventado. Atualizar conteúdo que invalida teste deve tornar a validação stale de forma rastreável. Acrescentar escopo pode reduzir percentuais sem perder resultados anteriores. Bugs `corrects` têm critérios próprios e podem assumir pendências explicitamente do original, sem dupla autoria, dupla contagem ou reabertura automática de ambos.

`pulse_next`: target, revision, lifecycle, policy/gates efetivos, métricas `{completed,total,percent}`, pendências paginadas `{id,kind,source_ref,blocking,reason,next_action}`, `total_pending`, até 3 ações recomendadas, e `related_bug` quando aplicável. Regras e recursos aplicáveis devem ter referência e versão. `pulse_report_progress`: request_id para idempotência, expected_revision, patches de criteria/scenarios, metadados opcionais; atomicidade por transação e retorno com snapshot do guia atualizado.

## 8. Catálogo MCP público — 19 ferramentas (MODIFY de contratos)

Nomes normativos, não meros aliases. O backend pode ter quantos serviços internos forem necessários; o transporte valida schema JSON e autorização local antes de delegar.

| Tool | Responsabilidade | Campos essenciais do INPUT | OUTPUT essencial |
|---|---|---|---|
| `pulse_project_save` | Criar/atualizar board e settings | `board_id?`, `expected_revision?`, `patch` estruturado (incl. gate_policy, guidelines, design_system refs), `request_id?` | board, revision, changed_fields, effective_policy |
| `pulse_list` | Lista paginada de entidades | `board_id`, `entity_type`, `filter?`, `cursor?`, `limit?`, `projection?` | items, next_cursor, total_hint |
| `pulse_read` | Ler entidade, context, lineage e resource fallback | `board_id`, `target_type`, `target_id?`, `profile?`, `cursor?` | entity/context/graph ou resource, revision, provenance |
| `pulse_next` | Pendências e recomendações | `board_id`, `target_type`, `target_id`, `cursor?`, `limit?` | metrics, blockers, next_actions, policy, revision |
| `pulse_discovery_save` | Story/Ideation/Refinement e perguntas | `board_id`, `kind`, `entity_id?`, `patch`, `expected_revision?` | entity, revision, relations |
| `pulse_spec_save` | Spec e conteúdo estruturado | `board_id`, `spec_id?`, `patch`, `expected_revision?` | spec, revision, validation_summary |
| `pulse_requirement_save` | Requisito FR/BR/TR/API | `board_id`, `spec_id`, `requirement_id?`, `kind`, `patch` | requirement, revision |
| `pulse_criterion_save` | Critério de implementação | `board_id`, `spec_id`, `criterion_id?`, `patch` | criterion, revision, ownership |
| `pulse_scenario_save` | Cenário de teste/validação | `board_id`, `spec_id`, `scenario_id?`, `patch` | scenario, linked_cards, revision |
| `pulse_card_save` | Task/Test/Bug e dependências | `board_id`, `spec_id`, `card_id?`, `card_type`, `patch` | card, revision, blockers |
| `pulse_report_progress` | Atualizar resultados atômicos | `board_id`, `card_id`, `request_id`, `expected_revision`, `criterion_results?`, `scenario_results?`, `summary?` | committed_results, card_revision, next |
| `pulse_resource_save` | KB/diagramas/mockups/anexos/artefatos | `board_id`, `scope_ref`, `resource_id?`, `resource_type`, `content_ref|content`, `patch?` | resource, revision, preview metadata |
| `pulse_relation_save` | Relações do domínio, inclui `precedes`/`corrects` | `board_id`, `source`, `target`, `relation_type`, `operation`, `expected_revision?` | relation, revision, graph_impacts |
| `pulse_decision_save` | Decisões e supersedence | `board_id`, `scope_ref`, `decision_id?`, `patch` | decision, revision, supersedes |
| `pulse_message_post` | Conversa, pergunta, resposta e choices | `board_id`, `scope_ref`, `message_type`, `body`, `reply_to?` | message, thread_revision |
| `pulse_transition` | Estado de entidade | `board_id`, `entity_ref`, `action`, `expected_revision`, `reason?` | state, revision, gates |
| `pulse_retire` | Arquivar/cancelar/retirar e restaurar quando permitido | `board_id`, `entity_ref`, `action`, `reason?`, `expected_revision` | lifecycle_result, impacts |
| `pulse_knowledge_search` | Buscar conhecimento/recurso | `board_id?`, `query`, `scope?`, `limit?` | hits, source_refs, revisions |
| `pulse_knowledge_propose` | Propor atualização de conhecimento | `board_id`, `scope_ref`, `proposal`, `source_refs`, `request_id?` | proposal, revision, status |

### Regras obrigatórias dos schemas

- **Não considerar a tabela acima JSON Schema final**. O Codex deve produzir 19 schemas input, 19 output e entidades/respostas em JSON Schema draft 2020-12, derivando enums, limites e campos reais da origem e dos deltas; **nenhuma propriedade original que a UI usa pode desaparecer por omissão de uma tool**.
- `additionalProperties:false` no envelope de entrada; `oneOf` e discriminadores para subtipos; IDs estáveis; `expected_revision` obrigatório em mutações concorrentes de existentes; `request_id` em gravações reexecutáveis.
- Separar `patch` de `create`; ausência de campo = preserve; `null` = limpar apenas se explicitamente suportado; não fazer overwrite global por DTO parcial.
- Modelos de autorização removidos não podem permanecer como obrigatoriedade oculta; erros tipados `VALIDATION_ERROR`, `CONFLICT`, `POLICY_BLOCKED`, `NOT_FOUND`, `UNSUPPORTED_ACTION`, `STORE_INCOMPATIBLE` com `details` e `retryable`.
- Ordenação, paginação e limites definidos por entidade; nunca carregar todo board por padrão. Garantir binding de lineage/dependencies mesmo sem uma ferramenta dedicada de grafo: `pulse_read(target_type="lineage")` precisa servir a UI via REST equivalente e API; não colapsar `precedes` em mera string.
- Se um schema do R3 conflitar com um campo em uso pelo frontend 0.4.3, preservar o modelo do frontend; modificar a projeção MCP, não amputar a entidade.
- Gerar `schema_diff.md` para cada operação antiga de origem: mapeamento de input/output, tipos preservados e modificados, defaults, erros e callers de UI/API. Nenhuma ferramenta antiga pode ficar sem classificação de mapeamento.

### Exemplo normativo de envelope de alteração (não substitui schema final)

```json
{
  "board_id":"board-id",
  "card_id":"card-id",
  "request_id":"uuid-stable-per-attempt",
  "expected_revision":12,
  "criterion_results":[{"criterion_id":"crit-1","status":"done"}],
  "scenario_results":[{"scenario_id":"scenario-1","status":"passed","validated_revision":8}],
  "summary":"Implemented and validated"
}
```

**Erros de contrato são bloqueantes**: qualquer campo do modelo original consumido por telas preservadas precisa permanecer disponível na API REST ou em serviços internos, independentemente do formato reduzido MCP.

## 9. Oito resources MCP operacionais

1. `bootstrap`: descoberta do fluxo, seleção do board, `pulse_next` e budgets.
2. `discovery`: Story, Ideation, Refinement, Q&A e transições.
3. `specification`: Specs, requirements, criteria, scenarios, decisions, gates.
4. `execution`: Cards, relações, bloqueios, dependencies e Bugs.
5. `progress`: relatórios, validação, stale, recálculo, closeout.
6. `project-resources`: guidelines, design systems, KB, diagrams, mockups, attachments e precedência de escopos.
7. `knowledge`: search, propostas, fontes/versionamento.
8. `recovery`: revisão, idempotência, conflitos, backup, retomada.

Cada resource possui URI real, version, hash, conteúdo normativo, exemplos e orçamento; `pulse_read` oferece fallback idêntico. Não confundir estes **documentos de orientação MCP** com os **Resources da UI** (KB, diagramas etc.), que continuam existindo como domínio e interface.

## 10. Configuração de board e gates (contrato obrigatório)

O Codex deve extrair do original os **campos exatos** de `BoardSettingsForm`, painéis relacionados, serviços, DTOs e persistência. Preservar todos, exceto controles de RBAC/approval removidos. Definir `board_policy` tipada, versionada, persistida e resolvida por board, com:

- políticas de autoria e passagem de fases, stages habilitados e thresholds existentes;
- qualidade/cobertura de requisitos, critérios, scenarios e relação com Tasks;
- vinculação e readiness de resources, guidelines e design system;
- regras de evidências/validação remanescentes (sem coletores obrigatórios removidos);
- critérios de conclusão de Task/Bug/Spec, incluindo bloqueios e stale;
- preferências de diagnóstico e apresentação que já existam.

Cada gate contém ID estável, origem, `enabled`, `severity` quando aplicável, configuração detalhada tipada, scope, revision e `evaluation_reason`. Um gate desligado não desaparece da UI; é mostrado com estado, razão e resultado. Política resolvida: `global defaults -> board overrides -> applicable entity context`, observada a precedência real do produto. APIs `GET board settings`, `PATCH board settings`, `GET effective gates`, `GET gate evaluation` devem preservar consumidores existentes; endpoints concretos serão inventariados em vez de adivinhados.

**Teste crítico:** duas boards com thresholds distintos produzem decisões diferentes, `pulse_next` corresponde ao gate computado, e alterações no painel persistem após restart. O modelo local não decide arbitrariamente se pode ignorar o gate; qualquer override permitido precisa ser operação explícita e registrada.

## 11. Guidelines e design system

**Guidelines**: preservar catálogo e conteúdo, revisions, estados, escopo global/board, vinculação, hierarquia, ordenação/precedência, condições de aplicabilidade, preview, histórico e CRUD; reusar serviço original. A leitura de contexto deve devolver `effective_guidelines` com `{id,revision,scope,source,priority,content_ref/hash}` e razões de seleção. Mudanças no texto invalidam caches/avaliações afetadas conforme contratos reais, sem reaplicar silenciosamente versões antigas.

**Design system**: preservar conteúdo estruturado, tema/tokens/component patterns quando existirem, defaults globais/por board, vinculação, revisão, editor, preview, consumo por mockups/diagramas, versão efetiva e propagação. Não substituir por campo string. Mockup HTML/Tailwind deve renderizar com as regras de sanitização originais; SVG/HTML não são executados sem política de segurança da origem.

## 12. Resources, UI e analytics

O primeiro commit de frontend do Lite deve ser uma cópia que **compila e é visualmente equivalente ao 0.4.3**, antes de remover controles específicos. Capturar screenshots de todas as telas/modal/menus, no mínimo desktop e mobile, baseline e Lite, e comparar; diferenças permitidas são somente das entradas na matriz. Mantêm-se navegação, detalhes contextuais, tabs, empty states, menus, theme, Help/About, recursos por entidade, renderizadores de Mermaid/mockup, bibliotecas de diagramas e preview.

**Analytics Lite**: conservar a tela e navegação de analytics. Implementar views de overview, board, coverage, delivery/progresso, status/pending e drilldown de entidade. Para views avançadas existentes (`flow-health`, `KG effectiveness`, `bug clusters`, etc.) manter como `KEEP` até decisão explícita por view; se backend original puder ser conservado, priorizar reuso. Não alegar que 'analytics simplificado' permite excluir a página ou trocar por três contadores.

**Lineage**: preservar modos `lineage`/`dependencies`, arestas direcionais, `precedes`, painéis de caminhos, status/minimap, zoom/pan/fullscreen, seleção e abertura de detalhes. Criar fixture com branching, merge, relações cruzadas, dependências circulares (detectadas e sinalizadas) e links para Bugs; assertar nenhuma aresta perdida e posicionamento correto.

## 13. Estrutura de repo e empacotamento

```text
okto-pulse-lite/
  pyproject.toml                   # único projeto e artefato Python
  src/
    core/                         # domínio, aplicação, contracts, gates, graph policy
      domain/
      application/
      services/
      ports/
      contracts/schemas/
    pulse_lite/                   # edição local: CLI, API/MCP, SQLite, Grafx, FS, composição
      cli/
      adapters/
      transport/
      resources/
      web/                        # bundle compilado
  frontend/                       # código fonte original, adaptações aprovadas
  tests/
  inventory/
  docs/
```

O layout é orientador quanto a subpastas, mas inegociável quanto a `src/core`, `src/pulse_lite`, raiz única e artefato único. Preservar portas/interfaces ou mover mecanicamente conforme dependências existentes. Core não importa `pulse_lite`. Adapters chamam Core por interfaces públicas. SQLite stores/revisões/schema e assets são distribuídos no pacote. `pulse-lite serve` sobe UI/API/MCP numa composição local sem precisar rodar processos separados de Core/Community. Node só no build privado, não na operação cotidiana.

## 14. Plano de execução do Codex: fases e gates

**P0 — Congelamento e inventário.** Fixar SHAs, snapshot do Lite antigo, checksums, ferramentas, modelos, UI, rotas, gates, testes. Gerar matriz completa e dependências. **Não editar código antes da aprovação interna da matriz pelo requisito 'default KEEP'.**

**P1 — Transplante funcional.** Construir a árvore limpa a partir de Core + Community; validar funcionalidade 0.4.3 antes das remoções. Sem redesenhar UI. Gerar screenshots baseline e smoke de páginas/fluxos.

**P2 — Empacotamento.** Unificar import paths e dependências sem mudar comportamentos. Testes de instalação wheel em ambiente externo ao checkout; smoke `serve/init` e endpoints.

**P3 — Governança subtrativa.** Aplicar R01–R06 com diffs mínimos; alterar estados e gates M03–M08 preservando os demais. Testes de workflow e histórico.

**P4 — MCP e contexto.** Montar 19 tools e 8 resources, com schemas finais e crosswalk completo. `project-resources` e contexto efetivo dos agentes. Garantir paridade de serviços UI/REST não-MCP.

**P5 — Progresso e correções.** Implementar percentuais, `next`, `report_progress`, stale, crescimento de Spec e bugs `corrects`; testar atomicidade/repetição/concorrência.

**P6 — Ajustes estritamente autorizados de UI e analytics.** Remover somente controles de governança inexistentes e adaptar nomenclatura. Capturas/diffs auditáveis. Nenhuma eliminação de tabs, recursos, Help/About, lineage ou board settings.

**P7 — Distribuição, dados e recuperação.** Auto-init, diretório novo, backup, migrations, lock, sem adulterar base original. Instalação limpa e atualização suportada com recusa segura de schema incompatível.

**P8 — Validação de aceites e avaliação local.** Golden fixtures, unit, integration, API, MCP schemas, Playwright visual, pacote externo, modelo local em três cenários: instrução direta vs Pulse completo vs Pulse Lite; medir tool calls, token cost, tarefas concluídas, correção do guia, latência, taxa de erro. Relatar regressões e limitações reais.

Nenhuma fase autoriza retirar uma capacidade não classificada. Se a migração encontrar dependência circular ou custo inesperado, preservar e registrar bloqueio/proposta, não amputar.

## 15. Matriz de aceites iniciais — verificações obrigatórias

**A01** SHA/tag 0.4.3 de ambos fixados; **A02** inventário integral de ferramentas, REST, UI, domínio e gates; **A03** cobertura 100% das entradas inventariadas; **A04** mudanças só em entradas MODIFY/REMOVE; **A05** cada remoção tem justificativa/efeito e testes de ausência.

**A06** cinco abas idênticas; **A07** stories CRUD; **A08** ideation/refinement/spec/task CRUD; **A09** modal de lineage acessível; **A10** `precedes` persistido e renderizado; **A11** modos lineage/dependencies; **A12** graph navigation + minimap + status; **A13** zoom/pan/fullscreen; **A14** ausência de escrita ao abrir diagrama.

**A15** board settings sem perda de campos não removidos; **A16** gates editáveis, persistentes e efetivos; **A17** duas policies diferentes decidem de forma diferente; **A18** guidelines CRUD/revisões/escopos; **A19** guidelines entram no contexto; **A20** design system CRUD e vinculação; **A21** mockup aplica versão correta do design system; **A22** Help e About intactos.

**A23** KB CRUD/preview; **A24** Mermaid/diagrama CRUD/preview; **A25** HTML mockup CRUD/sanitização/preview; **A26** recursos em detalhe de entidade; **A27** links cruzados não quebrados; **A28** página Analytics acessível; **A29** overview e filtros; **A30** coverage correta; **A31** delivery/status/pendências; **A32** drilldown.

**A33** um projeto Python; **A34** um único wheel; **A35** `src/core` interno; **A36** `src/pulse_lite` interno; **A37** UI+API+MCP no processo instalado; **A38** `serve` auto-init idempotente; **A39** SQLite/revisions/locks; **A40** backup/recusa de stores incompatíveis.

**A41** 19 tools exatamente; **A42** 8 resources exatamente; **A43** todos os schemas JSON validam; **A44** tool crosswalk sem órfão; **A45** UI tem acesso a serviços não expostos no MCP; **A46** erros tipados e idempotência; **A47** concorrência otimista.

**A48** autor=avaliador permitido; **A49** sem aprovação humana obrigatória; **A50** gates estruturais ainda bloqueiam quando configurados; **A51** mesma Spec aceita novo escopo em andamento; **A52** recalcula percentuais sem apagar progressos; **A53** cenário compartilhado contado uma vez; **A54** resultados stale não aprovam; **A55** Bug corrects não reabre automaticamente original; **A56** report + next atômico; **A57** Card sem critérios aparece como pendência; **A58** Spec com critérios órfãos não obtém conclusão falsa.

**A59** interface desktop comparada baseline por screenshots; **A60** mobile comparado; **A61** no unauthorized UI removal; **A62** acessibilidade/navegação; **A63** cards/bugs/tests continuam na UI; **A64** estado/links persistem após restart; **A65** packaging sem Node em runtime; **A66** nenhum banco legado modificado; **A67** execução funcional de instalação fora do checkout; **A68** logs e relatório de cobertura de preservação.

Estes **68 aceites iniciais não são inventário exaustivo do produto**: o Codex deve gerar novos casos automaticamente para cada entrada KEEP e MODIFY da árvore 0.4.3, sempre adicionando, nunca substituindo os aceites acima por testes triviais. Entrega só é aceita quando **todos** os aceites aplicáveis passarem com evidências.

## 16. Entregáveis obrigatórios no PR do Codex

1. `BASELINE_LOCK.md` com SHAs, tool counts **medidos**, testes e hashes de baseline.
2. `inventory/` completo + `CHANGE_MATRIX.csv` preenchido e auditável.
3. `docs/DELTA.md` por arquivo/componente/endpoint/entidade, com before/after e motivo.
4. `contracts/` com JSON schemas reais de 19 inputs, 19 outputs, entidades e resources, exemplos válidos/inválidos, schema diffs.
5. `MCP_TOOL_CROSSWALK.csv` com cada tool da origem e destino/justificativa.
6. `GATE_MATRIX.csv` com cada gate original, configuração UI/serviço, ação, regra resultante e testes.
7. `UI_PRESERVATION_REPORT.md`, screenshots baseline/Lite e Playwright.
8. Código instalável e scripts de build/test/serve.
9. `ACCEPTANCE_REPORT.md` com resultado dos 68 aceites e dos novos gerados, referência a testes e falhas.
10. `EVALUATION.md` com métricas reais do Lite vs baseline e limitações; não inventar resultados.

## 17. Casos limítrofes e anti-patterns proibidos

- Remover um menu porque o contrato MCP não o menciona: **proibido**.
- Tornar gate fixo, antes configurável: **proibido**.
- Substituir Guidelines/Design System por 8 regras textuais: **proibido**.
- Devolver um `project_summary` sem guidelines/gates/resources efetivos e chamar isso de contexto: **proibido**.
- Trocar diagram/lineage React Flow por lista de IDs: **proibido**.
- Encolher painel Settings porque auth/RBAC desapareceu: **proibido** (retirar apenas controles de RBAC).
- Preservar os registros históricos de `Test`. O planejamento e a execução novos usam os cenários da Spec.
- Excluir KG/Analytics por serem “avançados” sem marca REMOVE: **proibido**.
- Reimplementar modal visualmente parecido, mas sem keyboard/help/history: **proibido**.
- Assumir que ferramenta MCP de nome preservado mantém semântica: **proibido** sem schema crosswalk.

## 18. Referências verificadas (baseline de leitura, não inventário completo)

- Core `v0.4.3`: https://github.com/OktoLabsAI/okto-pulse-core/blob/v0.4.3/README.md
- Community `v0.4.3`: https://github.com/OktoLabsAI/okto-pulse/blob/v0.4.3/README.md
- Arquitetura Community: https://github.com/OktoLabsAI/okto-pulse/blob/v0.4.3/docs/ARCHITECTURE.md
- Navegação e abas: https://github.com/OktoLabsAI/okto-pulse/blob/v0.4.3/frontend/src/App.tsx
- Header/settings: https://github.com/OktoLabsAI/okto-pulse/blob/v0.4.3/frontend/src/components/layout/Header.tsx
- Abas: https://github.com/OktoLabsAI/okto-pulse/blob/v0.4.3/frontend/src/components/board/BoardStageContent.tsx
- Lineage: https://github.com/OktoLabsAI/okto-pulse/blob/v0.4.3/frontend/src/components/traceability/LineageGraphModal.tsx
- Canvas/lineage requirements: https://github.com/OktoLabsAI/okto-pulse/blob/v0.4.3/docs/DIAGRAM_CANVAS_AND_LINEAGE_UI.md
- Analytics: https://github.com/OktoLabsAI/okto-pulse/blob/v0.4.3/frontend/src/components/analytics/AnalyticsPage.tsx
- Changelog 0.4.3: https://github.com/OktoLabsAI/okto-pulse/blob/v0.4.3/docs/RELEASE-NOTES.md

**Nota de acurácia:** os itens acima foram efetivamente lidos via conector GitHub na elaboração desta especificação. O inventário total dos arquivos, schemas e gates requer checkout e varredura automatizada dos tags. Números da documentação de origem sobre total de tools variam por snapshot; nenhuma contagem do upstream deve ser tratada como medição deste plano.
