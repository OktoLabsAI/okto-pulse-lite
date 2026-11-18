# Pulse Lite — monorepo e projeto único

**Revisão do plano: R3. Contratos operacionais: `2.0-plan`, preservados.**

Esta organização é uma decisão explícita do usuário: o Lite terá um monorepo,
com o core em **`src/core`**, integrado ao próprio aplicativo. O Core não terá
outro projeto, pacote de distribuição, instalação, versão ou release. A divisão
Core/Community do upstream serve apenas para identificar as fontes de extração.

## 1. Unidade de construção e distribuição

| Item | Definição |
|---|---|
| Repositório | `okto-pulse-lite` |
| Projeto Python | Um único `pyproject.toml`, na raiz. |
| Distribuição instalável | Uma única distribuição `okto-pulse-lite`. |
| Comando | `pulse-lite`, entrypoint `pulse_lite.cli:main`. |
| Pacotes internos de importação | `core` e `pulse_lite`, ambos incluídos no mesmo artefato Python. |
| Versão e release | Uma versão do produto e um fluxo de release. |
| Runtime normal | Um processo local com UI, API e MCP, um banco SQLite e uma home. |
| Frontend | Fontes e build no mesmo repositório; assets incluídos na distribuição do aplicativo. |

Um diretório Python com `__init__.py` é a organização interna dos imports. Não
criar um segundo `pyproject.toml`, instalação editável, dependência local por
path, wheel ou publicação para tornar `core` importável. O projeto raiz inclui
os dois pacotes internos e seus dados. `core` não aparece como dependência de
`pulse_lite` no instalador: ambos pertencem à mesma distribuição.

O `frontend/package.json` descreve somente o build privado de React/TypeScript.
Ele não cria um produto Community, um SDK frontend ou um servidor obrigatório
adicional. O desenvolvimento pode usar o servidor de desenvolvimento do frontend;
a instalação normal executa o frontend compilado pelo processo `pulse-lite serve`.

## 2. Organização normativa

| Caminho | Responsabilidade |
|---|---|
| `pyproject.toml` | Metadados, dependências, entrypoint e build do único projeto Python. |
| `src/core/domain/` | Entidades, estados, lifecycle, invariantes e cálculos puros. |
| `src/core/application/` | Autoria, leituras, relações, mensagens, progresso, pendências, correções, retirada e conhecimento. |
| `src/core/storage/` | SQLite, repositórios, transações, revisões afetadas, replay, histórico e FTS5. |
| `src/core/storage/migrations/` | Migrations versionadas do banco Lite, distribuídas junto com o aplicativo. |
| `src/core/contracts/` | Tipos e validação de entradas, saídas e entidades. |
| `src/core/contracts/schemas/` | Schemas normativos necessários no runtime. |
| `src/pulse_lite/cli.py` e `cli_admin.py` | Interface única de comandos e apresentação das funções administrativas. |
| `src/pulse_lite/config.py` | Resolução da home e configuração local. |
| `src/pulse_lite/startup.py` | Lock da home, orquestração de inicialização e início do listener. |
| `src/pulse_lite/composition.py` | Composição explícita dos serviços e transportes. |
| `src/pulse_lite/transport/` | Adaptadores HTTP/MCP e serialização limitada. |
| `src/pulse_lite/resources/` | Os oito documentos operacionais e seu manifesto. |
| `src/pulse_lite/web/` | Assets compilados da UI, incluídos no mesmo artefato instalável. |
| `frontend/` | Código React/TypeScript e ferramentas privadas de build. |
| `tests/` | Testes do mesmo produto, organizados por unidade, integração, transporte, UI e instalação. |
| `docs/` | Instalação, arquitetura, proveniência e resultados. |

Os paths são do produto a construir. As pastas `contracts/`, `resources/`,
`reference/` e `design/` deste ZIP continuam sendo o material de especificação.
Ao implementar, portar os contratos para `src/core/contracts/schemas` e os
protocolos para `src/pulse_lite/resources`, preservando seu conteúdo e interfaces.
Se forem mantidas cópias para documentação ou geração de tipos, produzi-las por
build a partir da fonte canônica. Não manter dois conjuntos editados manualmente.

