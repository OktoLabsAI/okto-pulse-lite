# Semântica de progresso e pendências do Pulse Lite

**Versão de projeto:** `2.0-plan`. Este documento é uma especificação técnica para implementação no repositório. O contrato declarativo correspondente está em `progress-rules.json`; o payload do guia está em `guide.output.schema.json` e é incorporado aos outputs de `pulse_next` e `pulse_report_progress` pelo gerador de contratos.

## 1. Objetivo e limite da medição

O Pulse Lite deve informar ao agente o que falta fazer e quanto do escopo registrado foi implementado e validado. O servidor calcula os números a partir de critérios, cenários e relatos de progresso. O agente informa estados de itens; não informa percentuais prontos.

As métricas representam **cobertura dos itens registrados**, com peso igual por item. Não estimam esforço, complexidade ou horas restantes. Um cenário `passed` significa que seu resultado foi informado e continua atual segundo as alterações registradas. Isso não constitui prova independente da execução.

Não existe etapa de aprovação humana, segregação de autoria, RBAC, exigência de outro agente revisor, recibo autenticado, assinatura de proveniência, `base_ref` obrigatório ou impedimento de registrar validação antes de concluir a implementação. O mesmo agente pode escrever, avaliar, revisar, responder às próprias perguntas, implementar e informar resultados. `method=inspection` também pode ser executado pelo agente; não designa um papel humano. O estado `evaluate` sinaliza uma versão pronta para exame ou passagem de contexto, com a regra de edição descrita adiante.

## 2. Populações e responsabilidade

| Elemento | Regra |
|---|---|
| Critério | Pertence a um requisito de uma Spec. Tem no máximo um Card responsável, pela relação `implements`. |
| Cenário | Pertence à Spec e referencia de um a oito critérios. Não tem Card proprietário nem exige um Card separado para testes. |
| Implementação de Card | Todos os critérios ativos sob sua responsabilidade. |
| Validação de Card | União dos cenários ativos que referenciam pelo menos um de seus critérios ativos. |
| Implementação de Spec | Todos os critérios ativos da Spec, inclusive os ainda sem Card. |
| Validação de Spec | Todos os cenários ativos da Spec, contados uma vez por ID. |

Um cenário compartilhado pode aparecer na visão de dois Cards. A Spec o conta uma única vez. Tampouco calcula a média dos percentuais dos Cards: ela reconta os itens de seu próprio escopo. A relação `implements` não permite contribuições percentuais de vários Cards para um mesmo critério; trabalho paralelo deve ser decomposto em critérios distintos ou coordenado dentro do Card responsável.

Aplicável significa ativo e pertencente ao escopo consultado. O Lite não adiciona um sistema de dispensas ou exceções. `pulse_retire` retira explicitamente um item do escopo ativo e preserva seu histórico. O backend deve recusar vínculos ativos que ficariam inválidos, sem cascata implícita. Cancelar ou arquivar um Card não retira seus critérios dos denominadores da Spec. Critérios incompletos com responsável inativo geram a orientação de retomar o Card ou reatribuir a responsabilidade.

Criar um critério ou cenário aumenta imediatamente o denominador correspondente. Retirar explicitamente um cenário pode diminuir esse denominador. Se um critério ficar sem cenário ativo, surge uma pendência estrutural; não se fabrica uma validação de 100% para uma população vazia.

Um Bug usa `implements` para seus próprios critérios de correção. Opcionalmente, `corrects` liga esse Bug a um critério original da mesma Spec, preservando o responsável histórico. Os critérios originais assumidos por `corrects` geram obrigações adicionais no guia do Bug, sem entrar de novo em seus denominadores. A seção de correção abaixo define como reportar e concluir esse trabalho.

## 3. Estados e fórmulas

### Implementação

Estados informados: `not_started`, `in_progress`, `done`.

```text
total = quantidade de critérios ativos distintos no escopo
done = quantidade desses critérios cujo estado atual é done
percent = floor(100 × done / total), quando total > 0
```

`not_started` e `in_progress` permanecem no denominador e contribuem zero para o numerador. Não se atribui, por exemplo, 50% a um item iniciado: isso exigiria estimativas adicionais do agente e deixaria a métrica menos determinística.

### Validação

