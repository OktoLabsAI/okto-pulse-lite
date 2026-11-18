# Okto Pulse Lite

Edição local do Okto Pulse 0.4.3, derivada do frontend Community com os contratos simplificados do plano R3. Boards, Ideations, Refinements, Specs e Tasks usam o layout, os estilos, os componentes e os fluxos de interação do Pulse. O Lite mantém o Kanban, a edição nos modais, os filtros, a busca, a paginação, os atalhos e o tema. As etapas e os controles de execução usam o ciclo do R3.

## Iniciar

Com Python 3.11 ou superior e `uv`:

```powershell
uv sync --locked
uv run pulse-lite serve
```

Abra [Okto Pulse Lite](http://127.0.0.1:8110). A primeira execução cria a instalação e abre o mesmo servidor para a interface e o MCP. Crie o primeiro board pela barra lateral.

```powershell
uv run pulse-lite serve --home D:\Dados\PulseLite
uv run pulse-lite status --home D:\Dados\PulseLite
uv run pulse-lite mcp-config --home D:\Dados\PulseLite
```

A home padrão é `~/.pulse-lite`. A variável `PULSE_LITE_HOME` define um padrão alternativo e `--home` tem precedência. O comando `mcp-config` imprime o endpoint e a credencial da conexão local. Use `backup` para uma cópia SQLite e `export` para uma exportação JSON do estado atual.

## Build e verificação

```powershell
npm --prefix frontend ci
npm --prefix frontend run build
uv run pytest tests pulse-lite-codex-plan/tests
npx --prefix frontend playwright install chromium
npm --prefix frontend run test:e2e
uv build
```

O build empacota a interface no wheel Python. O servidor também usa esse bundle diretamente no checkout. O projeto requer Node apenas para alterar o frontend ou rodar a suíte de navegador. A interface usa as fontes Satoshi e General Sans pelo Fontshare, como o Pulse Community. Em uso offline, o navegador usa as famílias locais disponíveis e as fontes do sistema.

O [plano R3](pulse-lite-codex-plan/PLAN.md) define o recorte. O [registro de origem](docs/upstream-ui.json) identifica os commits e os arquivos de frontend extraídos. As verificações conhecidas estão no [registro de aceite](docs/validation.md).
