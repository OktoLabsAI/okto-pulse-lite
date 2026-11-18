# Verificação do Okto Pulse Lite

A comparação visual rodou com o Pulse Community 0.4.3 e o Lite em instalações temporárias independentes. Em viewport de 1440 × 900 foram comparadas a navegação, a barra lateral, Ideations, Specs e as colunas de Tasks. As diferenças observadas estão concentradas nas etapas e nos tipos retirados ou alterados pelo R3. O bundle usa o logotipo, a folha de estilos e os componentes de navegação e paginação do upstream.

## Comandos

- `uv run pytest -q tests pulse-lite-codex-plan/tests` executa os testes de serviço e os de referência do plano.
- `npm --prefix frontend run build` valida os tipos e prepara o frontend do pacote.
- `npm --prefix frontend run test:e2e` executa os fluxos de navegador com um servidor real e uma home temporária.
- `uv build --out-dir dist/pulse-reference-r3` compila a distribuição Lite.

## Escopo do aceite

O [registro por ID](acceptance-results.json) segue a matriz R3 e indica o nível de verificação de cada caso. Os testes de referência exercitam as regras puras. Os testes de integração exercitam o serviço, o SQLite e o transporte MCP. Os testes de navegador cobrem criação, autoria, transição, arraste no Kanban, progresso, tema e os três tipos de preview. O teste de previews bloqueia requisições externas.

A comparação visual cobre as telas abertas nas duas instalações. A verificação funcional cobre o fluxo testado no navegador. A matriz conserva como pendentes os demais casos e o benchmark de inferência local.

O wheel foi instalado em um ambiente Python limpo, fora do checkout, com `uv pip install --offline` e o cache local de dependências. O processo instalado iniciou com uma home nova e serviu o HTML e o JavaScript empacotados. O pacote contém os módulos da aplicação e do core, a migração, 19 ferramentas e oito recursos operacionais.