Estados informados: `not_run`, `passed`, `failed`, `blocked`. O servidor deriva `stale` quando uma observação anterior perdeu atualidade. O agente não envia `stale`.

```text
total = quantidade de cenários ativos distintos no escopo
passed = quantidade com resultado atual passed, sem invalidação posterior
percent = floor(100 × passed / total), quando total > 0
total = passed + failed + blocked + not_run + stale
```

O arredondamento para baixo evita mostrar 100% quando resta um item. Os contadores exatos acompanham o percentual. Um resultado antigo invalidado aparece em `stale`, sem ser contado simultaneamente como `passed` ou `failed`; a observação original permanece no histórico.

**As duas métricas são independentes.** Um cenário pode passar antes de o agente informar o critério como implementado, como em TDD ou registro parcial. O servidor aceita esse relato. Isso não conclui o Card: ainda há pendência de implementação. Uma mudança posterior no estado de implementação invalida a observação anterior relacionada, salvo quando o mesmo relato já fornece o novo resultado da validação.

### Ausência de escopo e desconhecimento

| Situação | Resposta |
|---|---|
| Alvo ativo, nenhum critério | Implementação `unknown`, `total=0`, `done=0`, `percent=null` e pendência de definir critérios. |
| Alvo ativo, nenhum cenário | Validação `unknown`, contadores zero, `percent=null` e pendência de definir cenários. |
| População completa indisponível | Contadores e percentuais dependentes dessa população são `null`; guia `unknown`; `pending_count=null`. |
| Alvo cancelado ou arquivado | Guia `inactive`, sem ações automáticas de execução. Contadores existentes podem continuar visíveis. |
| População vazia de alvo inativo | Métrica `not_applicable`, percentual `null`. Não corresponde a conclusão. |

### Exemplo de agregação

Card A possui um critério concluído; Card B possui nove critérios ainda não concluídos. A Spec tem implementação `1/10 = 10%`, mesmo que os Cards mostrem 100% e 0%. Se um cenário referencia critérios de ambos os Cards, ele aparece em ambos os guias, mas ocupa uma só posição no denominador da Spec.

Outro caso: dois critérios estão implementados e há apenas um cenário, que passou e cobre só o primeiro critério. A validação dos cenários existentes é 100%, mas o guia permanece `pending` por `scenario_missing` no segundo critério. O percentual não oculta a ausência de estrutura de validação.

## 4. Relato simples de progresso

`pulse_report_progress` recebe `project_id`, `card_id` e a revisão atual do Card em `expected_revision`. O contexto já lido pelo agente contém os IDs válidos dos critérios e cenários. O contrato não pede hashes de repositório nem identidade do emissor no input.

Patches de implementação ou validação só são aceitos enquanto a Spec está efetivamente ativa e `in_progress`. Não é necessário chamar `start` no Card antes de reportar: um Card `not_started` pode registrar o trabalho realizado e continua nesse estado até uma transição explícita. Relato apenas com resumo pode registrar histórico em qualquer estágio ativo, inclusive `evaluate`, sem alterar progresso.

O escopo normal de relato é o dos critérios do Card e dos cenários relacionados. Um Bug ativo também pode reportar os critérios originais explicitamente ligados por `corrects` ativo e os cenários que cobrem esses critérios. Essa regra permite realizar a correção pelo Bug sem transferir `implements` nem reabrir o Card histórico.

| Campo opcional | Conteúdo e limite |
|---|---|
| `implementation` | Até 20 atualizações de `{criterion_id, status, note?}`. |
| `validation` | Até 20 atualizações de `{scenario_id, status, note?, command?}`. |
| `summary` | Resumo de 1 a 2.000 caracteres. |
| `files_changed` | Até 20 caminhos informados como contexto, sem captura obrigatória do Git. |
| `request_id` | Chave opcional de repetição segura, de 8 a 128 caracteres. |

`note` e `command` têm até 1.000 caracteres. A ferramenta armazena `command` como texto contextual; não o executa. Deve existir pelo menos uma atualização ou um resumo não vazio. `files_changed` sozinho não substitui um relato de progresso. Arrays omitidos ou vazios preservam os demais itens e a outra dimensão. Um mesmo critério ou cenário não pode aparecer duas vezes no mesmo array.

