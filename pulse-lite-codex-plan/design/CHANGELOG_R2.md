# Consolidação R2 — decisões incorporadas

Esta revisão substitui `1.0-plan` como handoff para implementação. A primeira
versão do produto continua sendo o Lite inicial; R2 é a revisão do plano, não
uma alegação de que o produto já possui duas versões.

| Tema | Definição consolidada |
|---|---|
| Autoria e avaliação | Mesmo agente pode perguntar/responder, construir/validar e elaborar/avaliar. |
| Permissões | Removidos papéis, RBAC, perfis de agente e configuração de permissionamentos. |
| Startup | `serve` compartilha `ensure_initialized` com `init`, resolve home e inicia em um comando. |
| Discovery | `draft → evaluate → done`; retorno por `revise` e cancelamento. |
| Spec | `draft → evaluate → in_progress → done`; retomada terminal vai a `in_progress`. |
| Avaliação | Revisão/histórico comuns; conteúdo material muda depois de `revise`; sem aprovador ou recibo. |
| Escopo em andamento | Acrescentar Task/Bug/Scenario mantém `in_progress`, recalcula os itens e preserva o resto. |
| Correção histórica | `corrects` liga Bug ao critério original; guia aponta o Bug sem obrigar reabertura dupla. |
| Teste adicional | Scenario `not_run`; report somente de validação pode operar Card `done` em Spec em andamento. |
| Guia | Mantém percentuais independentes e pendências exatas; adiciona referência corretiva quando aplicável. |
| Contagem pública | Permanece em 19 tools e oito resources; nenhum novo catálogo interno. |

## Decisões técnicas necessárias para tornar a proposta implementável

`corrects`, seus efeitos de revisão e a autorização de escopo do report foram
formalizados nesta revisão para resolver a lacuna de encaminhamento do Bug.
São regras de domínio, não perfis de permissão. Um Bug sem origem rastreável
continua permitido; a relação é necessária para desviar a pendência do Card
original para ele de modo determinístico.

A precedência da home e o congelamento de conteúdo material em `evaluate`
também foram fechados como escolhas de implementação. A avaliação usa as
revisões comuns e não introduz um mecanismo adicional de provas.

Os arquivos normativos, exemplos, protocolos, testes de referência e aceites
devem concordar entre si. Os novos testes executados validam este pacote e sua
referência; os testes de produto e benchmark são tarefas para o Codex.
