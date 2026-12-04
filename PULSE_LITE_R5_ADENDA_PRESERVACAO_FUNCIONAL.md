# Pulse Lite R5 — Adenda normativa de preservação funcional e deltas explícitos

**Versão:** R5-A1 · **Data:** 19/11/2026 · **Destinatário:** Codex · **Status:** direcionamento obrigatório para a reconstrução em curso

## 0. Como aplicar este documento

Esta adenda **complementa** a R5 `PLAN.md`, `CHANGE_MATRIX.csv`, contratos e handoff existentes; não é uma instrução para reiniciar ou reescrever novamente o produto. Serve para reforçar funções essenciais que foram pouco detalhadas, especificar uma **modificação autorizada** das guidelines e esclarecer o uso de **Mermaid** para diagramas de arquitetura. Para esses assuntos, esta adenda prevalece sobre orientações genéricas ou conflitantes da R5. Fora deles, vale integralmente a R5 e, acima de tudo, a regra **DEFAULT KEEP**.

**Baseline obrigatório:** tags `v0.4.3` dos repositórios `OktoLabsAI/okto-pulse-core` e `OktoLabsAI/okto-pulse`. O código do Lite/R3 anterior não constitui baseline. **A API e os modelos exatos do upstream devem ser inventariados e fixados em SHA antes de qualquer alteração; nomes e exemplos conceituais neste documento não autorizam criar um segundo domínio ou alterar contratos existentes por aproximação.**

**Regra operacional:** só `REMOVE` ou `MODIFY` expressamente especificados autorizam diferenças. `KEEP` compreende interface, regras, serviços internos, APIs, persistência, versionamento e testes. A redução do catálogo MCP, do custo de tokens ou de burocracia de governança **não** permite apagar capacidades da UI ou mecanismos determinísticos.

## 1. Matriz complementar de escopo

| ID | Área | Classificação | Decisão fechada |
|---|---|---|---|
| A1-01 | Code fingerprint | **KEEP** | Preservar coleta/cálculo e consulta, identidade/referências do código e respectivos vínculos, nos contratos efetivamente existentes na 0.4.3. |
| A1-02 | Code metrics e referências de código | **KEEP** | Preservar métricas determinísticas, proveniência, escopo, atualização e apresentação originais; não substituir por contadores genéricos. |
| A1-03 | Brownfield / estrutura de projeto | **KEEP** | Preservar descoberta e estrutura do repositório/projeto e sua utilização em ideation/refinement/spec/decisions, conforme implementadas na origem. |
| A1-04 | Decisões técnicas e arquiteturais | **KEEP** | Preservar decisões, motivações, alternativas, vínculos com entidades e código, revisões e supersedência. |
| A1-05 | Delivery e métricas de completude | **MODIFY** | Preservar apresentação e relacionamentos originais; aplicar semântica determinística de progresso/validação definida pela R5 (§7), sem reduzir a dashboard superficial. |
| A1-06 | Gates de discovery/ideation/refinement/spec | **MODIFY** | Preservar todos os gates determinísticos e configuração por board; retirar somente exigências formais de aprovação/identidade/recibos explicitamente removidas na R5. |
| A1-07 | Gates de entrega de Task/Test/Bug e Spec | **MODIFY** | Preservar bloqueios, cobertura, critérios, cenários, relações, stale e constraints; ajustar semântica de lifecycle/progresso conforme R5, não eliminá-los. |
| A1-08 | Resources: KB, anexos e referências | **KEEP** | Preservar CRUD, escopos, vinculação à entidade/board, busca, preview, histórico e persistência. |
| A1-09 | Resources: mockups | **KEEP** | Preservar criação/edição, preview, segurança, associação ao contexto e uso de design system. |
| A1-10 | Diagrama de arquitetura em Resources | **MODIFY restrito** | Orientar autor/agente a representar novos diagramas de arquitetura em **Mermaid** e disponibilizar renderização visual. Não eliminar recursos existentes por omissão; qualquer editor/variante anterior não equivalente exige classificação e autorização específica. |
| A1-11 | Visualizador de lineage/dependencies e precedência | **KEEP** | Preservar grafo interativo do SDLC, `precedes`, modos, interações e navegação. **Não se confunde** com diagrama de arquitetura Mermaid. |
| A1-12 | Guidelines — catálogo, regras e aplicabilidade | **KEEP** | Preservar CRUD, versões, escopos, resolução de precedência, associação ao board, contexto do agente e gates determinísticos pertinentes. |
| A1-13 | Guidelines — métricas customizáveis definidas pelo usuário | **REMOVE restrito** | Remover somente a capacidade de **definir/configurar métricas customizadas associadas às guidelines** e os controles/contratos exclusivos dessa capacidade, após inventário de dependências. Não remover métricas nativas, Code Metrics, Delivery, políticas, guidelines ou histórico. |
| A1-14 | Design System | **KEEP** | Preservar catálogo, tokens/estrutura, versões, editor, previews, vinculação ao board e aplicação aos mockups. |
| A1-15 | UI de board settings, Resources, guidelines, design system, delivery e gates | **KEEP/MODIFY pontual** | Mesmas abas, menus, acessos e fluxos da 0.4.3, exceto controles expressamente identificados como removidos. |