```json
{
  "project_id": "pr-1",
  "card_id": "ca-2",
  "expected_revision": 7,
  "implementation": [
    {"criterion_id": "ac-2", "status": "done"}
  ],
  "validation": [
    {"scenario_id": "sc-2", "status": "passed", "command": "pytest tests/test_checkout.py"}
  ],
  "summary": "Critério implementado e cenário executado com sucesso."
}
```

O servidor valida todos os itens e a revisão antes de gravar. O relato inteiro é atômico. Dentro da transação, aplica primeiro a implementação e suas invalidações; em seguida aplica os resultados de validação enviados nesse mesmo relato. Assim, informar `done` e `passed` juntos não exige uma segunda chamada.

O resultado aceito mais recente para cada item é o atual. O histórico conserva as observações anteriores. A ordem é a de aceitação pelo servidor, protegida por revisão, sem confiar no horário informado pelo modelo. Timestamp, ator ou sessão e ID do registro são metadados produzidos pela infraestrutura.

Com `request_id`, a repetição exata não duplica o histórico nem desfaz relatos posteriores. O serviço associa a chave à identidade, ferramenta e projeto, devolvendo o snapshot da resposta originalmente aceita com `replayed=true`. Esse guia pode estar antigo se o trabalho já avançou; o agente relê o estado mutável antes de continuar. O replay nunca restaura um estado antigo no banco. Reutilizar a chave com outro payload gera conflito. Sem essa chave, um novo relato continua válido e pode criar uma nova observação no histórico. Isso é idempotência de transporte, sem um protocolo de recibos. A referência pura verifica preservação do estado, sem implementar esse envelope de transporte.

## 5. Invalidação e concorrência

| Alteração registrada | Implementação | Validação |
|---|---|---|
| Mudança efetiva de estado de um critério | Assume o novo estado informado. | Resultados anteriores dos cenários relacionados ficam `stale`. |
| Repetição do mesmo estado | Sem mudança. | Preservada. |
| Apenas resumo ou nota de relato | Sem mudança. | Preservada. |
| Mudança relevante do critério ou requisito | Critérios afetados voltam a `not_started`. | Cenários relacionados ficam `stale`. |
| Mudança relevante de cenário ou método | Preservada. | Resultado desse cenário fica `stale`. |
| Mudança nos critérios referenciados por cenário | Preservada. | Resultado desse cenário fica `stale`. |
| Reatribuição de responsável pelo critério | Critério volta a `not_started`. | Cenários relacionados ficam `stale`. |
| Novo resultado de validação | Preservada. | Assume o resultado informado, como observação atual. |
| Criar Bug ou relação `corrects` | Preservada nos itens existentes. | Preservada; não se inventa falha nem desatualização. |
| Retirar `corrects` ou inativar o Bug | Preservada; a rota corretiva deixa de valer. | Preservada; pendências originais continuam visíveis. |

Campos de comportamento são relevantes: `statement` de requisito ou critério; `given`, `when`, `then`, `method` e `criterion_ids` de cenário. Reclassificação que altere a obrigação também requer invalidação. Mudanças meramente descritivas, como título, e saves idênticos não devem invalidar trabalho. O plano do backend deve definir essa comparação em um ponto único, sem pedir ao modelo que produza uma árvore de impacto.

Um relato incrementa a revisão do Card emissor. Uma atualização de cenário compartilhado ou invalidação relacionada também incrementa as revisões dos demais Cards afetados. Relatos corretivos avançam a revisão do Bug, dos responsáveis originais e da Spec, mesmo quando o critério original ainda não tem cenário. Outros Bugs cujo guia assume os itens alterados também precisam receber nova revisão. Edições relevantes de critérios, cenários, responsabilidade ou rotas corretivas fazem o mesmo. O backend serializa essas mudanças na mesma transação; um Card com revisão antiga precisa ser relido antes de aceitar outro relato. A revisão do escopo usado pelo cursor do guia também muda.

Não há detecção automática obrigatória de mudanças externas de código. Quando retoma o trabalho após uma validação, o agente informa a mudança de estado de implementação ou registra `not_run` nos cenários afetados. Se o critério já está `in_progress`, repetir `in_progress` é um no-op e não invalida resultados; nesse caso é necessário informar `not_run`. Uma integração futura com o harness pode ajudar, mas o produto deve apresentar os números como estado registrado.

## 6. Guia e lifecycle

