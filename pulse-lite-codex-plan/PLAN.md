# Pulse Lite — plano consolidado para implementação pelo Codex

**Revisão consolidada:** R3 · **Versão dos contratos:** 2.0-plan · **Data:** 18 de novembro de 2026 · **Base auditada:** Pulse 0.4.3.

**Precedência:** esta revisão incorpora todas as decisões sobre gates, permissões, inicialização, `evaluate` e trabalho adicionado a Specs em execução, além da decisão mais recente de usar um monorepo com core interno em `src/core` e um único projeto. Substitui a R2 como handoff de construção; os contratos operacionais continuam em `2.0-plan`.

**Natureza desta entrega:** especificação de construção, contratos verificáveis e referência de comportamento. O aplicativo, o novo repositório remoto e o benchmark com modelos locais ainda não foram construídos ou executados por esta entrega.

## 1. Objetivo e decisão de produto

Construir uma versão local do Pulse que ajude um agente a entender o trabalho, executar uma pequena parte de cada vez e retomar o que falta. O benefício procurado é orientação e continuidade com baixo custo de contexto. A ferramenta deve tornar a especificação inspecionável pelo humano sem transformar essa possibilidade de inspeção em uma etapa obrigatória de aprovação.

O núcleo do produto será: **especificar → consultar pendências → executar no harness → registrar resultados simples → consultar o próximo trabalho → concluir**. Ideation e Refinement ficam disponíveis quando ajudam a esclarecer o problema; uma Spec também pode nascer diretamente. O uso de um modelo local ou quantizado orienta o tamanho dos contratos, a documentação por atividade, a quantidade de chamadas e o volume das respostas.

### Decisões já fechadas na conversa

| Decisão | Consequência concreta |
|---|---|
| Monorepo com um único projeto e core em `src/core` | Um `pyproject.toml`, uma distribuição e um release do produto; core é módulo interno, sem biblioteca ou instalação separada. |
| No máximo 15–20 ferramentas para a plataforma inteira | Catálogo normativo de **19 ferramentas**. Recursos e payloads não escondem catálogos adicionais de comandos. |
| A ferramenta de pendências é indispensável | `pulse_next` informa o que falta na Spec ou no Card, os dois percentuais e as próximas ações úteis. |
| Preservar implementação e validação separadamente | Percentuais calculados pelo servidor a partir de critérios e cenários identificados. O agente nunca envia um percentual. |
| Não acrescentar validação humana obrigatória | Não há etapa de aprovação humana, ativação humana de regras nem fila de assinatura para concluir trabalho. |
| Simplificar fortemente os recibos | O registro passa a ser `pulse_report_progress`, com resultados por item, observação opcional e metadados automáticos. |
| Modelos locais devem conseguir operar o fluxo | O mesmo agente pode implementar e validar. Não há revisor independente obrigatório, coletor de evidências ou serviço de nuvem necessário. |
| Remover gates granulares de autoria e funções | O mesmo agente pode formular e responder uma pergunta, elaborar e avaliar uma versão, construir e validar. |
| Retirar permissionamentos e perfis de agente | Não há RBAC, papéis, matriz por ferramenta, administrador de perfis ou configuração inicial dessas permissões. A conexão local apenas identifica a origem. |
| Unificar a entrada do CLI | `pulse-lite serve` verifica a home escolhida, inicializa quando necessário e inicia; `init` permanece opcional. |
| Reduzir o ciclo de Discovery | Ideation e Refinement: `draft → evaluate → done`, com retorno de `evaluate` a `draft` e cancelamento. |
| Reduzir o ciclo da Spec | `draft → evaluate → in_progress → done`; `evaluate` identifica a etapa de avaliação/handoff. |
| Admitir evolução durante a execução | Nova Task, Bug ou Scenario mantém a Spec em `in_progress` e recalcula somente o escopo afetado. |

A análise anterior continha alternativas mais complexas. Este plano **substitui** as propostas de `pulse_evidence_submit`, `pulse_review_submit`, recibos autenticados, reserva de emissores, manifestos opacos de autoridade e gates de revisão. Esses mecanismos não devem reaparecer como dependências internas do Lite.

### Escolhas de implementação propostas por este plano

As decisões abaixo tornam a construção concreta, mas não são apresentadas como exigências originais do usuário: Python/React como stack do monorepo já definido pelo usuário; SQLite como fonte de verdade; um único Card responsável por cada critério; busca local FTS5; projeções Working/Canonical sem Grafx obrigatório; revisões inteiras para concorrência; um novo banco sem migração automática do Pulse completo; a relação explícita `corrects` entre Bug e critério original para orientar correções sem transferir responsabilidade histórica. Todas estão registradas em `design/decisions.json` para revisão técnica.

## 2. Base de código e estratégia do fork

A base de referência é a versão **0.4.3** inspecionada no levantamento. O plano fixa os commits abaixo para que a implementação seja reproduzível; não depende de uma referência móvel chamada “latest”.