### Limites importantes

1. **Fingerprint não é telemetria:** fingerprint e Code Metrics são informações determinísticas sobre o código. Não confundí-las com métricas customizáveis de guidelines, nem com analytics genérico.
2. **Mermaid não substitui o grafo SDLC:** somente a **autoria/representação de diagramas arquiteturais** deve orientar uso de Mermaid. O canvas/linhagem/dependências continua com o comportamento interativo da 0.4.3.
3. **Diretriz de Mermaid não é licença ampla para apagar editores:** se houver editor arquitetural legado, identificar sua capacidade e usuários; preservar a funcionalidade enquanto não houver mapeamento 1:1 e decisão explícita de substituição. Essa adenda não autoriza apagar qualquer outra modalidade de recurso.
4. **Remoção de métricas customizáveis não afeta cálculo de delivery:** percentuais e gates determinísticos continuam obrigatórios, mesmo que a configuração de uma guideline não permita cadastrar novas métricas.
5. **Sem métricas inventadas:** reproduzir o catálogo e semântica reais das Code Metrics/fingerprint da origem. Não criar índices sintéticos arbitrários nem declarar paridade com base apenas em nomes de campos.

## 2. Code Fingerprint, Code Metrics e brownfield — preservação testável

O Codex deve identificar no upstream **as entidades, arquivos, funções, serviços, comandos, DTOs, schemas, telas e persistência concretos** associados a cada capacidade, registrar o crosswalk e conservar os comportamentos relevantes. O inventário deve discriminar: origem da análise, versão/commit/ref de código quando disponível, caminho/identificador estável, escopo do projeto, timestamp/revisão e relações para entidades SDLC, conforme o modelo real. Se a origem não oferecer determinado campo, registrar `NOT_IN_BASELINE` em vez de inventar.

Fluxos a proteger:

- Analisar/registrar fingerprint e métricas do projeto no caminho suportado pelo upstream; consultar os dados posteriormente sem recalcular silenciosamente durante navegação.
- Referenciar caminhos/arquivos/componentes pertinentes em ideations, refinements, specs, requirements, decisões e resources **onde o upstream permitir**.
- Preservar estrutura brownfield e documentação de arquitetura/decisões, com relacionamento rastreável ao código, sem transformar campos estruturados em texto genérico.
- Manter proveniência e tratamento de referências desatualizadas conforme regras originais; divergências entre revisão armazenada e código atual não devem ser declaradas automaticamente como verificadas.
- Preservar o uso determinístico dessas informações por contexto do agente e gates **quando configurado no baseline**. Se a tool MCP específica for agregada/removida da superfície pública, prover caminho de acesso equivalente pela tool Lite, resource, REST ou serviço interno com schema documentado.

**Artefato obrigatório:** `docs/CODE_INTELLIGENCE_PRESERVATION.md` com lista de componentes originais, tabelas de modelo/campo, rota/tool antiga → destino, capturas das telas, casos de uso brownfield e evidência de testes.

