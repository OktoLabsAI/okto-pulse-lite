# Pulse Lite — handoff consolidado para o Codex

## Missão

Implemente o **Pulse Lite** conforme este pacote **R3, com contratos `2.0-plan`**, em checkout
isolado, por extração seletiva das bases Pulse Core e Community 0.4.3 fixadas em
`design/provenance.json`. Preserve os repositórios e bancos existentes. Entregue
código, migrations, UI, MCP, CLI, resources, testes e instruções de execução.
Este pacote é a especificação; seus testes de referência não são o produto pronto.

O objetivo é tornar SDD útil para modelos locais/quantizados: contexto pequeno,
poucas chamadas, retomada confiável e visão clara do trabalho que falta. O humano
pode examinar e editar o trabalho, sem aprovação humana obrigatória.

## Ordem de leitura

1. `PLAN.md`: decisões completas, arquitetura e comportamento.
2. `design/decisions.json`, `design/CHANGELOG_R3.md` e
   `design/REPOSITORY_LAYOUT.md`: decisões finais e projeto único com core interno.
3. `design/lifecycle.json`, `design/progress-semantics.md`,
   `design/progress-rules.json` e `design/startup.md`: regras além do JSON Schema.
4. `contracts/README.md`, `contracts/registry.json` e os schemas de domínio,
   entradas e retornos necessários à tarefa em execução.
5. `implementation/phases.json` e `implementation/tasks.json`: backlog por
   dependência e respectivos IDs de aceite.
6. `tests/acceptance-matrix.json` e `evaluation/benchmark.json`: validação do
   produto e protocolo de medição com modelos locais.

O relatório `pulse-lite-construction-plan.html` reúne plano, schemas completos,
resources, exemplos e aceites para consulta humana. Use os JSON individuais
para gerar tipos e validar os resultados reais.

## Precedência e limites

As últimas decisões do usuário e esta R3 prevalecem sobre `1.0-plan`, o estudo
`0.1-analysis` e regras do produto completo. Não copie gates antigos por estarem
em um serviço reaproveitado. Resolva divergências pela decisão mais recente,
ajuste documentação/fixtures relacionadas e registre a razão técnica.

- Exatamente **19 ferramentas MCP**, com os nomes em `contracts/tools.json`.
- Exatamente **oito resources operacionais**, sob demanda, com leitura MCP
  nativa e fallback idêntico por `pulse_read`.
- `pulse_next` é indispensável: pendências exatas e percentuais separados de
  implementação e validação, calculados pelo servidor. O modelo não envia %.
- `pulse_report_progress` recebe patches simples por critério/cenário e notas
  opcionais. A resposta já contém o guia atualizado.
- Sem `pulse_review_submit`, `pulse_evidence_submit`, Test Cards, ferramenta
  genérica de execução ou catálogo oculto em payload/resource.
- Mesmo agente pode perguntar/responder, elaborar/avaliar e construir/validar.
- Sem revisor independente, aprovação humana, emissor/reserva de recibos,
  assinatura, manifesto de autoridade ou coletor de evidências obrigatório.
- Sem RBAC, papéis, equipes, perfis de permissão por agente ou configuração
  inicial de permissionamentos. Token/identidade local serve conexão e atribuição.
- Perguntas abertas e propostas de conhecimento não criam fila de aprovação.
- Um filtro opcional de ferramentas no host reduz contexto; não é um perfil de
  acesso, nem requisito de setup do primeiro Lite.

Validação de schema, integridade referencial, concorrência e consistência da
conclusão continuam para preservar o significado dos dados e indicadores.

## Organização do monorepo — decisão obrigatória

Construa **um único projeto Pulse Lite**, com `pyproject.toml` na raiz. Coloque
o core em **`src/core`**: domínio, serviços de aplicação, armazenamento,
migrations e contratos. CLI, configuração, startup, composição, transportes,
resources e assets da UI ficam em `src/pulse_lite`.