`pulse_next` consulta um Card ou uma Spec. O guia resolve populações, calcula métricas e produz pendências em quatro fases: estrutura, dependências, implementação e validação. Dependências e estrutura não aumentam o percentual de execução. Tampouco resultados de execução substituem uma relação ou cenário ainda ausente.

O payload tem nove campos de primeiro nível: `contract_version`, `target`, `status`, `implementation`, `validation`, `pending_count`, `pending`, `next_actions` e `page`. `target` identifica projeto, alvo, Spec, revisão, estado do workflow e overlay `archived`. Os estados do guia são `pending`, `complete`, `unknown` e `inactive`.

O guia ativo fica `complete` quando ambas as métricas são 100% e não há pendências estruturais, de dependência, de implementação ou de validação. Para uma Spec, todos os Cards não cancelados e não arquivados também devem estar `done`; os demais geram `card_completion_pending`. Uma Spec vazia não é concluída por vacuidade.

`complete` no guia indica que o trabalho registrado está coberto. O estado de workflow é separado. O relato de progresso não altera automaticamente o lifecycle. Enquanto a Spec draft tem lacunas estruturais, o guia oferece somente autoria e inspeção útil, sem mandar executar ou validar. Quando a estrutura está pronta, o guia oferece a próxima transição legal: uma Spec `draft` passa por `evaluate`, uma Spec `evaluate` por `start`, e somente uma Spec `in_progress` pode usar `complete`. Um Card pode concluir a partir de `not_started`, `in_progress` ou `blocked` quando o trabalho estiver resolvido e sua Spec estiver `in_progress`; a transição limpa `blocked_reason` sem exigir `start` ou `resume` intermediário. Não há aprovação humana nessa transição.

Mudanças posteriores podem tornar o guia pendente novamente. Um Card histórico `done` com trabalho material não coberto por um Bug corretor recebe orientação para `reopen`. Se um Bug ativo explicitamente assume esse trabalho, o guia encaminha ao Bug. Pendências somente de validação podem ser executadas e reportadas no Card `done` enquanto a Spec permanece `in_progress`, sem reabertura. O backend não deve apresentar progresso concluído apenas porque o estado gravado ainda é `done`.

As ações são instruções operacionais curtas, com sujeito, ferramenta quando aplicável, referência de contexto e URI de recurso. Implementar e executar testes acontecem no harness do agente; nesses casos, `tool=null` evita fingir que uma ferramenta do Pulse executa a tarefa. O guia não executa operações, reserva trabalho ou concede autorização. Para uma Spec ainda sem requisito, a pendência criterion_missing orienta primeiro pulse_requirement_save, pois criar um critério exige requirement_id; só então se avança aos critérios e cenários.

Referências de conteúdo seguem `pulse-lite://projects/{project_id}/{collection}/{id}`. Recursos de protocolo seguem `pulse-lite://protocol/{topic}@2.0-plan`. A referência curta permite buscar detalhes por `pulse_read` em vez de repetir o conteúdo inteiro no guia.

## 7. Avaliação, autoria e crescimento do escopo

| Entidade | Caminho principal | Retorno para trabalho |
|---|---|---|
| Discovery | `draft → evaluate → done` | `revise` leva de `evaluate` a `draft`; `reopen` de `done/cancelled` a `draft`. |
| Spec | `draft → evaluate → in_progress → done` | `revise` leva de `evaluate` a `draft`; `reopen` de `done/cancelled` a `in_progress`. |
| Card | `not_started → in_progress → done`, com `blocked/cancelled` | Sem `evaluate` obrigatório; conclusão direta também é possível quando as condições reais estiverem satisfeitas. |

`cancel` é possível nos estágios não terminais: `draft/evaluate` de Discovery; `draft/evaluate/in_progress` de Spec; `not_started/in_progress/blocked` de Card. `archive` é um overlay, e `restore` apenas o remove, preservando o estado anterior. A matriz normativa está em `lifecycle.json`.

Em `evaluate`, o conteúdo material da Discovery/Spec e da árvore avaliada fica fechado para alteração. Isso inclui enunciados, critérios, comportamento dos cenários, Cards do escopo e associações materiais. O agente usa `revise` para voltar a `draft`, altera o conteúdo e sinaliza `evaluate` novamente. Metadados de apresentação, notas, perguntas, respostas e histórico sem patch de execução continuam disponíveis. Revisões inteiras e histórico comum identificam a versão; não existe um documento especial de assinatura ou aceite.