## 3. Delivery, implementação e validação — regras normativas

A entrega deve manter uma **visão operacional** por Task/Test/Bug, Spec e board, com indicadores, estado, pendências e drilldown até cada critério e cenário; os dados não podem ser simulados no frontend.

Conforme R5 §7, computar **separadamente**:

```text
implementation.completed = número de critérios ativos concluídos
implementation.total     = número de critérios ativos
implementation.percent   = floor(100 * completed / total), quando total > 0

validation.passed         = número de cenários ativos, únicos,
                            válidos na revisão corrente, com status passed
validation.total          = número de cenários ativos únicos
validation.percent        = floor(100 * passed / total), quando total > 0
```

Para denominador zero, retornar `unknown` (não `100%`), preservando numerador e denominador. `failed`, `blocked`, `not_run` e `stale` **não** são `passed`. Scenarios compartilhados contam uma vez por Spec; critérios sem Task responsável entram na pendência e não podem gerar conclusão indevida. Resultados devem estar vinculados à revisão/escopo validados, ser invalidados como `stale` quando aplicável e preservar histórico. A adição de critérios, tarefas ou cenários pode reduzir percentuais sem apagar resultados anteriores.

**Conclusão não é média de percentuais.** Um Card/Spec somente avança quando o gate efetivo do board aceitar as condições estruturais e de validação exigidas. `report_progress` registra resultados, não altera lifecycle implicitamente; a transição usa gate determinístico e retorna motivos tipados de bloqueio.

Entregar a implementação com: projeção API/REST e MCP compatíveis; `pulse_next` com métricas, bloqueios, ações e revisão; `pulse_report_progress` com controle de concorrência, idempotência e atomicidade; UI com progressos separados e drilldown; testes de escopo ativo, revalidação, Bugs `corrects`, critérios órfãos, cenários compartilhados e reinicialização.

## 4. Gates — preservar mecanismo e configuração

Inventariar **cada gate 0.4.3** em `GATE_MATRIX.csv` com: ID, entidade/estágio, propósito, condição, dependências, nível (global/board), estado default, parâmetros, interface, serviço, ação Lite, motivação e testes. Gates de avaliação de **Ideation**, **Refinement**, **Spec** e gates de **Task/Test/Bug/Delivery** permanecem. Os mecanismos que tratam requisitos, critérios, cobertura, estrutura, dependências, inconsistências e dados obrigatórios continuam determinísticos.

Permitidas somente as alterações já definidas pela R5: remoção da aprovação humana obrigatória, segregação mandatória de agente/autor/avaliador, recibos formais e coletores de evidência obrigatória retirados; e adaptações de lifecycle/progresso. Não remover `evaluate`, revisões, feedback, diagnóstico, estado de gate, razões de bloqueio ou parametrização por board. Configuração deve persistir e aparecer nas telas existentes. Duas policies diferentes devem poder produzir decisões distintas sobre o mesmo conjunto de dados, de maneira previsível.

O resultado precisa distinguir `passed`, `blocked`, `not_applicable` e `disabled` quando compatível com a origem; preservar explicações de decisão. Qualquer override autorizado deve ser explícito e auditável, não um bypass implícito por agente.

## 5. Resources e Mermaid — divisão clara de responsabilidades

### 5.1 Knowledge Base e recursos

Preservar a área original de Resources e seus pontos de acesso por board/entidade, incluindo KB, anexos, referências, conteúdo, revisões, listagem, edição, busca e previews na medida existente no upstream. Conteúdo deve continuar disponível para contextos e decisões dos agentes com referência, escopo e revisão. Sem migrar dados estruturados para um blob textual genérico.

### 5.2 Diagramas de arquitetura

Ao produzir **novo** diagrama arquitetural, o agente deve preferir Mermaid com uma instrução operacional do tipo:

> Para representar arquitetura, gere um diagrama Mermaid válido e editável, armazene o **texto-fonte Mermaid** como resource vinculado ao board/entidade, apresente um preview visual seguro e mantenha revisão/histórico e vínculo com decisões e documentação relevante.