`pulse_next`, `pulse_report_progress`, contagens, invalidação e roteamento
`corrects` pertencem ao core. MCP e HTTP usam esses mesmos serviços. CLI e UI
não reproduzem as regras por conta própria.

## 3. Dependências internas simples

| Módulo | Dependências internas esperadas |
|---|---|
| `core.domain` | Independente dos transportes, frontend e startup do banco. |
| `core.contracts` | Domínio e validação dos contratos. |
| `core.storage` | Domínio/contratos e persistência local. |
| `core.application` | Domínio, contratos e persistência do core. |
| `pulse_lite.composition` | Instancia e conecta core e adaptadores no mesmo processo. |
| `pulse_lite.transport` | Chama os serviços do core; trata protocolo, conexão e serialização. |
| `pulse_lite.startup` | Usa config e inicialização de armazenamento, sem redefinir regras de negócio. |
| Frontend | Usa a API HTTP local e os tipos gerados. |

O core não importa `pulse_lite`, frontend nem o runtime completo de Core ou
Community. A composição fica na aplicação. Essa direção evita dependências
circulares sem introduzir um framework de injeção, carregador de plugins ou
interface de rede entre pastas. Repositórios concretos e funções simples bastam
onde forem adequados ao primeiro backend SQLite.

O token/identidade local continua sendo conexão e atribuição, sem RBAC ou perfis.
A mudança de pasta não cria novas permissões, ferramentas, resources ou serviços.

## 4. Reaproveitamento das fontes

Preservar commits, paths e URLs dos dois upstreams em `design/reuse-map.json`.
Esses nomes indicam origem do código e não unidades de instalação do Lite.
Extrair apenas os componentes aprovados; ajustar seus imports para os módulos
internos. Não declarar dependência de `okto-pulse-core`, instalar Community,
criar submódulos Git obrigatórios ou importar seu servidor completo.

Os caminhos anteriormente previstos como `src/pulse_lite/domain`,
`src/pulse_lite/application` e `src/pulse_lite/storage` passam a `src/core`.
Os caminhos de CLI, configuração, startup, composição, transportes e protocolos
operacionais continuam na pasta interna da aplicação.

## 5. Build, instalação e verificações reais

P0 estabelece o único projeto e os imports internos. P1 coloca o domínio,
armazenamento e migrations no core. P2/P3 implementam os serviços e regras ali.
P4/P5 conectam transportes e UI. P7 fecha o empacotamento dos assets, schemas,
migrations e resources no mesmo artefato.

A validação de empacotamento precisa instalar a distribuição construída em um
ambiente limpo, a partir de um diretório fora do checkout, e conferir:

1. `core` e `pulse_lite` são importados de arquivos da mesma distribuição
   `okto-pulse-lite`, sem confusão com outro pacote chamado `core`.
2. A instalação não precisa de um segundo projeto local, wheel de core,
   repositório upstream, ajuste de `PYTHONPATH` ou instalação editável separada.
3. Schemas, migrations, os oito resources e assets da UI estão presentes no
   artefato e são acessíveis no runtime instalado.
4. `pulse-lite serve --home <home-nova>` inicializa e serve UI/API/MCP com o
   mesmo processo, sem exigir um segundo servidor Core/Community.
5. O frontend normal funciona pelos assets distribuídos, sem Node no runtime.

Os aceites `MONOREPO-01` a `MONOREPO-05` estão ligados a tarefas do backlog.
Sua presença neste plano não significa que a distribuição já foi construída.

## 6. Compatibilidade com o plano consolidado

Todos os comportamentos da revisão R2 são preservados: 19 ferramentas, oito
resources, lifecycle com evaluate/revise, report simples, percentuais separados,
correção por corrects, inclusão de trabalho em Spec in_progress e serve com
inicialização automática. Os contratos e URIs continuam em `2.0-plan`.

R3 identifica a revisão de construção que incorpora o monorepo/projeto único.
Não é uma mudança de versão de produto implementado nem uma nova versão do
protocolo MCP.
