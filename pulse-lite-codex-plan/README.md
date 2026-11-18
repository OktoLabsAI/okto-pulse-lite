# Pulse Lite — plano consolidado R3 · contratos 2.0-plan

Plano compilado em **18/11/2026**, em português, para construir um fork local do Pulse auditado na base **0.4.3**. A entrega contém especificação, schemas e referência de comportamento; não contém um produto Lite instalado nem resultados de inferência de modelos locais.

## Comece por aqui

1. Abra `pulse-lite-construction-plan.html` para ler o plano e consultar os schemas no próprio relatório.
2. Leia `IMPLEMENTATION_HANDOFF.md` para iniciar uma implementação separada do upstream.
3. Use `PLAN.md`, `design/decisions.json`, `design/lifecycle.json` e `design/progress-rules.json` como regras normativas.
4. Implemente por ordem de dependência em `implementation/phases.json` e as 33 tarefas de `implementation/tasks.json`; a primeira fatia funcional prioritária é progresso + pendências.

As decisões mais recentes prevalecem: **19 ferramentas, oito resources, `pulse_next` indispensável, percentuais separados calculados pelo servidor, nenhum gate humano ou de segregação de autoria, nenhum perfil de permissão, nenhum recibo formal, `serve` com auto-init, etapa `evaluate` e evolução de Spec em andamento**.

## Monorepo e projeto único

O core fica em **`src/core`**, com domínio, aplicação, armazenamento/migrations
e contratos. `src/pulse_lite` contém a entrada e os adaptadores locais.
Ambos são módulos internos da **mesma distribuição Python**, definida por
um único `pyproject.toml` na raiz. Não criar lib Core, projeto Community,
instalação por path ou release independente. O frontend privado é compilado
e incluído no mesmo produto. O contrato completo está em
`design/REPOSITORY_LAYOUT.md` e `design/repository-layout.json`.

R3 atualiza a organização de construção; os contratos MCP e os oito resources
continuam em `2.0-plan`, com o conteúdo já verificado em R2.

## Conteúdo

| Caminho | Conteúdo |
|---|---|
| `PLAN.md` / relatório HTML | Plano completo, escolhas, comportamento, construção, aceites e limites. |
| `contracts/README.md` | Invariantes, defaults, leituras, erros e aplicação dos schemas. |
| `contracts/inputs/` | 19 schemas de entrada. |
| `contracts/domain/` e `domain.schema.json` | 13 entidades e união tipada. |
| `contracts/outputs/` | Seis famílias completas de resposta. |
| `contracts/registry.json` / `tools.json` | Mapeamento dos contratos e catálogo MCP proposto. |
| `contracts/examples/` | Exemplos mínimos/completos e variantes de resposta. |
| `resources/` | Oito protocolos operacionais, manifesto, hashes e validação. |
| `design/` | Decisões R3, layout de projeto único, ciclo de vida, progresso, startup/CLI, fontes e mapa de reuso. |
| `reference/` | Cálculo puro de progresso/guia e gerador de suas regras. |
| `tests/` | Testes da referência e matriz de aceite do produto a construir. |
| `implementation/phases.json` / `tasks.json` | Nove fases, 33 tarefas com dependências e mapeamento dos 98 aceites. |
| `evaluation/` | Protocolo de benchmark e medições de contexto de referência. |
| `scripts/` | Geração/verificação dos contratos e do relatório. |
| `verification.json` | Verificação cruzada dos artefatos deste pacote. |
| `MANIFEST.sha256` | Integridade dos arquivos distribuídos, exceto o próprio manifesto. |

## Verificação reproduzível

Python 3.11+ é suficiente. A verificação de schemas requer `jsonschema`; a geração do HTML requer `Markdown`; a medida opcional de tokens usa `tiktoken` com a codificação `cl100k_base`. As versões usadas estão em `requirements-plan.txt`. Essas dependências são do pacote de planejamento, não o lock de dependências do futuro produto.

```sh
python -m pip install -r requirements-plan.txt
python tests/test_progress_reference.py
python tests/test_lifecycle_reference.py
python scripts/validate_contracts.py
python resources/validate_resources.py
python resources/validate_startup.py
python scripts/validate_package.py
```

Para regenerar os contratos e os resources a partir dos geradores incluídos:

```sh
python reference/build_semantics.py
python tests/test_progress_reference.py
python tests/test_lifecycle_reference.py
python scripts/build_contracts.py
python scripts/validate_contracts.py
python resources/build_manifest.py
python resources/validate_resources.py
python resources/validate_startup.py
python scripts/measure_context.py
python scripts/validate_package.py
python scripts/build_plan.py
python scripts/validate_html.py
python scripts/package_plan.py
```

A primeira carga de `cl100k_base` pode precisar baixar a tabela do tokenizer; use um cache previamente provisionado quando estiver sem rede. O gerador de resources admite ausência do tokenizer e preserva medidas de bytes; `measure_context.py` exige o tokenizer para reproduzir a medida publicada. Nenhum comando executa um modelo local.

Os validadores atualizam seus próprios relatórios. `build_plan.py` atualiza somente os blocos marcados em `PLAN.md` e reconstrói o HTML. `package_plan.py` regenera o manifesto de integridade e o ZIP no diretório acima do pacote. Depois de modificar arquivos, regenere antes de redistribuir; o SHA do pacote anterior deixa de descrever a nova versão.

## O que a verificação prova

Ela demonstra consistência dos documentos JSON Schema, aceitação/rejeição de fixtures, interoperabilidade do guia, fórmulas e regras focadas de progresso, nomes de ferramentas, integridade dos resources e coerência entre fases/aceites. A verificação cruzada também confere os exemplos JSON do plano, o DAG das 33 tarefas, o mapeamento dos 98 aceites e os fixtures da configuração CLI. `validate_html.py` confere links internos e igualdade dos 43 schemas embutidos com seus arquivos de origem; não é teste visual em navegador.

Ela **não demonstra** uma implementação de SQLite, concorrência real entre processos, transporte MCP, frontend instalado, observação de Git, execução de comandos, identidade de produção, segurança completa ou ganho de qualidade/latência num modelo quantizado. Os critérios correspondentes aparecem explicitamente nas fases e na matriz de aceite.

## Origem e precedência

O plano usa os commits fixados em `design/provenance.json` e os paths de evidência em `design/reuse-map.json`. O plano 1.0-plan e o pacote anterior de viabilidade são históricos: propostas de 20 ferramentas, recibos, review e ativação humana de regras foram substituídas pelas últimas decisões desta conversa. R2 também substituiu o ciclo sem evaluate e a exigência de init separado. R3 preserva esses comportamentos e acrescenta a decisão obrigatória de monorepo/projeto único com core interno em src/core.

O código de referência deste ZIP é auxiliar de especificação. Não importe automaticamente os servidores completos do Pulse para implementar o Lite. Não migre nem modifique o banco original durante a construção inicial.