Suportar preview e reedição do fonte, sem exigir geração de imagem rasterizada. Erros de sintaxe devem ser visíveis e não podem corromper a versão anterior. Respeitar sanitização e política de execução/renderização local. Não supor que todo diagrama seja de arquitetura, nem converter automaticamente grafos de linhagem para Mermaid.

### 5.3 Mockups

Manter espaço para mockup, edição/preview e associação a Spec, Refinement ou outra entidade suportada pelo upstream; preservar o design system efetivo e suas versões. Não converter mockup em anexos não editáveis, nem desativar previews HTML/Tailwind/artefatos suportados por uma decisão sobre Mermaid.

## 6. Guidelines — uma remoção cirúrgica, não simplificação do módulo

**KEEP:** criação/edição/exclusão conforme permissões do Lite, catálogos globais e locais, associação a board, versões, conteúdo estruturado, prioridades, resolução de escopo, contexto de agente, histórico, avaliação/efeitos de regras pertinentes.

**REMOVE APENAS:** capacidade de usuários configurarem/criarem **métricas customizadas vinculadas às guidelines** — seus formulários exclusivos, validação de definição e processamento estritamente dependente desse recurso, **depois** de mapear campos e consumidores reais do 0.4.3. A opção de remover métricas customizadas não elimina validação de guidelines e não autoriza eliminar métricas nativas de nenhuma outra área.

Migração/compatibilidade: não descartar silenciosamente configurações históricas. Se houver dados legados, preservar em leitura/auditoria, ou definir migração não destrutiva e testada com relatório. A ação de editar uma guideline com um `patch` parcial não pode apagar metadados não relacionados. Registrar o antes/depois em `docs/GUIDELINES_CUSTOM_METRICS_DELTA.md` (UI, storage, schema, gates, APIs e estratégia de compatibilidade).

## 7. Design System — KEEP integral

Preservar a experiência de cadastro, escopo, associação ao board, revisões, tokens/temas/padrões/componentes efetivamente existentes, editor e preview. O agente deve resolver a versão efetiva no contexto, com precedência da origem. Mockups devem usar os tokens e regras aplicáveis. **Não** substituir por um campo de texto simples. A remoção de métricas customizadas de guidelines não afeta design system.

## 8. Contratos, persistência e validação cruzada

Para cada funcionalidade desta adenda, adicionar uma linha à matriz R5 com `baseline_symbol`, arquivo/rota real, classificação, justificativa, alterações de schema, consumidores UI/REST/MCP e teste. **Nenhum nome de tool ou campo inventado aqui substitui o contrato derivado do upstream.** Contratos de cada `MODIFY` devem mostrar diferenças de request/response, semântica, valores nulos, defaults, revisão, erros e compatibilidade; `KEEP` deve demonstrar equivalência funcional. Preservar backups e não modificar bancos originais.

### Critérios de aceite incrementais — A69–A92

- **A69** Code fingerprint do 0.4.3 inventariado e funcional no Lite, com proveniência e consulta.
- **A70** Code Metrics originais preservadas com definição, cálculo e resultados verificáveis em fixtures do upstream.
- **A71** Referências de código/arquivos e identificação de projeto mantidas, sem perda em serialização/persistência.
- **A72** Estrutura brownfield preservada e consultável no fluxo suportado pela origem.
- **A73** Vínculos code intelligence → Refinement/Spec/decisão acessíveis onde existentes no upstream.
- **A74** Decisões arquiteturais com revisão, vínculos e supersedência testadas.
- **A75** Delivery apresenta implementação e validação separadamente, com denominador e revisão.
- **A76** Denominador zero retorna `unknown` e não conclui automaticamente.
- **A77** Critério órfão e scenario não validado impedem false-positive de conclusão quando gates aplicáveis.
- **A78** Scenario compartilhado conta apenas uma vez na Spec.
- **A79** Mudança relevante de escopo/revisão invalida resultados stale e recalcula indicadores corretamente.
- **A80** `pulse_next` e `pulse_report_progress` mantêm idempotência, atomicidade, revisão e razões de bloqueio.
- **A81** Gates de Ideation, Refinement e Spec permanecem em serviço e na UI.
- **A82** Gates de Task/Test/Bug/Delivery são configuráveis por board e bloqueiam transições indevidas.
- **A83** Duas políticas diferentes produzem resultados determinísticos distintos, persistidos após restart.
- **A84** Resources e KB mantêm CRUD, edição, preview, escopo, versão e links existentes.
- **A85** Mermaid arquitetural pode ser criado, renderizado e reeditado a partir do fonte versionado.
- **A86** Erro de Mermaid não destrói resource anteriormente válido.
- **A87** Lineage/dependencies/`precedes` preservados em sua UI e motor original, independentes de Mermaid.
- **A88** Mockup HTML/artefatos suportados mantêm editor, preview seguro e vínculo à entidade.
- **A89** Guidelines mantêm CRUD, versões, escopos, associação e resolução de precedência.
- **A90** Definição de **métricas customizáveis associadas a guidelines** deixa de existir na UI e em contratos novos, sem remover métricas nativas ou dados legados sem política.
- **A91** Design System mantém CRUD, conteúdo estruturado, versões, associação e aplicação nos mockups.
- **A92** Diff de UI/REST/MCP/storage e testes demonstram nenhuma remoção colateral fora da matriz.