O mesmo agente pode fazer toda essa sequência. Uma resposta só precisa apontar a uma pergunta existente do mesmo projeto e assunto; o autor da pergunta pode respondê-la. Perguntas abertas não bloqueiam por si só `start` ou `complete`.

Adicionar uma Task, Bug, critério ou cenário em Spec `in_progress` **mantém a Spec em `in_progress`**. O novo Card começa `not_started`, o novo critério `not_started` e o novo cenário `not_run`. Os denominadores correspondentes aumentam, e o trabalho anterior permanece. Uma queda de percentual por expansão de escopo não representa apagar a execução registrada.

Um teste novo é um Scenario; não se acrescenta um Test Card. Se ele cobre um critério de Card histórico `done`, o agente pode executá-lo e reportar `passed`, `failed` ou `blocked` usando o próprio Card, sem reabrir apenas para validar. `failed` continua sendo uma observação válida e reduz a validação; não muda automaticamente o workflow nem a implementação. Se a investigação exigir mudança de implementação, essa mudança deve ocorrer após `reopen` ou pelo Bug corretor explicitamente ligado. Reenviar o mesmo estado de implementação é permitido como no-op; alterar efetivamente esse estado pelo Card `done` requer reabertura.

## 8. Correção por Bug sem reabrir dois Cards

`corrects` tem direção **Bug → Criterion original**, dentro da mesma Spec. Ela é opcional para um Bug sem origem identificável e necessária apenas para encaminhar trabalho de forma determinística a um Bug separado. Prosa que mencione um defeito não cria essa ligação automaticamente.

O Bug possui critérios próprios de correção por `implements`. O critério original continua com seu responsável anterior. Um Scenario pode cobrir o critério original e o da correção. Um Bug ativo com `corrects` também pode validar cenários que cubram apenas o critério original; assim não é necessário duplicar cenários só para conseguir registrar resultados.

Uma rota está ativa quando o Bug está em `not_started`, `in_progress` ou `blocked`, não está arquivado e o vínculo `corrects` está ativo. O guia mantém a pendência original, seu `subject_id`, seu `detail_ref` e seu efeito nos percentuais. Acrescenta apenas `correction_ref`, apontando para o Bug. A próxima ação pode chamar `pulse_next` sobre esse Bug. Se houver vários Bugs elegíveis, o primeiro por ID estável é sugerido; a sugestão não cria exclusividade nem duplica contagens.

No guia do Bug, seus percentuais continuam sendo calculados **somente sobre seus próprios critérios e os cenários relacionados a esses critérios**. Os critérios e cenários originais assumidos por `corrects` aparecem como pendências adicionais, deduplicadas por identidade. Isso permite distinguir o progresso da correção de uma obrigação original ainda não resolvida. O Bug não pode concluir enquanto houver alguma dessas pendências, mesmo que seus próprios percentuais sejam 100%.

Exemplo: o Card A está `done`; seu critério C1 precisa de retrabalho e o cenário S1 falhou. O Bug B possui o critério C2 de correção e uma relação `B corrects C1`. B pode reportar implementação de C2 e C1 e os resultados de S1 e do cenário de correção em uma chamada coerente. Os resultados atuais são atualizados, o responsável por C1 continua A, e A não precisa ser reaberto. Ao concluir B, seu trabalho e as obrigações originais assumidas precisam estar resolvidos.

Criar B ou criar a relação não muda C1 para incompleto nem inventa `failed`: o defeito observado ou a mudança material deve ser registrado separadamente. Cancelar, arquivar ou concluir B, ou retirar a relação `corrects`, elimina o encaminhamento para B. Isso não resolve pendências originais por conveniência. Se restar trabalho material e não houver outro corretor elegível, o guia volta a sugerir reabrir o Card original. Se restar somente validação, ela continua reportável no Card `done` da Spec ativa.

Uma correção parcial não suprime trabalho fora de sua ligação: se o Card A também tem um critério C3 incompleto, sem `corrects`, o guia ainda orienta `reopen` para C3, além de apontar B para C1. Histórico de implementação, validação e conclusão não é sobrescrito por esses encaminhamentos.