Os nomes de importação `core` e `pulse_lite` pertencem à mesma distribuição
`okto-pulse-lite`. Não crie uma lib Core, outro projeto Python, wheel separado,
instalação editável própria, dependência por path ou release independente.
Core/Community são apenas fontes de extração, não os produtos a instalar.

O frontend fica no mesmo repositório, com package.json privado para build;
seus assets entram no único artefato do aplicativo. A instalação normal usa
um processo local e o comando `pulse-lite serve`, sem servidor Core separado.

Use `design/repository-layout.json` como mapa de destinos e dependências.
Confirme em ambiente limpo, fora do checkout, que os dois módulos internos,
schemas, migrations, resources e UI vêm da mesma instalação.

## Estados e avaliação

| Entidade | Caminho de sucesso | Retorno |
|---|---|---|
| Ideation / Refinement | `draft → evaluate → done` | `revise`: evaluate→draft; cancelar de draft/evaluate. |
| Spec | `draft → evaluate → in_progress → done` | `revise`: evaluate→draft; cancelar estados não terminais. |
| Task / Bug | `not_started → in_progress → done` | blocked/resume, cancel e reopen; sem evaluate próprio. |

`evaluate` torna a etapa de avaliação/handoff observável e usa revisão/histórico
comuns. Não exige documento de avaliação. Para mudar conteúdo material da versão
em avaliação, usar `revise`. Notas, perguntas/respostas e apresentação continuam
possíveis. `start` da Spec parte de evaluate; `complete` parte de in_progress.
Reabrir Discovery leva a draft; reabrir Spec/Card leva a in_progress.

Patches de implementação/validação pertencem à Spec in_progress. Não exigir
`start` do Card antes de um relatório: Card not_started pode receber progresso,
sem mudança automática de workflow. Card blocked completamente resolvido pode
concluir diretamente, sem resume intermediário. Summary-only é registro de
histórico, não implementação ou validação.

## Progresso e registro simples

- Implementação: `floor(100 × critérios done / critérios ativos)`.
- Validação: `floor(100 × cenários passed atuais / cenários ativos)`.
- failed, blocked, not_run e stale permanecem no denominador sem contar como
  validação bem-sucedida. Executar teste não equivale a fazê-lo passar.
- População vazia/desconhecida retorna percent null/unknown, sem falso 100%.
- Spec inclui critérios sem responsável e deduplica IDs de cenário; não calcula
  média dos Cards. Card conta seus critérios e cenários correspondentes.
- Lacuna estrutural pode coexistir com 100% dos itens cadastrados: cenário
  ausente, Card vazio e dependência pendente continuam no guia.
- Implementação e validação são independentes, inclusive em TDD. Não impor
  implementação done como pré-condição para registrar passed.

Report é transacional. Omissão não limpa itens. Aplique implementação/invalidação
antes dos resultados de validação da mesma chamada. Mesmo estado repetido ou
resumo isolado não invalida resultados. Mudança material afeta somente o escopo
relacionado segundo as regras normativas.

Use `expected_revision` inteiro e `request_id` opcional. Replay devolve a operação
já aceita, possivelmente com guia antigo; nunca restaura estado anterior. Cenários
compartilhados/correções avançam todas as revisões afetadas atomicamente.

## Trabalho novo e Bug durante execução

Adicionar Task, Bug, critério ou Scenario **mantém a Spec in_progress**. Card novo
nasce not_started; Criterion novo not_started; Scenario novo not_run. Denominadores
podem crescer sem apagar entregas. Card vazio não inventa população; cria uma
pendência estrutural. Criar Bug não fabrica resultado failed.

Para acompanhar uma correção em Bug separado:

1. Mantenha o Criterion original no implements do Card histórico.
2. Dê ao Bug critério próprio da correção com implements.
3. Use `corrects` do Bug ao original, na mesma Spec, para encaminhamento explícito.
4. Permita Scenario compartilhado entre original e correção.
5. Report do Bug ativo pode atuar em critérios próprios ou explicitamente
   corrigidos e cenários correspondentes. Não transfira o owner.
