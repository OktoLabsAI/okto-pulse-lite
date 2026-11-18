# Inicialização e home do Pulse Lite

Versão: 2.0-plan. Contrato de implementação para o Codex; nenhum servidor foi iniciado nesta análise. Este documento não é um nono resource MCP.

## Decisão de uso

`pulse-lite serve` resolve a home, verifica a instalação, inicializa o que estiver ausente e válido para criação, aplica migrações Lite suportadas e inicia o serviço. O usuário não precisa executar `init` primeiro. `pulse-lite init` continua disponível para preparar a mesma instalação sem iniciar o servidor. Ambos chamam a mesma função de aplicação `ensure_initialized`; `serve` não invoca outro processo de CLI.

O serviço mantém a proposta do plano: um processo, UI em `/`, API em `/api/v1` e MCP Streamable HTTP em `/mcp`, com porta padrão 8110. A configuração do cliente MCP ou harness permanece manual. Inicialização não escreve arquivos de configuração desses clientes, não exporta perfis de agentes e não inicia ferramentas de terceiros.

## O que existe no CLI auditado

A inspeção foi somente de código, no Community commit `d2bfa4d235dfc4e522fcb94588fe9640c2795cad`. Não foram executados `init` ou `serve` do produto original.

| Constatação no upstream | Fonte fixada |
|---|---|
| `init` prepara o diretório, inicializa banco/seed e também compõe recursos de grafo. Ao fim orienta chamar `serve`. | [cli.py, 619–816](https://github.com/OktoLabsAI/okto-pulse/blob/d2bfa4d235dfc4e522fcb94588fe9640c2795cad/src/okto_pulse/community/cli.py#L619-L816) |
| `serve` chama um preflight e encerra se a home **default** ainda não tem `data/pulse.db`. Essa condição não recusa toda home explicitamente selecionada. | [cli.py, 939–966](https://github.com/OktoLabsAI/okto-pulse/blob/d2bfa4d235dfc4e522fcb94588fe9640c2795cad/src/okto_pulse/community/cli.py#L939-L966); [data_home.py, 15–23](https://github.com/OktoLabsAI/okto-pulse/blob/d2bfa4d235dfc4e522fcb94588fe9640c2795cad/src/okto_pulse/community/data_home.py#L15-L23) |
| Os parsers inspecionados não oferecem `--home` nem `--data-dir` em `init`/`serve`. `init` tem opções de exportação de agentes/credencial; `serve` tem portas separadas de API/MCP. | [cli.py, 1312–1354](https://github.com/OktoLabsAI/okto-pulse/blob/d2bfa4d235dfc4e522fcb94588fe9640c2795cad/src/okto_pulse/community/cli.py#L1312-L1354) |
| A seleção atual é argumento explícito do objeto de settings, `DATA_DIR` do ambiente, `DATA_DIR` de `.env` e, por último, `~/.okto-pulse`. Argumento do objeto de settings não é uma flag CLI disponível. | [config.py, 142–185](https://github.com/OktoLabsAI/okto-pulse/blob/d2bfa4d235dfc4e522fcb94588fe9640c2795cad/src/okto_pulse/community/config.py#L142-L185) |
| A home é expandida/resolvida; o banco padrão é `data/pulse.db` dentro dela. | [config.py, 249–259](https://github.com/OktoLabsAI/okto-pulse/blob/d2bfa4d235dfc4e522fcb94588fe9640c2795cad/src/okto_pulse/community/config.py#L249-L259) |

O Lite altera deliberadamente esse fluxo: inicialização automática pela chamada `serve`, namespace próprio e nenhuma composição obrigatória de grafo ou exportação de agentes. A existência de uma flag de home no Lite será uma capacidade nova, não uma descrição do CLI atual.

## Seleção da home

A precedência é **`--home`/`--data-dir` → `PULSE_LITE_HOME` → `~/.pulse-lite`**. `--data-dir` é alias de `--home`, não seleciona um segundo diretório. A configuração local não pode redirecionar a própria home. O Lite não lê `DATA_DIR`, `OKTO_PULSE_*` ou `.env` para essa seleção.

São suportadas ambas as posições da opção comum:

```sh
pulse-lite serve
pulse-lite --home /caminho/pulse-lite serve
pulse-lite serve --home /caminho/pulse-lite
pulse-lite init --home /caminho/pulse-lite
pulse-lite serve --data-dir /caminho/pulse-lite
```

Todos os seletores explícitos são coletados antes de efeitos persistentes. Se dois valores explícitos resolverem à mesma home, são equivalentes; se divergirem, a CLI retorna erro de argumento, sem escolher silenciosamente o último. Uma flag explícita prevalece sobre a variável de ambiente mesmo quando esta aponta para outro local.

Uma flag vazia ou composta só de espaços é inválida. Ambiente ausente ou vazio equivale a não definido. Expande-se `~`; um caminho relativo é relativo ao diretório de trabalho da chamada. A resolução produz um caminho absoluto canônico, inclusive para unificar aliases por symlink, sem executar shell nem expandir outras variáveis presentes no texto. O processo exibe a home resolvida e sua origem. Um caminho explícito inválido não causa fallback para a default.

## Arquivos e configuração

| Local relativo à home | Papel |
|---|---|
| `config.json` | Marcador `product=pulse-lite`, versão do formato e host/porta locais. |
| `data/pulse-lite.sqlite3` | Banco exclusivamente Lite, com metadados internos de produto/schema e metadados privados de identidade/token da conexão local. |
| `run/instance.lock` | Bloqueio local de processo; não é um lock de tarefa do agente. |
| `backups/` | Destino de backups distintos antes de uma migração suportada. |

O formato de `config.json` está em `cli-config.schema.json`. Os exemplos normativos estão em `startup.json`. O arquivo não contém perfis, papéis, lista de agentes nem configuração de cliente MCP. A identidade de conexão/atribuição é responsabilidade do transporte, sem criar roles de autor, avaliador ou executor.

Os metadados privados de instalação no próprio SQLite persistem a identidade e o token da conexão local. Eles ficam fora dos DTOs de domínio, inputs do modelo e respostas normais das ferramentas. Na criação de um banco novo, identidade e token são gerados uma única vez, na mesma transação dos metadados de instalação; o padrão pode ser uma única conexão local, sem papéis. `init` e `serve` reutilizam esses valores. Recriar somente um `config.json` ausente não gera nova identidade nem rotaciona o token.

`serve --port N` substitui a porta somente naquela execução; a precedência da porta é flag, `config.json`, padrão 8110. Inicialização cria a configuração padrão apenas quando ela não existe. Uma configuração válida existente é preservada. Configuração inválida ou com versão não suportada produz erro com o caminho; não é substituída por defaults.

## Caminho único de inicialização

1. Resolver seletores e validar argumentos antes de criar arquivos. Preparar somente a home escolhida e os subdiretórios próprios necessários; não procurar instalações em outros locais.
2. Adquirir o bloqueio exclusivo da home resolvida. `init` mantém esse bloqueio até terminar; `serve` o mantém também enquanto o servidor estiver ativo.
3. Inspecionar configuração e banco. Um banco presente só é aceito se se identificar como Pulse Lite. A presença de um banco legado como `data/pulse.db` ou de um banco desconhecido no destino Lite é conflito, sem tentativa de conversão, troca de nome ou abertura para escrita.
4. Se não houver banco Lite, criar um arquivo temporário próprio no mesmo filesystem, aplicar schema e metadados em transação, fechar o banco e garantir um arquivo autossuficiente antes de publicar no destino sem substituir arquivo existente. Não mover apenas o arquivo principal enquanto dados necessários ainda estiverem em WAL; usar journal adequado à criação ou checkpoint/fechamento confirmado. Se o destino aparecer durante a operação, revalidar ou falhar; não sobrescrever. Publicar a configuração ausente também de forma atômica e sem substituição.
5. Se o banco for Lite e estiver numa versão suportada anterior, fazer backup distinto e aplicar a cadeia versionada de migrações em transação. Um banco de versão futura, caminho de migração desconhecido ou integridade inválida interrompe a partida. Não iniciar o listener antes de concluir esse passo.
6. Verificar o estado resultante. `init` informa a home e conclui; `serve` abre o listener e só anuncia o serviço pronto depois do bind bem-sucedido.

Não há criação de projeto, Spec, Card, perguntas ou perfis de agente no seed. A instalação cria apenas estruturas e metadados técnicos indispensáveis. Repetir `init` ou reiniciar `serve` não recria banco, não duplica dados e não reseta configuração. Uma instalação válida na versão atual não precisa de migração nem de novo backup.

## Falhas, concorrência e interrupção

O bloqueio é de sistema operacional, por home canônica. PID no arquivo serve apenas para diagnóstico; a existência do arquivo sozinha não prova que um processo está ativo. Dois processos concorrentes não podem inicializar ou migrar o mesmo banco. A espera é limitada; um segundo `serve`, ou um `init` enquanto há servidor ativo, retorna um erro claro sem encerrar o primeiro processo. Ao repetir dois `init` sem servidor, o segundo pode verificar o estado já preparado e terminar sem alterações.

Na criação, use permissões privadas para diretórios e arquivos novos quando a plataforma as suporta. Preserve permissões de diretórios existentes; falta de permissão ou disco cheio produz erro explícito. Não usar elevação automática, ampliar permissões ou escolher outra home para esconder o erro.

Uma migração falha faz rollback, preserva o backup e não inicia o serviço. A migração é uma alteração versionada de um banco Lite reconhecido; nunca uma substituição por banco vazio. Backup usa a API SQLite apropriada, não uma cópia isolada que ignore WAL. Não substituir um backup anterior e não executar limpeza automática de dados do usuário.

Uma interrupção fecha conexões e libera o bloqueio. Transações incompletas sofrem rollback. Temporários próprios não publicados não são instalação válida; a próxima tentativa pode reconstruir o componente ainda ausente sem apagar arquivos desconhecidos. Se banco Lite válido já foi publicado mas a configuração ainda não, a próxima tentativa cria apenas a configuração ausente. Se a configuração já existe e o banco falta, cria apenas o banco, desde que a configuração se identifique como Lite e nenhum conflito legado exista.

Porta ocupada produz erro sem selecionar outra porta silenciosamente. Se a inicialização já terminou, os arquivos válidos permanecem para a próxima chamada. Em nenhuma falha de startup a CLI reescreve configuração de harness/cliente para tentar compensar o erro.

## Aceites de implementação

`startup.json` registra os casos: `serve` em home vazia, `init` opcional, repetição idempotente, precedência e aliases, caminhos relativos, concorrência, falha de permissão, banco legado/desconhecido, migração conhecida/futura/falha, interrupção parcial e bind ocupado. Esses casos devem ser executados em diretórios temporários contra a implementação real. Nesta entrega, apenas o contrato estático e os exemplos de configuração são validados.
