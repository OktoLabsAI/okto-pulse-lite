# Consolidação R3 — core interno no monorepo

R3 incorpora a decisão explícita do usuário de manter um único projeto Pulse
Lite no monorepo, com o core em `src/core`. O plano completo preserva todas as
decisões funcionais anteriores e os contratos `2.0-plan`.

- Um único `pyproject.toml`, distribuição Python, comando e release do produto.
- `src/core`: domínio, aplicação, armazenamento/migrations e contratos.
- `src/pulse_lite`: CLI, configuração, startup, composição, transportes,
  resources operacionais e assets locais.
- O frontend faz parte da mesma aplicação; seu package.json privado é build.
- Não há lib Core separada, aplicação Community separada ou instalação interna
  por dependência de path, wheel adicional ou submódulo Git.
- Backlog e mapa de reaproveitamento apontam para os novos destinos.
- Cinco aceites específicos de organização/empacotamento foram incorporados às
  tarefas existentes: 33 tarefas e 98 casos de aceite no total.
- Os 43 schemas e os oito resources operacionais permanecem com o conteúdo
  da revisão R2; nenhuma mudança de ferramenta ou formato público foi criada.

O contrato detalhado está em `REPOSITORY_LAYOUT.md` e `repository-layout.json`.
As fontes upstream continuam identificadas pelos nomes e commits originais,
somente como proveniência. A revisão R2 permanece histórica.