6. Guia usa `correction_ref` e aponta o Bug sem exigir reabertura dos dois Cards.
   Percentuais do Bug permanecem próprios; originais assumidos também precisam
   estar resolvidos para concluir o Bug.

Bug sem origem rastreável não precisa corrects. Desativar Bug/ligação antes da
resolução deixa a falta original visível novamente. Não há entrega por cancelamento.

Um Scenario adicional sobre Card done em Spec in_progress pode ser executado e
registrado sem reopen quando o patch é somente de validação. Repetir estado de
implementação idêntico é no-op tolerado, sem alteração material. Retrabalho material
usa reopen do original ou Bug corretivo ativo. Spec done precisa reopen antes de
ganhar escopo, voltando a in_progress e preservando o Canonical anterior.

## CLI e operação local

`pulse-lite serve` resolve a home, inicializa se necessário e inicia. `init`
permanece opcional e usa o mesmo `ensure_initialized`.

```sh
pulse-lite serve
pulse-lite serve --home /caminho/para/home-lite
pulse-lite init --home /caminho/para/home-lite
```

Precedência: `--home` (alias `--data-dir`) > `PULSE_LITE_HOME` > `~/.pulse-lite`.
Não herdar DATA_DIR/.env do upstream. Repetir init/serve preserva dados, token e
configuração. Home estrangeira, interrompida ou incompatível segue startup.md,
sem sobrescrita ou adoção silenciosa.

`status`, `backup` e `export` não inicializam homes ausentes. Configuração MCP
continua sendo obtida/copiada pelo usuário e adicionada ao harness. Não editar
arquivos de clientes automaticamente nem acrescentar onboarding de permissões.

## Arquitetura e backlog

Monorepo Python/React com um único projeto e distribuição `okto-pulse-lite`,
core interno em `src/core` e aplicação em `src/pulse_lite`. SQLite é a fonte
de verdade; um processo local serve UI, `/api/v1` e `/mcp`, na porta proposta
8110 configurável.
UI e MCP compartilham application services. Working/Canonical e FTS5 vivem no
banco local. Grafx, embeddings, cloud login e inferência de fundo não são
dependências de startup ou de progresso.

Não importe o servidor completo para desabilitar funções por flags. Reaproveite
os componentes selecionados em reuse-map.json. Crie DB nova com migrations;
não migre dados legados automaticamente.

Siga as **33 tarefas** em **nove fases P0–P8**. São trabalho a executar, não
tickets já concluídos nem estimativas. Priorize autoria → report → guide. O
resolver/primeiro bootstrap entram em P0/P1; P7 fecha empacotamento e recuperação.
Paralelize UI/contratos/recursos quando as interfaces estiverem estáveis, mantendo
as regras numa camada comum.

## Validação e entrega esperadas

Converta fixtures/referência em testes contra o serviço real. Execute os **98
casos de aceite** e registre resultados por ID, incluindo SQLite/restart,
concorrência, MCP real, resources, UI e instalação offline. Trave dependências
verificadas do produto; requirements-plan.txt pertence apenas a este pacote.

Verifique limites de bytes após serialização e suporte real de engine/harness
aos schemas. Valide outputs no servidor, sem anunciar suas grandes uniões por
padrão. Uma projeção compatível de entrada mantém tipos/invariantes, sem JSON
livre nem aumento do catálogo.

Execute benchmark comparável: direto, Pulse completo fixado e Lite; filtro de
exposição opcional separado. Registre modelo, quantização, engine, hardware,
tokenizer, cache, chamadas, erros, tokens, intervenções, acerto e tempo. Se
o ambiente impedir uma execução, registre not_run e a causa; testes puros e
contagens de referência não demonstram ganho real de inferência.

Entregue código e instruções de startup, aceites que passaram, comandos usados
e limitações comprovadas. O critério central é o agente especificar, retomar,
executar, registrar e concluir trabalho por pendências confiáveis, incluindo
crescimento de escopo e correções, sem a burocracia retirada do Lite.