| Repositório | Commit de referência | Papel na construção |
|---|---|---|
| [Okto Pulse Core](https://github.com/OktoLabsAI/okto-pulse-core/tree/58d9f64b18e46951eb86aecd2df38d7c6c5a99f5) | `58d9f64b18e46951eb86aecd2df38d7c6c5a99f5` | Padrões de domínio, transporte, persistência e registro de ferramentas. |
| [Okto Pulse Community](https://github.com/OktoLabsAI/okto-pulse/tree/d2bfa4d235dfc4e522fcb94588fe9640c2795cad) | `d2bfa4d235dfc4e522fcb94588fe9640c2795cad` | Aplicação local, composição, apresentação de Specs/Cards e recursos de projeto. |

Os dois repositórios acima identificam a origem do código. O Lite reunirá os componentes selecionados em um único projeto e distribuição; não reproduzirá a divisão de instalação Core/Community. A organização normativa está em `design/REPOSITORY_LAYOUT.md` e `design/repository-layout.json`.

O fork deve fazer **extração seletiva de código**. Importar o servidor completo e desligar partes por flags preservaria dependências, DTOs e regras que estamos retirando. A composição do Lite deve nascer pequena e registrar explicitamente cada serviço e cada ferramenta.

O mapa `design/reuse-map.json` identifica os componentes, os caminhos de origem e a mudança necessária em cada um. A orientação principal é:

| Área | Tratamento |
|---|---|
| Transporte MCP, padrões de transação e pequenos serviços de escrita | Adaptar ou reaproveitar o padrão, sem arrastar o grafo de imports do produto completo. |
| Editor de Spec, Kanban, Card modal e navegação | Reaproveitar apresentação; substituir tipos, estados e indicadores pelos contratos Lite. |
| `pulse_next`, progresso, DTOs de entrega e composição | Reescrever para a semântica simples deste plano. |
| Recibos, ciclos de validação e separação obrigatória entre executor e revisor | Excluir da composição e da interface. |
| Working/Canonical | Preservar a ideia de projeção rastreável, implementando a versão local mínima. |
| Grafx, embeddings e busca híbrida | Manter apenas um ponto de extensão futura; não são requisitos para iniciar ou concluir trabalho. |

Há adaptações concretas de frontend no mapa: o renderizador de mockups atual injeta um script de CDN, e o renderizador Mermaid usa uma configuração permissiva. No Lite, os assets devem ser locais, os mockups HTML não executam scripts e a renderização Mermaid deve ser restrita. Essa adaptação decorre do requisito de operação local e do conteúdo que será exibido; não representa uma auditoria completa de segurança do upstream.

## 3. Experiência de uso e fluxo mínimo

### Preparar uma tarefa

1. Criar ou localizar o projeto e suas regras simples.
2. Se necessário, registrar uma Ideation e um Refinement com problema, investigação e recorte. Pular essas etapas quando a demanda já estiver clara.
3. Criar a Spec com objetivo, escopo e contexto de entrega.
4. Registrar requisitos, critérios de aceite e cenários de validação pequenos.
5. Criar Cards Task ou Bug e atribuir a cada critério um único Card responsável.
6. Associar somente os recursos de projeto e as decisões que ajudam a realizar o trabalho.

Quando uma Discovery estiver pronta para avaliação, executar `evaluate`. A avaliação pode terminar em `complete`, `revise` ou `cancel`; não exige outra identidade. Na Spec, `evaluate` sinaliza a versão pronta para avaliação e `start` a leva para `in_progress`. Não é necessário abrir uma sessão de planejamento, solicitar aprovação de política, produzir comprovante de investigação ou criar um Test Card. A primeira consulta a `pulse_next` pode acontecer durante a elaboração da Spec; estrutura incompleta deve aparecer como trabalho a resolver.

### Executar e retomar

O agente consulta `pulse_next`, lê o contexto indicado e usa as ferramentas de código e testes do harness. O Pulse Lite não executa shell, não navega na internet e não assume acesso ao repositório a partir de um caminho citado em uma nota.

Depois de uma unidade coerente de trabalho, o agente chama `pulse_report_progress`. A mesma resposta traz o relatório registrado, a revisão atual do Card e um guia recalculado. Uma chamada imediata a `pulse_next` seria redundante. Uma nova consulta é útil ao retomar uma sessão, após mudança relevante ou depois de um conflito de revisão.

Quando não há trabalho pendente, o guia sugere `pulse_transition` com `complete`. Essa transição registra o encerramento do ciclo; não é uma aprovação. O Card pode ser concluído pelo mesmo agente que realizou o trabalho.

## 4. Catálogo global de 19 ferramentas

As ferramentas de escrita têm finalidade explícita e objetos pequenos. Não haverá uma ferramenta genérica `execute`, um campo `payload` sem tipo nem um dispatcher que exija consultar outro catálogo para descobrir comandos.

| # | Ferramenta | Responsabilidade |
|---|---|---|
| 1 | `pulse_project_save` | Criar/editar projeto, caminhos informativos e regras simples. |
| 2 | `pulse_list` | Localizar entidades por escopo com paginação. |
| 3 | `pulse_read` | Ler conteúdo, contexto, relações, histórico, progresso ou protocolo versionado. |
| 4 | `pulse_next` | Calcular percentuais, listar pendências e indicar até três próximas ações. |
| 5 | `pulse_discovery_save` | Registrar Ideation ou Refinement. |
| 6 | `pulse_spec_save` | Criar/editar o recorte da Spec. |
| 7 | `pulse_requirement_save` | Registrar um requisito funcional ou não funcional. |
| 8 | `pulse_criterion_save` | Registrar um critério de aceite identificável. |
| 9 | `pulse_scenario_save` | Registrar cenário e critérios cobertos, com método de validação. |
| 10 | `pulse_card_save` | Criar/editar Card Task ou Bug. |
| 11 | `pulse_resource_save` | Versionar Knowledge Markdown, Mockup HTML ou diagrama Mermaid. |
| 12 | `pulse_relation_save` | Registrar dependência, atribuição, correção de critério, uso de recurso ou restrição. |
| 13 | `pulse_message_post` | Registrar nota, pergunta ou resposta ligada ao trabalho. |
| 14 | `pulse_report_progress` | Atualizar estados de implementação e resultados de validação por item. |
| 15 | `pulse_transition` | Executar as poucas transições de ciclo de vida e aplicar/descartar proposta semântica. |
| 16 | `pulse_knowledge_search` | Consultar conhecimento do projeto com camada e fonte explícitas. |
| 17 | `pulse_knowledge_propose` | Propor impacto, contradição ou supersessão com justificativa. |
| 18 | `pulse_retire` | Retirar explicitamente um item do escopo ativo, preservando histórico. |
| 19 | `pulse_decision_save` | Registrar uma decisão de domínio com escolha e justificativa. |

`pulse_list`, `pulse_read` e `pulse_transition` têm discriminadores finitos e conhecidos. Essa agregação limita o número de ferramentas sem esconder famílias arbitrárias de operações. A matriz de aplicabilidade das transições pertence ao servidor, evitando repetir uma grande união de casos no schema enviado ao modelo.

## 5. Modelo de domínio mínimo

O pacote inclui **13 entidades persistidas**. Os DTOs de domínio têm IDs, referências, revisão inteira e metadados preenchidos pelo servidor. Isso não significa que o agente precise enviar esses campos ao criar uma entidade.

| Entidade | Conteúdo de negócio | Ligações essenciais |
|---|---|---|
| Project | Nome, propósito, caminhos informativos, até oito regras `required`/`advisory` | Contém os demais objetos. |
| Discovery | `ideation` ou `refinement`, problema, recorte e abordagem | Refinement aponta para a descoberta de origem. |
| Spec | Título, propósito, escopo, fora de escopo, contexto `greenfield`/`brownfield`/`hybrid` | Fonte Discovery opcional. |
| Requirement | Tipo e enunciado | Pertence à Spec. |
| Criterion | Enunciado verificável e estado de implementação derivado dos relatos | Pertence ao Requirement; no máximo um Card responsável. |
| Scenario | Título, Given/When/Then, método e resultado atual | Pertence à Spec e cobre um ou mais critérios. |
| Card | Task ou Bug, objetivo e dados do defeito quando Bug | Pertence à Spec; recebe critérios pela relação `implements`. |
| Resource | Conteúdo Markdown, HTML ou Mermaid, com versões imutáveis | Tem proprietário no projeto; associações fixam a revisão usada. |
| Relation | Relação tipada entre referências existentes | Sem payload semântico livre. |
| Message | Nota, pergunta ou resposta | Vinculada a um assunto; resposta aponta à pergunta. |
| Decision | Escolha, justificativa, contexto e alternativas opcionais | Pertence à Spec; pode referenciar requisitos. |
| KnowledgeProposal | `impacts`, `contradicts` ou `supersedes` | Origem, destino e justificativa; `open`, `applied` ou `dismissed`. |
| ProgressReport | Patches por critério/cenário e resumo opcional | Card, revisão anterior/posterior e atribuição automática. |

### Relações e invariantes

| Relação | Direção normativa | Regra |
|---|---|---|
| `implements` | Card → Criterion | Mesma Spec; somente um responsável registrado por critério. |
| `corrects` | Bug Card → Criterion original | Mesma Spec; associa trabalho corretivo sem transferir `implements`. Não é obrigatória para Bug sem origem rastreável. |
| `depends_on` | Card → Card; Spec → Spec | Mesmo projeto; sem autorreferência nem ciclo. Uma dependência declarada precisa estar resolvida para concluir o alvo dependente. |
| `uses_resource` | Discovery, Spec, Card ou Decision → revisão de Resource | A referência termina em `/revisions/N`; atualizar o recurso não muda a associação antiga. |
| `constrains` | Decision → Requirement ou Criterion | Mesma Spec; explicita a influência da decisão sem criar verificação independente obrigatória. |

O vínculo Scenario → Criterion fica no campo tipado `criterion_ids`, não em uma segunda relação `verifies`. Duplicar essa informação aumentaria o custo de escrita e criaria duas fontes de verdade.

Reatribuir um critério é editar a relação de responsabilidade existente, com sua revisão. A transação atualiza a projeção `card_id`, redefine a implementação desse critério e torna os resultados associados desatualizados. Não se exige retirar uma relação e criar outra em chamadas separadas.

O servidor rejeita referências inexistentes, referências a outro projeto, associação cruzada entre Specs quando proibida e duplicidade de responsáveis. Essas verificações não são expressáveis apenas pelo JSON Schema; pertencem ao serviço de domínio e a índices/constraints no armazenamento.

## 6. Percentuais, pendências e significado de conclusão

### Implementação

`percentual de implementação = floor(100 × critérios done / critérios ativos do escopo)`.

Cada critério tem um estado: `not_started`, `in_progress` ou `done`. Um critério em andamento contribui zero para o numerador e continua no denominador. Não há atribuição subjetiva de “60% deste critério”; se o item é grande demais para ser útil, a especificação deve dividi-lo em critérios menores.

### Validação

`percentual de validação = floor(100 × cenários passed e atuais / cenários ativos do escopo)`.

Os relatos aceitam `not_run`, `passed`, `failed` ou `blocked`. O servidor pode apresentar `stale` quando um resultado perdeu atualidade. `failed`, `blocked`, `not_run` e `stale` permanecem no denominador e não contam como validação bem-sucedida. Executar todos os testes e falhar em metade produz 50% de validação, não 100%.

Os dois percentuais são independentes. Um cenário pode passar antes de o agente marcar a implementação como concluída, inclusive em TDD ou em registro parcial de resultados. O servidor não rejeita esse resultado. Concluir o trabalho exige resolver as duas dimensões.

### Agregação no Card e na Spec

- O Card conta os critérios de que é responsável e os cenários únicos que cobrem esses critérios.
- A Spec conta **todos** os seus critérios ativos, inclusive os ainda sem responsável, e todos os seus cenários ativos, cada ID uma vez.
- Um cenário compartilhado pode aparecer na validação de dois Cards, mas aparece uma única vez no total da Spec.
- A Spec nunca é calculada pela média dos percentuais dos Cards.
- Cancelar ou arquivar um Card não elimina seus critérios das obrigações da Spec. Trabalho ainda não concluído precisa ser reassociado ou retomado.

Exemplo: um Card tem um critério concluído; outro tem três, dos quais um foi concluído. A Spec está em `2/4 = 50%` de implementação, e não na média de `100%` com `33%`. Se três cenários únicos existem e dois passam, a validação é `2/3 = 66%`. Os números medem cobertura dos itens definidos; não estimam esforço restante.

### Percentual desconhecido e lacunas de estrutura

Para um escopo ativo sem critérios ou sem cenários, o indicador correspondente retorna `status: "unknown"`, `total: 0` e `percent: null`. A ausência de população não vira 100%. Se a população completa não pôde ser lida, os totais dependentes dela também permanecem desconhecidos.

Um critério sem cenário gera uma pendência estrutural, mesmo que todos os cenários existentes estejam aprovados. É possível ter 100% dos cenários cadastrados passando e ainda faltar desenhar a validação de um critério. O guia deve mostrar as duas coisas. Não haverá um terceiro percentual de “validação humana”.

### O que permite `complete`

Um Card pode ser concluído quando seus critérios estão implementados, seus cenários atuais passam e não há lacuna estrutural ou dependência não resolvida. A Spec exige esses mesmos critérios sobre seu escopo e que seus Cards ativos tenham sido concluídos. Isso permite que os números e o estado armazenado continuem coerentes, sem uma rodada de aprovação.

As perguntas de conversa e as propostas semânticas abertas não criam um gate automático. Se uma pergunta revela falta real de especificação, essa falta deve existir no domínio ou ser registrada como bloqueio, em vez de depender de uma fila abstrata de perguntas para controlar a entrega.

### Atualidade dos resultados

| Mudança | Efeito mínimo |
|---|---|
| Alteração real do estado de implementação de um critério | Resultados anteriores dos cenários relacionados tornam-se `stale`. |
| Repetir o mesmo estado ou alterar só um resumo de progresso | Não invalida os cenários. |
| Alterar o significado de Requirement/Criterion | Critérios afetados voltam a `not_started`; seus cenários ficam `stale`. |
| Alterar Given/When/Then, método ou cobertura de Scenario | Resultado desse cenário fica `stale`; implementação não relacionada é preservada. |
| Reatribuir o critério a outro Card | Redefine implementação e invalida cenários relacionados; revisões de ambos os Cards avançam. |
| Enviar implementação e validação no mesmo relatório | Implementação é aplicada primeiro; os resultados enviados depois no mesmo relatório são atuais. |
| Adicionar critério/cenário | Entra imediatamente no denominador com `not_started`/`not_run`. |
| Retirar cenário | Sai do denominador; se era o último cenário de um critério ativo, surge `scenario_missing`. |

Mudanças editoriais sem alteração de significado não devem invalidar resultados por conveniência técnica. O serviço deve definir os campos materiais e testá-los. Na primeira versão do produto, enunciados e associações são materiais; título de apresentação isolado e notas de histórico não são. Alterar propósito/escopo de uma Spec é material para seus critérios; alterar apenas seu título ou a redação de uma nota não é.

Não há observador obrigatório do repositório. Uma mudança no código, feita fora do Pulse, não pode ser detectada automaticamente por esse contrato. Depois de retrabalho, o agente precisa redefinir os cenários afetados para `not_run` ou registrar uma mudança real de implementação antes de repetir as verificações. Reenviar `in_progress` quando esse já era o estado é um no-op e não deve ser usado como sinal implícito de invalidação.

## 7. `pulse_next`: o contrato central do agente

A entrada permanece pequena:

```json
{
  "project_id": "project-1",
  "target_type": "card",
  "target_id": "card-1"
}
```

O resultado inclui identificação e revisão do alvo, estado de workflow, condição geral `pending`/`complete`/`unknown`/`inactive`, as duas métricas com numeradores e denominadores, quantidade total de pendências, uma página de pendências, até três próximas ações e cursor de continuação.

Cada pendência tem código estável, fase, assunto e referência para o detalhe. Quando a correção estiver atribuída explicitamente a um Bug ativo, `correction_ref` identifica esse Bug e a próxima ação aponta para ele. O texto explica a falta concreta: atribuir o critério, definir cenário, implementar comportamento, repetir cenário desatualizado, corrigir teste que falhou ou concluir um Card já resolvido. Evitar mensagens vagas como “readiness insuficiente”.

As próximas ações não executam trabalho. Para implementação ou testes no harness, `tool` pode ser `null`; o guia não inventa uma ferramenta de código dentro do Pulse. Para uma operação do próprio produto, ele indica o nome existente e a referência de contexto.

O cálculo usa uma única visão consistente do banco. A paginação limita a lista devolvida, **não** a população usada nos percentuais. `pending_count` é o total de diagnósticos no alvo inteiro; não é o tamanho da página nem o denominador de progresso.

O cursor é continuação de leitura, não uma credencial nem um manifesto de autoridade. Se a revisão relevante mudou ou o snapshot expirou, o servidor retorna `cursor_expired`, orientando nova primeira página. IDs e revisões são copiados de resultados; o agente não fabrica referências.

O schema completo do corpo está em `design/guide.output.schema.json`; o envelope de ferramenta está em `contracts/outputs/GuideResult.schema.json`. Exemplos de Card parcial, Spec parcial, desconhecido, inativo e concluído estão em `design/guide-examples/`.

## 8. Registro de progresso sem recibo formal

Uma chamada coerente pode registrar vários itens de uma vez:

```json
{
  "project_id": "project-1",
  "card_id": "card-1",
  "expected_revision": 7,
  "implementation": [
    {"criterion_id": "criterion-1", "status": "done"}
  ],
  "validation": [
    {
      "scenario_id": "scenario-1",
      "status": "passed",
      "command": "pytest tests/test_reset.py"
    }
  ],
  "summary": "Expiração implementada e cenário executado."
}
```

O mínimo exigido é identificar projeto/Card, informar a revisão atual e fornecer pelo menos um item ou um resumo não vazio. Patches de implementação/validação só são aceitos com a Spec em `in_progress`; resumo sozinho continua sendo histórico em estágio ativo. Não é necessário mover antes o Card de `not_started` para `in_progress`. A atualização admite no máximo 20 itens por dimensão. Itens omitidos e arrays vazios não zeram o restante. Um resumo sozinho é histórico; ele não muda os percentuais.

O servidor valida todos os IDs, escopo, duplicidades e revisão antes de gravar. A operação é atômica: ou todo o patch é aceito, ou nada muda. A autoria local, o horário e o ID do relatório são automáticos. `command`, `note`, `summary` e `files_changed` ajudam a entender o trabalho, mas são opcionais e não são provas autenticadas de execução.

O `expected_revision` evita sobrescrever mudanças concorrentes. Um `request_id` opcional permite repetir a mesma chamada quando a resposta se perdeu. A mesma chave com o mesmo payload identifica repetição; uma chave reutilizada com payload diferente retorna conflito. Isso é recuperação comum de escrita, sem emissor, assinatura, reserva, recibo ou conciliação de evidência.

Um Bug ativo pode relatar seus critérios `implements` e os critérios originais que assumiu por relações `corrects` ativas. Isso não troca o responsável histórico. Seus cenários reportáveis são os que cobrem critérios próprios ou corretivos. Um cenário pode ser compartilhado por vários Cards. Registrar seu resultado incrementa as revisões dos Cards afetados, para que uma chamada baseada em uma versão anterior não sobrescreva silenciosamente esse resultado. O conjunto de revisões afetadas é calculado internamente; o agente continua enviando uma única revisão do Card em que está trabalhando.

Um Card já `done` pode receber atualização de validação quando a Spec estiver em `in_progress`, sem precisar reabri-lo apenas para executar um novo cenário. Um resumo isolado continua permitido em qualquer estágio não inativo. Repetir um estado de implementação idêntico é um no-op tolerado, não uma mudança material; alterar a implementação exige reabertura ou um Bug ativo com `corrects`. A edição de conteúdo material segue a regra de estado aplicável.

A resposta contém um resumo do relatório e sua referência, a revisão atualizada do Card e a primeira página do guia. Não repete o DTO completo do Card. O relatório completo continua legível no histórico. Isso mantém a resposta limitada mesmo quando o patch contém muitas notas.

## 9. Schemas, contratos de retorno e erros

### Arquivos normativos

| Arquivo/pasta | Uso |
|---|---|
| `contracts/domain.schema.json` | União e definições completas das 13 entidades. |
| `contracts/domain/*.schema.json` | Entradas individuais para validar uma entidade persistida. |
| `contracts/inputs/*.schema.json` | 19 schemas de entrada independentes, próprios para o catálogo MCP. |
| `contracts/outputs/*.schema.json` | Seis famílias completas de resposta: Mutation, List, Read, Guide, Progress e Knowledge. |
| `contracts/registry.json` | Mapeamento exato de cada ferramenta para entrada e saída. |
| `contracts/tools.json` | Nomes, descrições curtas e `inputSchema` do catálogo. |
| `contracts/examples/` | Exemplos válidos e casos usados na validação do contrato. |
| `design/progress-rules.json` e `design/lifecycle.json` | Semântica que JSON Schema sozinho não expressa. |
| `design/startup.json` / `design/cli-config.schema.json` | Resolução da home, inicialização e configuração local persistida. |
| `resources/manifest.schema.json` | Formato do manifesto dos oito resources operacionais. |
| `implementation/tasks.schema.json` | Contrato do backlog de construção, separado do catálogo operacional. |

Todos os objetos de comando têm propriedades conhecidas e `additionalProperties: false`. Os enums são pequenos e os textos/arrays têm limites. Campos essenciais são obrigatórios; os que normalmente seriam `[]` ou `null` são opcionais quando isso reduz ruído sem perder significado.

Nos saves, a ausência de `id` cria; sua presença atualiza e exige `expected_revision`. Campos centrais, como o enunciado do requisito, continuam explícitos. Opcionais omitidos preservam o valor numa atualização; uma lista vazia limpa a lista, e `null` só limpa onde o schema permite. Na criação, o serviço materializa os defaults documentados; o keyword `default` do JSON Schema, por si só, não faz isso.

Há somente regras condicionais pequenas: Bug exige dados do defeito; Refinement exige origem; resposta exige a pergunta; associação de recurso exige revisão; bloquear/cancelar exige motivo. Validação de referências e da matriz de transições ocorre no servidor, sem inflar o prompt com todas as combinações do banco.

A integração deve verificar quais recursos de JSON Schema o engine e o harness escolhidos aceitam, incluindo `if`/`then`, `anyOf`, campos nullable e arrays limitados. O contrato normativo continua sendo validado pelo servidor. Se o cliente exigir uma representação mais simples para geração estruturada, o adaptador pode anunciar uma projeção compatível e documentada dos mesmos campos, mantendo as validações originais no servidor; não deve transformar os argumentos em uma string JSON livre nem acrescentar operações escondidas. Essa compatibilidade pertence ao aceite de P4 e ao benchmark, sem pressupor suporte de um modelo local ainda não escolhido.

### Envelopes

Sucesso: `{"status":"ok","data": <corpo tipado>}`. Falha: `{"status":"error","data":null,"error": <erro tipado>}`. As famílias de resposta compartilham métricas, paginação, referências e erros, sem aceitar qualquer JSON como resultado.

Um erro deve devolver código estável, mensagem curta, campos relevantes e a recuperação sugerida. Exemplos esperados: argumento inválido, alvo inexistente, revisão divergente, referência fora de escopo, responsável duplicado, dependência circular, transição não aplicável, pré-condição não satisfeita e cursor desatualizado. O agente deve conseguir corrigir um problema comum sem ler um stack trace.

Os schemas de saída serão validados pelo servidor e usados para gerar tipos do frontend. **Não devem ser repetidos integralmente no catálogo enviado ao modelo por padrão.** O protocolo MCP torna `outputSchema` opcional; a configuração do adaptador deve usar essa possibilidade quando o host acrescentar custo significativo ao contexto. A medição real depende do cliente, que pode transformar ou reinserir metadados. [Referência MCP: tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools).

### Leitura com limite real de bytes

`pulse_read` usa `section` com `summary`, `content`, `context`, `history`, `progress` ou `relations`. A saída é uma união discriminada, com uma forma específica para cada leitura. A seção de contexto devolve os itens e referências relevantes de forma determinística; busca por relevância não pode omitir regras obrigatórias.

Uma Resource aceita até 16.000 caracteres. Esse limite não equivale a 16 KiB de UTF-8: caracteres multibyte e a serialização JSON podem produzir uma resposta maior. Conteúdo que não cabe é devolvido como `resource_content` paginado. Outro documento grande usa `content_chunk` de JSON canônico, com revisão/hash e continuação explícitos; o documento inteiro é validado antes da divisão, e cada página também tem contrato.

Não há truncamento silencioso. O cliente precisa terminar a sequência para obter o conteúdo completo. O fallback em partes existe para leitura; ele não transforma as ferramentas de escrita em um payload genérico. Na prática, a interface e as instruções devem favorecer unidades pequenas para que esse caminho seja raro.

## 10. Ciclo de vida mínimo

O estado do workflow e os percentuais representam coisas diferentes. Mover uma entidade de etapa não altera numeradores. `evaluate` representa uma versão pronta para avaliação e torna o handoff explícito; o mesmo agente pode avaliar e prosseguir.

| Entidade | Caminho linear de sucesso | Retorno e cancelamento |
|---|---|---|
| Ideation / Refinement | `draft → evaluate → done` | `evaluate → draft`; `draft` ou `evaluate → cancelled`. |
| Spec | `draft → evaluate → in_progress → done` | `evaluate → draft`; estados não terminais podem ir para `cancelled`. |
| Task / Bug | `not_started → in_progress → done` | `blocked` durante execução; `resume`, `reopen` e `cancel` conforme a matriz. Sem etapa `evaluate` própria. |

| Ação de `pulse_transition` | Aplicação normativa |
|---|---|
| `evaluate` | Discovery ou Spec em `draft` passa para `evaluate`. |
| `revise` | Discovery ou Spec em `evaluate` volta a `draft`. |
| `start` | Spec em `evaluate` passa a `in_progress`; Card em `not_started` passa a `in_progress`. |
| `complete` | Discovery sai de `evaluate`; Spec sai de `in_progress`; Card conclui quando seu trabalho estiver resolvido. |
| `reopen` | Discovery `done`/`cancelled` volta a `draft`; Spec e Card `done`/`cancelled` voltam a `in_progress`. |
| `block` / `resume` | Operações de Card. Bloqueio requer motivo curto; não requer aprovador. |
| `cancel` | Encerra o alvo com motivo, preservando histórico e obrigações não retiradas explicitamente. |
| `archive` / `restore` | Arquivo é flag de inatividade, separada do estado. Restaurar remove a flag; não equivale a reabrir `done`/`cancelled`. |
| `apply` / `dismiss` | Disposição comum de KnowledgeProposal, sem papel privilegiado. |

A matriz exata de origens e destinos está em `design/lifecycle.json`. O servidor rejeita a combinação de entidade/ação/estado não aplicável com instrução curta para corrigi-la; não exige campos de revisor ou comprovantes. Não há salto direto de Spec `draft` para execução nem Discovery `draft` para `done`, porque a etapa `evaluate` foi mantida expressamente pelo usuário.

### Conteúdo em avaliação

Entrar em `evaluate` registra a revisão no histórico comum. Para alterar o conteúdo material da Discovery/Spec ou da estrutura que compõe a versão em avaliação, usar `revise` antes do save. Título de apresentação, notas, perguntas e respostas não mudam o significado da versão e podem continuar. Não há manifesto, assinatura, snapshot de prova ou recibo de avaliação. Avaliar não depende de identidade distinta, aprovação humana ou resposta obrigatória a todas as perguntas.

O histórico e a revisão corrente bastam para outro modelo descobrir o estado e ler o conteúdo. `start` não exige uma narrativa de avaliação nem uma estrutura artificialmente completa: lacunas reais continuam visíveis em `pulse_next`. A conclusão continua condicionada à resolução do trabalho definido, preservando o significado dos percentuais.

### Conclusão e retomada

Um Card `blocked` pode ir diretamente para `done` quando as condições reais de conclusão estiverem satisfeitas, limpando o motivo. Não se exige `resume` só para depois `complete`. Relatos de progresso não movem automaticamente o workflow.

Edições materiais diretas de uma Spec/Card já encerrado exigem `reopen`. Uma nova validação sobre critério de Card `done`, dentro de Spec `in_progress`, pode ser registrada sem reabrir esse Card. Quando a pendência material estiver sendo conduzida por Bug ativo explicitamente ligado com `corrects`, o guia aponta para esse Bug. Só recomenda reabrir o Card histórico quando houver trabalho material sem essa rota corretiva. Estado histórico `done` e guia atual `pending` podem coexistir; a UI deve explicar a diferença.

Project permanece `active`, com flag de arquivo. Requirement, Criterion, Scenario, Decision, Resource e Relation usam `active`/`retired`. KnowledgeProposal usa `open`/`applied`/`dismissed`.

Retirar Requirement com critérios ativos é recusado com a lista de dependentes a ajustar. Para retirar Criterion, tratar os cenários e relações ativas que o referenciam, incluindo `implements` e `corrects`. Não há cascata implícita. Retirar Scenario pode produzir `scenario_missing`. Retirar Resource impede novas associações, preservando revisões já fixadas. Restaurar repete as verificações de integridade. Cancelar/arquivar um Card conserva seu vínculo de responsabilidade e não entrega seus critérios automaticamente.

## 11. Task, Bug e teste acrescentados a uma Spec em execução

**A Spec permanece `in_progress`.** Adicionar trabalho não a devolve a `draft` ou `evaluate`, não exige aprovação e não reinicia a implementação dos itens não afetados.

| Operação | Estado inicial / resultado | Efeito no guia e nos percentuais |
|---|---|---|
| Criar Task | Card `not_started`, na Spec existente | Card vazio gera pendência de estrutura. Só criar o Card não inventa critérios ou altera os denominadores. |
| Acrescentar critério | Criterion `not_started`, ligado a Requirement | Aumenta o denominador de implementação; precisa de responsável e cenário. |
| Criar Bug | Card `not_started`, com esperado/observado/reprodução | Acrescenta trabalho corretivo. A criação, sozinha, não registra um teste como `failed`. |
| Criar teste | Scenario `not_run`, ligado a critérios | Aumenta o denominador de validação. Não altera implementação por si só. |
| Alterar cenário existente | Resultado anterior perde atualidade | Somente esse resultado se torna desatualizado; histórico continua acessível. |
| Concluir trabalho adicional | Relatório e `complete` usuais | O guia reflete o novo escopo, sem uma rodada global de reavaliação. |

Se uma Spec tinha 4/4 critérios e 3/3 cenários passando, um critério adicional a coloca em 4/5, ou 80%, de implementação. Um cenário novo a coloca em 3/4, ou 75%, de validação. O trabalho já realizado continua registrado. Se só um novo Scenario foi adicionado, a implementação permanece 100%. Se só um Card vazio foi criado, os números podem permanecer 100%, mas a falta de critérios desse Card impede a conclusão da Spec. Percentual e completude estrutural não são a mesma coisa.

### Bug sobre trabalho anteriormente concluído

O fluxo mínimo para acompanhar a correção separadamente é:

1. Criar o Bug na Spec existente, sem alterar o estado do Card original.
2. Criar um critério específico da correção sob um Requirement adequado e atribuí-lo ao Bug com `implements`.
3. Ligar o Bug ao critério original por `corrects`, quando a origem for conhecida. Esse vínculo tem significado operacional; uma referência em texto livre não substitui a relação.
4. Criar ou ajustar um Scenario que cubra a correção e, quando pertinente, o critério original. Não duplicar o mesmo cenário apenas para cada Card ter uma cópia.
5. Registrar `failed` somente quando houver resultado observado. Se a reprodução ainda não foi executada, o cenário continua `not_run` e o guia aponta o trabalho necessário.
6. Implementar e validar por `pulse_report_progress` no Bug. O relatório pode atualizar critérios próprios e critérios originais assumidos por `corrects`, sem transferir o dono histórico.
7. Concluir o Bug quando seu escopo e as pendências originais que assumiu estiverem resolvidos. A Spec usa os itens únicos para recalcular o todo.

O Card original mantém seu vínculo `implements` e seu histórico. Uma falha ou resultado desatualizado aparece no guia atual, mas a próxima ação pode apontar para o Bug. A relação `corrects` não torna o trabalho concluído nem concede uma permissão de usuário; identifica onde a correção está sendo executada.

Os percentuais do Bug contam seus próprios critérios/cenários. Pendências do critério original assumidas por `corrects` entram no guia e nas condições de conclusão do Bug, sem serem duplicadas no denominador da Spec. Atualizar o original pela rota corretiva avança as revisões do Bug, do responsável original e da Spec na mesma transação, aplicando a invalidação habitual dos cenários afetados.

`corrects` é opcional para Bugs sem critério de origem rastreável. Para desviar a orientação do Card histórico para o Bug, o vínculo precisa existir e o Bug precisa estar ativo. Se o Bug for cancelado/arquivado ou a relação retirada antes da resolução, o guia deixa de encaminhar para ele e volta a mostrar a pendência sem cobertura corretiva. Nenhum resultado pendente vira concluído por esse encerramento administrativo.

Outra escolha válida é reabrir o Card original e fazer a correção nele. Não transferir automaticamente o critério para o Bug: a transferência muda o responsável, redefine o progresso e pode esvaziar a representação histórica do Card.

### Teste adicional sobre Card `done`

Um Scenario novo pode cobrir critério de Card já concluído dentro da Spec ativa. O guia mostra `not_run` e indica execução/registro. A atualização somente de validação é permitida nesse Card `done`, evitando uma chamada de reabertura apenas para anexar o resultado. Caso o teste revele retrabalho, o agente pode reabrir o Card original ou abrir um Bug corretivo. Essa escolha permanece nas mãos do usuário e do agente.

Se a própria Spec estiver `done`, acrescentar escopo exige `reopen` da Spec antes; isso a leva diretamente a `in_progress`, preservando a versão Canonical anterior. Não há uma nova volta obrigatória por `evaluate`.

## 12. Resources operacionais e recursos de projeto

Há dois conceitos distintos: os documentos que ensinam o agente a operar a plataforma e o conteúdo de conhecimento do projeto. Usar nomes próximos não deve obrigar o agente a carregar ambos indiscriminadamente.

### Oito resources operacionais

| Documento | Quando carregar | Conteúdo |
|---|---|---|
| `bootstrap` | Entrada de uma sessão, com cache quando possível | Localização, guia, leitura, revisões e regras de contexto. |
| `discovery` | Esclarecimento e investigação | Ideation, Refinement, perguntas e notas. |
| `specification` | Escrever ou corrigir estrutura | Requisitos, critérios, cenários, Cards, decisões e relações. |
| `execution` | Trabalhar em um Card | Contexto necessário, execução no harness, bloqueios e conclusão. |
| `progress` | Registrar/interpretar resultados | Estados, percentuais, patch, invalidação e retorno do guia. |
| `project-resources` | Configurar projeto ou material de referência | Regras, Knowledge/Mockup/Mermaid, versões e retirada. |
| `knowledge` | Buscar ou relacionar conhecimento | Working/Canonical, fontes e propostas semânticas. |
| `recovery` | Erro, conflito ou retomada | Revisões, retry, cursor e recuperação sem loop. |

As URIs seguem `pulse-lite://protocol/{topic}@2.0-plan`. O manifesto contém versão, SHA-256, tamanho, mapa de ferramentas e orçamento. O carregamento normal é bootstrap mais a atividade necessária. A existência de links não carrega o conteúdo; nenhuma regra exige leitura transitiva de todos os documentos.

O servidor oferece `resources/read` nativo e um fallback equivalente por `pulse_read`, porque nem todo harness expõe resources da mesma maneira ao agente. Ambos retornam o mesmo corpo e a mesma versão. Essa equivalência será testada na implementação real. Descrições das ferramentas continuam no catálogo; mover os schemas para documentos não seria uma redução legítima de complexidade de chamada.

### Recursos de projeto

Na primeira versão do produto existem três formatos: Knowledge em Markdown, Mockup em HTML e diagrama de arquitetura em Mermaid. Os documentos são pequenos, versionados e associados por referência explícita. Não há cópia governada por Card, aprovação de Architecture Design ou upload de arquivo binário.

Atualizar um recurso cria uma nova revisão imutável. Uma Spec que usa a revisão 2 continua apontando à revisão 2 até uma alteração explícita da associação. O servidor não troca a referência para “a mais recente” silenciosamente. Alterar a associação usada pelo trabalho invalida os resultados pertinentes de forma conservadora quando representar mudança de contexto material.

As regras simples de projeto entram em vigor no save. Uma regra `required` precisa aparecer deterministicamente no contexto aplicável; uma regra `advisory` serve de orientação. Não há mecanismo adicional de aprovação, verificação por recibo ou alegação automática de que o código cumpre a regra.

## 13. Conhecimento Working e Canonical

O Lite conserva continuidade de conhecimento sem exigir um segundo banco. SQLite armazena entidades relacionais, nós e arestas tipadas de projeção e um índice FTS5 de texto. Essa escolha reduz dependências de instalação e operação; não promete busca semântica equivalente a embeddings. [Referência SQLite: FTS5](https://www.sqlite.org/fts5.html).

**Working** acompanha o conteúdo atual. **Canonical** é o snapshot da última revisão concluída da Spec. Reabrir uma Spec cria trabalho atual sem apagar o snapshot anterior, que permanece identificado com sua revisão. O rótulo Canonical significa publicação daquela versão, sem declaração de aprovação humana ou certificação independente.

A propagação é determinística: saves e transições produzem as projeções. O agente não recebe ferramentas de Cypher, consolidação de grafo ou escrita de nós arbitrários. `pulse_knowledge_search` retorna trechos limitados, camada e referência exata de origem. O contexto obrigatório de execução vem do domínio e das relações explícitas, nunca apenas do ranking de busca.

Uma proposta `impacts`, `contradicts` ou `supersedes` começa aberta. `apply` registra a relação semântica declarada; `dismiss` encerra a proposta com uma nota opcional. Qualquer agente com conexão local válida pode realizar essas operações; não há autorização por papel, perfil ou autoria. Elas não alteram requisitos por conta própria nem bloqueiam percentuais ou conclusão.

Grafx/embeddings podem ser introduzidos depois por adaptadores, se o benchmark justificar. O cálculo de `pulse_next`, o progresso e a conclusão continuam dependentes apenas do domínio relacional.

## 14. Arquitetura e armazenamento

### Composição proposta

O repositório `okto-pulse-lite` terá **um único projeto Python**, definido pelo `pyproject.toml` da raiz, e **uma única distribuição instalável**. O core fica em **`src/core`**, como módulo interno. A aplicação em `src/pulse_lite` fornece entrada, configuração, composição e transportes. Esses diretórios são empacotados juntos; nenhum deles é um segundo projeto ou uma biblioteca instalada separadamente.

| Caminho do produto | Conteúdo |
|---|---|
| `src/core/domain/` | Entidades, estados, lifecycle, invariantes e cálculos puros. |
| `src/core/application/` | Serviços de autoria, relações, progresso, guia, correções, retirada e conhecimento. |
| `src/core/storage/` | SQLite, transações, revisões, replay, histórico e busca local. |
| `src/core/storage/migrations/` | Migrations Lite distribuídas no mesmo artefato. |
| `src/core/contracts/` | Tipos, validação e schemas operacionais, com fonte canônica em `schemas/`. |
| `src/pulse_lite/` | CLI, configuração, startup e composição do processo local. |
| `src/pulse_lite/transport/` | Adaptadores MCP/HTTP e serialização limitada. |
| `src/pulse_lite/resources/` | Os oito documentos operacionais. |
| `src/pulse_lite/web/` | Assets compilados do frontend para a instalação normal. |
| `frontend/` | Fontes React/TypeScript e build privado da UI. |
| `tests/` e `docs/` | Validação e documentação do mesmo produto. |

`core` e `pulse_lite` são nomes de importação internos da mesma distribuição `okto-pulse-lite`. Não criar outro `pyproject.toml` em `src/core`, wheel de core, dependência por path, versão própria de core ou aplicação Community separada. O `frontend/package.json` serve ao build da UI e permanece privado; o frontend é distribuído junto com o aplicativo, sem um segundo produto ou servidor obrigatório na instalação normal.

O core concentra as regras e não importa a camada `pulse_lite`. A composição e os transportes importam diretamente os serviços internos do core, sem uma interface de rede entre pastas nem framework de plugins obrigatório. Os paths dos componentes a extrair permanecem identificados nos upstreams para preservar proveniência; os destinos de implementação seguem o novo layout.

Um processo local serve UI em `/`, API em `/api/v1` e MCP Streamable HTTP em `/mcp`. O único comando é `pulse-lite`, com entrypoint `pulse_lite.cli:main`. A porta proposta é **8110**, configurável e distinta da instalação original. A versão e o release pertencem ao produto inteiro.

A checagem de distribuição deverá instalar o artefato fora do checkout em um ambiente limpo e confirmar que `core` e `pulse_lite` pertencem à mesma distribuição, com schemas, migrations, resources e assets disponíveis, sem instalação adicional de Core/Community ou dependência de `PYTHONPATH`. O contrato detalhado e os cinco aceites específicos estão em `design/REPOSITORY_LAYOUT.md` e na matriz de aceite.

UI e MCP chamam os mesmos serviços de aplicação. Os serviços validam contratos e invariantes, aplicam a transação, atualizam revisões e retornam DTOs. Evitar uma implementação de regras no frontend e outra no MCP. O frontend pode gerar tipos a partir dos contratos, mas não pode ser a fonte de verdade dos cálculos.

O host deve bindar em loopback por padrão e usar a identidade/token da conexão local, sem Clerk, conta externa ou framework de papéis corporativos. O token da conexão não cria perfis de permissões: ele protege o acesso ao serviço local e identifica a origem dos registros. Não há telas de usuários, papéis, equipe, autorizações por ferramenta ou configuração de permissões para começar. A configuração de Streamable HTTP deve seguir os requisitos de transporte, incluindo tratamento de origem apropriado. [Referência MCP: transporte](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports).

### Persistência lógica

| Grupo | Tabelas/estruturas propostas | Responsabilidade |
|---|---|---|
| Domínio | projects, discoveries, specs, requirements, criteria, scenarios, cards, decisions | Dados atuais e revisões. |
| Ligações | relations, scenario_criteria | Dependências e associações únicas. |
| Conteúdo | resources, resource_revisions, messages | Corpos versionados e conversa referenciada. |
| Progresso | progress_reports, implementation_items, validation_items | Histórico simples; estado atual materializado em critério/cenário. |
| Conhecimento | knowledge_nodes, knowledge_edges, canonical_snapshots, FTS5, knowledge_proposals | Projeção local reconstruível, camadas e propostas. |
| Operação | entity_history, request_replays, schema_migrations | Histórico, recuperação de chamadas e versão do banco. |

Esses são nomes lógicos para orientar migrations, não um DDL já instalado. O implementador deve preferir tabelas relacionais com constraints claras, evitando introduzir um framework de event sourcing para os relatórios.

Constraints mínimas: IDs únicos, FKs dentro do projeto, unicidade de pares Scenario/Criterion, unicidade de responsável registrado por Criterion, unicidade de relação ativa equivalente e chave de replay por identidade local/ferramenta/projeto/request_id. Índices devem servir as consultas por Spec/Card/estado e o ordenamento estável das páginas.

As transações abrangem dados atuais, registro de progresso, revisões afetadas e snapshot de retorno. A primeira implementação usa SQLite com foreign keys e WAL. Configurações concretas de concorrência, busy timeout e backup precisam ser verificadas nos testes de integração; a referência Python deste pacote não simula essas garantias.

### Revisões e cache

Revisão é um inteiro crescente associado a mudanças relevantes. A revisão exposta por um Card/Spec também precisa avançar quando mudanças relacionadas afetam seu contexto ou guia. Isso permite detectar concorrência sem pedir ao agente um manifesto de todas as dependências.

Recursos operacionais usam URI/versão/hash; entidades mutáveis usam revisão. A cache do harness é uma capacidade a medir, não uma garantia do produto. Um resultado de replay não deve ser apresentado como fotografia atual sem uma releitura quando o estado já avançou; ele identifica a operação anteriormente aceita e a necessidade de atualizar o contexto.

### Instalação e recuperação

A entrada normal será **`pulse-lite serve`**. Ela resolve a home, executa `ensure_initialized()` e inicia o mesmo serviço local. `pulse-lite init` continua disponível para quem quiser preparar o ambiente sem iniciar o servidor. `status`, `backup` e `export` não inicializam uma home ausente por efeito colateral. Essas funções administrativas não consomem ferramentas MCP.

```sh
pulse-lite serve
pulse-lite serve --home /caminho/para/pulse-lite
pulse-lite init --home /caminho/para/pulse-lite
```

| Situação | Comportamento obrigatório |
|---|---|
| Home ainda não inicializada | Criar estrutura Lite, configuração e banco; concluir bootstrap e iniciar. |
| Home Lite válida | Reutilizar dados, token e configuração; iniciar sem reinicialização. |
| Diretório alternativo | Prioridade: `--home` explícita, depois `PULSE_LITE_HOME`, depois `~/.pulse-lite`. `--data-dir` é alias. |
| Flags repetidas | Aceitar somente quando os caminhos normalizados apontarem à mesma home; caso contrário erro de uso sem mutação. |
| Inicialização interrompida | Recuperar somente o staging reconhecido; nunca tratar banco parcial ou estrangeiro como banco vazio. |
| Configuração/DB incompatível ou inválido | Erro acionável; preservar os arquivos. Não sobrescrever para fazer o servidor iniciar. |
| Outro processo na mesma home | Usar exclusão de escrita/inicialização; explicar o processo/lock em vez de inicializar novamente. |
| Banco Pulse completo encontrado | Não migrar nem adotar automaticamente. A namespace de dados Lite é independente. |

O selector de home deve funcionar antes ou depois do subcomando, normalizar `~` e caminhos relativos, e usar a mesma resolução em todos os comandos. Não herdar `DATA_DIR`, `OKTO_HOME` ou `.env` do Pulse completo. Não alterar variáveis de ambiente do processo pai. A configuração local tem schema próprio em `design/cli-config.schema.json`.

As regras detalhadas de lock, escrita atômica, bootstrap interrompido, configuração existente e versão do banco estão em `design/startup.md` e `design/startup.json`. A implementação deve separar `resolve_home`, `inspect_home`, `ensure_initialized` e `start_server`, para que `init` e `serve` compartilhem o mesmo código.

O fluxo atual de obter/copiar a configuração MCP e adicioná-la ao harness permanece. O Lite pode mostrar endereço e configuração local úteis ao final do startup, mas não edita arquivos de clientes, não instala plugins e não detecta/configura automaticamente todos os harnesses. O pedido foi unificar inicialização e execução, preservando o restante da experiência.

Essa mudança é intencional em relação à base auditada: o CLI atual contém `init` separado, e `serve` recusa a home padrão implícita ainda não inicializada. A condição atual não rejeita todas as homes explícitas; o Lite terá uma regra uniforme para qualquer home escolhida. Os caminhos/linhas de evidência estão no documento de startup; não são uma descrição do Lite já implementado.

O pacote distribui frontend compilado e resources operacionais. Depois da instalação, o fluxo central deve funcionar sem acesso à internet, download de modelo de embeddings ou servidor de grafo. O lock de dependências e a matriz de sistemas suportados serão fixados durante a implementação e verificados em empacotamento.

## 15. Interface local

A UI deve permitir ao humano entender e editar o mesmo estado que o agente manipula. O recorte inicial inclui navegação de projeto, Discovery/Spec, Kanban, detalhe do Card, editor de resultados e workspace de recursos/conhecimento.

No Card e na Spec, mostrar sempre: percentual de implementação com `done/total`, percentual de validação com `passed/total`, resumo de falhas/bloqueios/resultados desatualizados e acesso à mesma lista de pendências de `pulse_next`. Para `unknown`, mostrar “não definido” ou “não disponível”, nunca preencher zero por conveniência visual.

O formulário de progresso oferece checklists por critério/cenário, resumo opcional e histórico. Não haverá botões de “aprovar validação”, upload de recibo ou seleção de revisor obrigatório. Cancelamento, retirada e reabertura deixam efeitos de escopo visíveis. A UI apresenta `evaluate` nas entidades Discovery e Spec, oferece `revise`/`start`/`complete` conforme o estado e mostra o Bug corretivo quando o guia encaminhar uma pendência. Adicionar Task, Bug ou Scenario numa Spec em execução mantém a etapa atual e atualiza os indicadores.

A UI deve exibir a distinção entre “resultado registrado” e o estado do workflow. O termo “validado” não deve sugerir execução independente quando a fonte é um relato do agente.

## 16. Orçamento de contexto e complexidade

Reduzir o número de ferramentas é necessário, mas não prova que o sistema será leve. Precisamos controlar, separadamente, catálogo de entrada, documentação carregada, contexto de projeto, tamanho das respostas e quantidade de chamadas repetidas.

### Limites de resposta propostos

| Superfície | Limite de corpo serializado UTF-8 | Regra |
|---|---:|---|
| `pulse_next` | 8.192 bytes | Até 10 pendências por página, padrão 5; até 3 ações. |
| `pulse_report_progress` | 16.384 bytes | Resumo/referência do relatório, revisão do Card, replay e guia inicial. |
| `pulse_list` | 8.192 bytes | Resumos, paginação estável; nunca corpos completos por padrão. |
| `pulse_read` / contexto | 16.384 bytes | Paginação/chunks explícitos quando necessário. |
| Resource operacional individual | 5.000 bytes | Texto curto, versionado e por atividade. |
| Bootstrap + uma atividade | 8.000 bytes | Carregamento sob demanda e cache por versão/hash. |

Esses limites precisam ser aplicados depois de serializar, porque `maxItems` e `maxLength` não garantem um tamanho em bytes. O paginador pode devolver menos itens que o limite pedido para respeitar o orçamento; os totais continuam globais e o cursor indica a continuação. Erros e envelopes também precisam caber.

<!-- METRICS_START -->
### Medição dos arquivos finais deste plano

| Artefato medido | Bytes UTF-8 | Tokens de referência `cl100k_base` |
|---|---:|---:|
| Catálogo completo: nomes, descrições e schemas de entrada das 19 ferramentas | 23.184 | **5.212** |
| Subset opcional de execução com seis ferramentas, se o host filtrar | 6.924 | 1.535 |
| Corpos dos oito resources, somados | 19.027 | 3.452 |
| Bootstrap + execução | 4.768 | **882** |

Bootstrap mais uma atividade fica entre **788 e 1.111 tokens de referência**. Somar todos os resources mede o acervo, não o carregamento inicial previsto. O subset de seis ferramentas é apenas uma configuração de medição possível; não adiciona ferramentas ao produto nem pressupõe que todo host implemente filtragem dinâmica de ferramentas.

As medidas são reproduzíveis em `evaluation/context-measurements.json` e `scripts/measure_context.py`, usando JSON compacto com chaves ordenadas e `tiktoken 0.14.0`. Não incluem wrappers, instruções do host, respostas, contexto do projeto, retries ou o tokenizer do modelo local. Portanto não são medidas de sessão, qualidade ou latência.
<!-- METRICS_END -->

A meta de engenharia inicial é manter o catálogo completo abaixo de 8.000 tokens de referência e bootstrap + execução abaixo de 1.200. Um filtro opcional de exposição de ferramentas no host pode mirar 3.000 tokens de catálogo, mas só conta como benefício se o host realmente filtrar ferramentas antes de montar o prompt. O produto continua tendo as mesmas 19 ferramentas globais. Esse filtro é apenas otimização de contexto, não um perfil de permissão, e não precisa de UI/configuração própria no primeiro Lite.

Os schemas de saída completos são maiores, especialmente o leitor de conteúdo. Seu tamanho é relevante para manutenção e testes; por padrão eles não são conteúdo operacional entregue ao modelo. Esta separação não dispensa medir o prompt real produzido pelo harness.

## 17. Ordem de construção e critérios de saída

O plano é organizado por dependência técnica. Não há estimativa de calendário: ela dependerá da equipe, do reaproveitamento efetivo e do ambiente local de validação.

| Fase | Entrega | Dependência | Condição de saída |
|---|---|---|---|
| P0 — Isolar o fork | Monorepo/projeto único, `src/core` interno, composição e dados próprios | Nenhuma | Um único projeto empacota core e aplicação, sem dependência de Core/Community. |
| P1 — Domínio e persistência | Entidades, migrations, CRUD, relações, revisões e histórico | P0 | Integridade e recovery básicos funcionam num banco novo e após restart. |
| P2 — Progresso e guia | `pulse_report_progress` + `pulse_next` como primeira fatia completa | P1 | Casos de contagem, pendência, stale, patch e concorrência passam no serviço real. |
| P3 — Fluxo simples | `evaluate`, revisão, conclusão, correções, bloqueio, reabertura e retomada | P2 | Mesmo agente avalia, responde e valida; crescimento da Spec não a reinicia. |
| P4 — MCP e resources | 19 ferramentas, oito documentos, retornos tipados e limites | P3 | Cliente real opera o fluxo e o fallback de leitura dos resources. |
| P5 — UI local | Spec, Cards, percentuais, pendências, progresso e renderizadores locais | P4 | UI e MCP observam e alteram o mesmo estado. |
| P6 — Conhecimento | Recursos versionados, Working/Canonical, FTS5 e propostas | P1/P3/P4 | Fontes e revisões são preservadas; conhecimento não governa progresso. |
| P7 — Empacotamento | Artefato único com core/UI/resources, `serve` com auto-init, backup e recuperação | P5/P6 | Distribuição instalada fora do checkout inicia com um comando e preserva a home existente. |
| P8 — Avaliação local | Comparação direta × Pulse completo × Lite | P7 | Resultados observados e reproduzíveis, com falhas e custos documentados. |

O shell da UI, os renderizadores e a implementação do índice podem avançar em paralelo depois que os contratos de P1 estiverem estáveis. A integração deve priorizar P2: um dashboard bonito sem guia confiável não satisfaz a finalidade do fork.

Cada fase tem tarefas, caminhos de artefatos e condições de saída em `implementation/phases.json`. O backlog `implementation/tasks.json` detalha unidades de trabalho com dependências, entregáveis e IDs de aceite; seu schema permite checar integridade e ordem sem carregar esse material no contexto operacional do agente usuário. A execução deve usar o contrato como fronteira de comportamento, sem traduzir os novos DTOs de volta ao modelo antigo de recibos.

## 18. Aceite funcional e avaliação com modelos locais

### Aceite do produto

O catálogo precisa ter exatamente 19 ferramentas; os oito protocolos precisam ter conteúdo idêntico por leitura nativa e fallback. Saves e retornos devem validar contra os contratos. Revisões, referências, retirada e limites precisam ser exercitados no servidor de verdade.

As categorias críticas de aceite são: integridade de escopo, fórmulas, deduplicação, tratamento de população vazia, cobertura estrutural, independência implementação/validação, invalidação, atomicidade de relatos, recuperação de escrita, lifecycle sem aprovação, paginação consistente, renderização local e preservação das camadas de conhecimento. A matriz executável como checklist está em `tests/acceptance-matrix.json`.

A referência de progresso incluída no pacote e seus testes cobrem a parte semântica com fixtures. Eles não provam comportamento de SQLite, HTTP, autenticação, ferramentas do harness ou desempenho de um LLM. Os mesmos cenários devem ser convertidos em testes de integração contra a implementação.

### Protocolo de benchmark

Comparar três condições principais: instrução direta no mesmo harness, Pulse completo na base fixada e Pulse Lite com as 19 ferramentas. Uma exposição filtrada por atividade no host é uma quarta condição opcional, identificada separadamente. Ela não cria permissões por agente.

Manter tarefa, repositório inicial, critérios de aceite, modelo, revisão, quantização, engine, hardware e limites equivalentes. Separar cache frio de cache quente. Registrar tokenizer real, prompt construído pelo cliente, chamadas, erros de argumento, retries, contexto máximo, tokens observados, tempo de parede, intervenções e acerto final. Repetir cada caso ao menos três vezes; apresentar as observações individuais e a dispersão, sem tratar essa amostra pequena como estimativa universal.

As famílias estão em `evaluation/benchmark.json`: feature pequena, bug brownfield, retomada de sessão, correção após falha, cenário compartilhado, mudança de escopo, conhecimento/diagrama, recuperação após perda de resposta/conflito, handoff em `evaluate`, correção de Card histórico e teste novo sobre Card `done`. O startup também tem verificação própria, sem contabilizá-lo como inferência do modelo.

A prioridade de decisão é: resultado correto, ausência de falsa conclusão, retomada útil, chamadas inválidas e só então custo/latência. O Lite pode acrescentar custo numa tarefa trivial; esse resultado deve ser registrado. A hipótese de valor está sobretudo na orientação, na retomada e na clareza do escopo. Não há ganho quantitativo comprovado apenas por reduzir schemas.

## 19. Limites e riscos que permanecem

| Limite ou risco | Consequência e tratamento |
|---|---|
| Resultados autodeclarados pelo agente | O percentual representa o estado registrado. Não é prova independente de implementação correta. |
| Mudanças de código fora do Pulse | O agente precisa redefinir validações afetadas; integração automática é extensão futura. |
| Granularidade dos critérios | Itens têm peso igual. Evitar interpretar percentual como esforço ou prazo. |
| Schemas de leitura maiores que os de escrita | Validar no servidor; retornar somente a variante pedida; medir o comportamento do host. |
| Corpo grande ou Unicode multibyte | Orçamento por bytes e paginação/chunks explícitos, sem truncamento. |
| Busca textual mais simples que busca semântica | FTS5 atende ao recorte inicial; avaliar embeddings por evidência de necessidade. |
| Acoplamento de componentes do upstream | Extração seletiva e inspeção de imports; não manter o servidor completo por conveniência. |
| Alteração de escopo depois de conclusão | Guia volta a indicar falta; reabertura e histórico deixam a mudança visível. |
| Desempenho em modelos quantizados ainda não medido | P8 precisa usar o hardware/modelo escolhidos; o plano não promete um número de aceleração. |

Ficam fora da primeira versão do produto: Stories, Topics, Sprints, Test Cards, gestão de usuários/equipes, papéis, perfis de permissão por agente, proibição de responder às próprias perguntas, separação obrigatória entre autor e avaliador, arquitetura como gate, validação humana obrigatória, recibos formais, comandos arbitrários de execução, upload binário, ingestão remota ilimitada, migração automática do banco legado e agentes autônomos de fundo.

## 20. Entrega para implementação

Este pacote reúne plano, decisões, layout do monorepo/projeto único, contratos, resources versionados, mapa de reaproveitamento, fases, aceites, benchmark e código de referência focado em progresso, encaminhamento corretivo e ciclo de vida. Ele não é a implementação do produto. `IMPLEMENTATION_HANDOFF.md` é a entrada curta para o agente que construirá o produto; `README.md` explica como reproduzir as verificações do pacote.

A primeira meta de construção é uma fatia pequena: criar projeto/Spec/requisito/critério/cenário/Card, associar o critério, registrar um resultado e receber de volta um guia correto. Depois integrar estados com `evaluate`, MCP, UI, conhecimento e o startup unificado. A resolução da home e o bootstrap entram cedo no desenvolvimento para permitir testes de processo; P7 fecha seu empacotamento e recuperação. Essa sequência torna o requisito central verificável antes que a amplitude da plataforma volte a crescer.

<!-- VALIDATION_START -->
### Verificação realizada nesta entrega

| Verificação | Resultado observado |
|---|---:|
| Schemas de contrato conferidos | 39 |
| Casos positivos/negativos de entrada | 144 aprovados |
| Casos positivos/negativos de saída | 84 aprovados |
| Exemplos de entidades persistidas | 13 básicos + 15 variantes R2 aprovados |
| Exemplos do guia compatíveis com os envelopes | 11 aprovados |
| Testes das referências de progresso e ciclo de vida | 87/87 aprovados (63 + 24) |
| Fixtures estáticas da configuração CLI | 9 aprovadas; startup real ainda não executado |
| Resources com hash, conteúdo e contrato conferidos | 8 |
| Tarefas de implementação com dependências e aceites | 33 verificadas como backlog, não executadas |
| Organização do monorepo | Um projeto/distribuição, core em `src/core`; cinco aceites específicos mapeados |
| Casos de aceite do futuro produto definidos | 98 — ainda não executados contra um produto Lite |

Os detalhes estão em `verification.json`, `contracts/validation-independent.json`, `resources/validation.json`, `design/startup-validation.json` e nos relatórios de referência em `tests/`. Na R3, a verificação do layout foi acrescentada; contratos, resources e referências semânticas permanecem idênticos à R2, cujos resultados de testes foram preservados. A especificação de startup detalha 18 cenários de processo a exercitar, além de seus fixtures de configuração. **A validação cobre o pacote de especificação e a referência semântica; não equivale a um servidor implementado nem a um benchmark de modelos locais.**
<!-- VALIDATION_END -->

## 21. Referências

1. [Pulse Core no commit auditado](https://github.com/OktoLabsAI/okto-pulse-core/tree/58d9f64b18e46951eb86aecd2df38d7c6c5a99f5).
2. [Pulse Community no commit auditado](https://github.com/OktoLabsAI/okto-pulse/tree/d2bfa4d235dfc4e522fcb94588fe9640c2795cad).
3. [MCP — tools e schemas de entrada/saída, especificação 2025-11-25](https://modelcontextprotocol.io/specification/2025-11-25/server/tools).
4. [MCP — Streamable HTTP, especificação 2025-11-25](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports).
5. [SQLite — FTS5](https://www.sqlite.org/fts5.html).

Os paths e URLs de cada componente reutilizável estão em `design/reuse-map.json`. A proveniência e a distinção entre evidência observada, decisão de design e trabalho ainda necessário estão em `design/provenance.json`.