## 9. Algoritmo e paginação

1. Resolver o projeto e o alvo; ler uma visão consistente de seu escopo e revisões.
2. Se a população completa não puder ser obtida, retornar `unknown`, sem transformar ausência de dados em contadores zero.
3. Construir conjuntos de IDs ativos conforme as regras de Card ou Spec.
4. Contar implementação e resultados atuais de validação, usando IDs distintos.
5. Detectar pendências de estrutura, dependências, implementação e validação em todo o escopo. Em um Bug, acrescentar as obrigações originais assumidas por `corrects`, sem alterar seus denominadores.
6. Associar rotas corretivas explícitas elegíveis. Derivar o estado do guia, contar pendências distintas e escolher até três ações globais, respeitando o estágio legal e sem exigir reabertura para validação pura.
7. Ordenar os diagnósticos de maneira determinística e só então paginar, com até dez itens por página.
8. Produzir cursor para a próxima página e referências para obter detalhes, respeitando o orçamento da resposta.

`pending_count` representa o total de diagnósticos do alvo, não a quantidade da página nem o denominador de uma métrica. O mesmo critério pode gerar uma pendência de implementação e outra de cenário ausente. Todas as páginas repetem os contadores globais e o estado global. Uma página vazia não implica conclusão.

O cursor opaco associa projeto, alvo, revisão do escopo, limite e posição. Se o escopo mudar entre leituras, retorna `cursor_expired` e o agente reinicia a consulta. Isso evita misturar páginas de versões diferentes. Não é um snapshot de autorização nem um novo fluxo de aprovação.

O orçamento proposto é de 8.192 bytes UTF-8 por resposta compacta do guia. `maxItems` e `maxLength` de JSON Schema não garantem sozinhos esse teto: caracteres multibyte e referências longas também ocupam bytes. O renderer deve reduzir o número de itens e ações e usar resumos gerados mais curtos para caber, preservando métricas, estado e total global. Itens que não couberem continuam alcançáveis pelo cursor. Não se truncam listas silenciosamente.

## 10. Verificação existente e aceites ainda necessários

`reference/progress.py` é uma especificação executável pura com estado em memória, e não o servidor do Pulse Lite. `tests/test_progress_reference.py` contém 63 casos focados, todos aprovados no resultado registrado em `tests/progress-reference-results.json`. Eles preservam as verificações anteriores de fórmulas, deduplicação, desconhecimento, invalidação, atomicidade, idempotência e paginação e acrescentam correções por Bug, escopo adicional, validação em Card `done` e estágio da Spec. Os exemplos em `design/guide-examples/` validam contra o JSON Schema e respeitam o orçamento proposto de bytes em seus tamanhos atuais.

`reference/lifecycle.py` aplica os predicados de `lifecycle.json` sem verificar autoria ou papéis. Seus 24 casos em `tests/test_lifecycle_reference.py` passaram e estão registrados em `tests/lifecycle-reference-results.json`: transições de avaliação/revisão, congelamento material, caminhos legais de conclusão, correção por Bug e resposta pelo próprio autor. O guia passado à função pura de conclusão representa um cálculo interno do servidor; não é um input de prova que o agente envia ao produto.

Essa verificação não executa SQL, MCP, autenticação de transporte, monitoramento de arquivos, testes do projeto do usuário ou modelos locais. O estado interno dos fixtures não substitui os schemas de domínio. `add_fixture_item` demonstra efeitos focados de criação; não é um CRUD público. A referência modela a dependência de conclusão dos Cards da Spec e os predicados de lifecycle; não implementa o grafo completo `depends_on`, detecção de ciclos, persistência de transições ou todas as regras de retirada/restauração. Também permanecem para a implementação a transação real, resolução integral de IDs, propagação de revisões de todas as transições, campos automáticos de infraestrutura e paginação adaptativa por bytes no pior caso.

Para repetir apenas a verificação deste recorte, execute a partir da raiz do pacote:

```bash
python reference/build_semantics.py
python tests/test_progress_reference.py
python tests/test_lifecycle_reference.py
```

Os aceites do produto completo e a avaliação com modelos locais são definidos separadamente no plano de construção. Nenhum ganho de velocidade, redução de custo de inferência ou confiabilidade de um modelo local foi medido por essa referência.