Esses aceites **somam-se** aos A01–A68 e aos testes por inventário da R5. Nenhum aceite é aprovado só porque o componente renderiza: deve existir teste de ida e volta de dados, persistência e regra determinística. Se determinada capacidade atribuída ao upstream não existir na versão pinada, marcar `NOT_IN_BASELINE` com evidência concreta, sem simular sua existência ou afirmar que o requisito foi atendido.

## 9. Entregáveis e sequência de implementação

1. Atualizar `CHANGE_MATRIX.csv`, `inventory/`, `GATE_MATRIX.csv` e os crosswalks para incluir A1-01–A1-15; registrar hashes/SHAs fixos.
2. Registrar os deltas específicos de **Mermaid arquitetural** e **métricas customizadas das guidelines**, sem executar nenhuma remoção colateral.
3. Executar testes baseline direcionados de fingerprint, code metrics, brownfield, decisões, delivery, gates, resources e design system.
4. Implementar apenas os `MODIFY`/`REMOVE` autorizados e provar paridade dos `KEEP` por testes de serviço e navegador.
5. Publicar evidências em `CODE_INTELLIGENCE_PRESERVATION.md`, `GUIDELINES_CUSTOM_METRICS_DELTA.md`, `UI_PRESERVATION_REPORT.md` e `ACCEPTANCE_REPORT.md`, com status A69–A92.
6. Em cada milestone, commit com checklist dos IDs cobertos, testes realmente executados, regressões conhecidas e SHA de baseline; **não alegar conclusão sem evidência**.

### Instrução pronta para o Codex

> Adote `PULSE_LITE_R5_ADENDA_PRESERVACAO_FUNCIONAL.md` como complemento normativo da R5 em curso, sem descartar o progresso que seja aderente ao baseline 0.4.3. Antes de alterar os módulos afetados, faça inventário e crosswalk de Code Fingerprint, Code Metrics, brownfield/estrutura do projeto, decisões, delivery, gates, Resources/KB, mockups, diagrama de arquitetura, guidelines e Design System. Preserve comportamento, UI, dados e integrações da versão 0.4.3 por default. Aplique somente duas mudanças específicas novas: orientar os diagramas **arquiteturais** novos em Mermaid, preservando source e preview; retirar a **definição de métricas customizáveis associadas às guidelines** sem remover o restante do módulo nem as métricas determinísticas. Aplique as alterações de lifecycle/progresso e de governança já aprovadas na R5, mantendo gates configuráveis e execução determinística. Atualize matriz, schemas, testes e relatórios de aceitação A69–A92. Se houver ambiguidade, mantenha `KEEP`, marque bloqueio e documente o ponto; nunca simplifique por inferência.

---

**Critério final:** o Lite deve reduzir o atrito do agente, não o poder funcional do Pulse. Uma feature existente só pode desaparecer quando houver autorização específica, mapeamento de dependências, teste de regressão/ausência e evidência registrada.
