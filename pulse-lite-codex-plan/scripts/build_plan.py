"""Render the complete offline Portuguese handoff, including all schema bodies."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def number(value):
    return f"{value:,}".replace(",", ".")


def replace_block(text, name, body):
    pattern = rf"<!-- {name}_START -->.*?<!-- {name}_END -->"
    value, count = re.subn(pattern, lambda match: f"<!-- {name}_START -->\n{body}\n<!-- {name}_END -->", text, flags=re.S)
    assert count == 1, name
    return value


def code(value):
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False, indent=2)
    return '<pre><code class="language-json">' + html.escape(value) + '</code></pre>'


def schema_group(title, folder, prefix):
    pieces = [f"<h3>{html.escape(title)}</h3>"]
    for path in sorted((ROOT / folder).glob("*.schema.json")):
        name = path.name.removesuffix(".schema.json")
        schema = json.loads(path.read_text(encoding="utf-8"))
        schema_id = f"schema-{prefix}{name}"
        count = len(schema.get("properties", {}))
        required = schema.get("required", [])
        metadata = f"{folder}/{path.name}"
        if count:
            metadata += f" · {count} propriedades · {len(required)} obrigatórias"
        pieces.append(f'<details class="schema" id="{html.escape(schema_id)}" data-name="{html.escape(name.lower())}"><summary><span>{html.escape(name)}</span><small>{html.escape(metadata)}</small></summary>{code(schema)}</details>')
    return "\n".join(pieces)


def main():
    metrics = read("evaluation/context-measurements.json")
    verification = read("verification.json")
    assert verification["status"] == "passed"
    all_catalog = metrics["full_catalog"]
    profile = metrics["optional_execution_subset"]
    resources = metrics["resources_total"]
    execution = metrics["bootstrap_plus_activity"]["execution"]
    activities = metrics["bootstrap_plus_activity"].values()
    minimum = min(x["reference_tokens_cl100k_base"] for x in activities)
    maximum = max(x["reference_tokens_cl100k_base"] for x in metrics["bootstrap_plus_activity"].values())
    metrics_md = f"""### Medição dos arquivos finais deste plano

| Artefato medido | Bytes UTF-8 | Tokens de referência `cl100k_base` |
|---|---:|---:|
| Catálogo completo: nomes, descrições e schemas de entrada das 19 ferramentas | {number(all_catalog['utf8_bytes'])} | **{number(all_catalog['reference_tokens_cl100k_base'])}** |
| Subset opcional de execução com seis ferramentas, se o host filtrar | {number(profile['utf8_bytes'])} | {number(profile['reference_tokens_cl100k_base'])} |
| Corpos dos oito resources, somados | {number(resources['utf8_bytes'])} | {number(resources['reference_tokens_cl100k_base'])} |
| Bootstrap + execução | {number(execution['utf8_bytes'])} | **{number(execution['reference_tokens_cl100k_base'])}** |

Bootstrap mais uma atividade fica entre **{number(minimum)} e {number(maximum)} tokens de referência**. Somar todos os resources mede o acervo, não o carregamento inicial previsto. O subset de seis ferramentas é apenas uma configuração de medição possível; não adiciona ferramentas ao produto nem pressupõe que todo host implemente filtragem dinâmica de ferramentas.

As medidas são reproduzíveis em `evaluation/context-measurements.json` e `scripts/measure_context.py`, usando JSON compacto com chaves ordenadas e `tiktoken {metrics['tiktoken_version']}`. Não incluem wrappers, instruções do host, respostas, contexto do projeto, retries ou o tokenizer do modelo local. Portanto não são medidas de sessão, qualidade ou latência."""
    validation_md = f"""### Verificação realizada nesta entrega

| Verificação | Resultado observado |
|---|---:|
| Schemas de contrato conferidos | {verification['contract_schema_documents']} |
| Casos positivos/negativos de entrada | {verification['input_cases']} aprovados |
| Casos positivos/negativos de saída | {verification['output_cases']} aprovados |
| Exemplos de entidades persistidas | {verification['domain_examples']} básicos + {verification['domain_variants']} variantes R2 aprovados |
| Exemplos do guia compatíveis com os envelopes | {verification['guide_examples']} aprovados |
| Testes das referências de progresso e ciclo de vida | {verification['reference_tests']}/{verification['reference_tests']} aprovados ({verification['progress_reference_tests']} + {verification['lifecycle_reference_tests']}) |
| Fixtures estáticas da configuração CLI | {verification['startup_config_fixtures']} aprovadas; startup real ainda não executado |
| Resources com hash, conteúdo e contrato conferidos | {verification['resources']} |
| Tarefas de implementação com dependências e aceites | {verification['implementation_tasks']} verificadas como backlog, não executadas |
| Organização do monorepo | Um projeto/distribuição, core em `src/core`; cinco aceites específicos mapeados |
| Casos de aceite do futuro produto definidos | {verification['product_acceptance_cases_defined_not_run']} — ainda não executados contra um produto Lite |

Os detalhes estão em `verification.json`, `contracts/validation-independent.json`, `resources/validation.json`, `design/startup-validation.json` e nos relatórios de referência em `tests/`. Na R3, a verificação do layout foi acrescentada; contratos, resources e referências semânticas permanecem idênticos à R2, cujos resultados de testes foram preservados. A especificação de startup detalha {verification['startup_runtime_cases_defined_not_run']} cenários de processo a exercitar, além de seus fixtures de configuração. **A validação cobre o pacote de especificação e a referência semântica; não equivale a um servidor implementado nem a um benchmark de modelos locais.**"""
    plan_path = ROOT / "PLAN.md"
    plan = plan_path.read_text(encoding="utf-8")
    plan = replace_block(plan, "METRICS", metrics_md)
    plan = replace_block(plan, "VALIDATION", validation_md)
    plan_path.write_text(plan, encoding="utf-8")
    renderer = markdown.Markdown(extensions=["tables", "fenced_code", "toc", "sane_lists"], extension_configs={"toc": {"toc_depth": "2-2", "permalink": False}})
    body = renderer.convert(plan)
    body = re.sub(r"^<h1[^>]*>.*?</h1>\s*", "", body, count=1, flags=re.S)
    toc = renderer.toc
    appendix = ['<section id="schema-browser" class="appendix"><p class="eyebrow">Contratos completos</p><h2>Consulta dos schemas</h2>',
                '<p>O relatório contém os corpos integrais dos schemas. No ZIP, cada contrato também existe como arquivo JSON independente. Expanda somente o contrato que precisa consultar.</p>',
                '<div class="schema-controls"><label for="schema-filter">Filtrar por nome</label><input id="schema-filter" type="search" placeholder="Ex.: pulse_next, Scenario, ReadResult"><button type="button" id="collapse-schemas">Recolher todos</button></div>',
                schema_group("19 entradas de ferramenta", "contracts/inputs", ""),
                schema_group("Seis famílias de resposta", "contracts/outputs", "output-"),
                schema_group("13 entidades de domínio", "contracts/domain", "domain-")]
    appendix.append('<details class="schema" data-name="domain union" id="schema-domain-union"><summary><span>União completa do domínio</span><small>contracts/domain.schema.json</small></summary>' + code(read("contracts/domain.schema.json")) + '</details>')
    appendix.append('<details class="schema" data-name="guide body" id="schema-guide-body"><summary><span>Corpo normativo do guia</span><small>design/guide.output.schema.json</small></summary>' + code(read("design/guide.output.schema.json")) + '</details>')
    for name, path in [("Configuração CLI", "design/cli-config.schema.json"), ("Manifesto de resources", "resources/manifest.schema.json"), ("Backlog de implementação", "implementation/tasks.schema.json")]:
        schema_id = "schema-extra-" + Path(path).stem.replace(".", "-")
        appendix.append(f'<details class="schema" data-name="{html.escape(name.lower())}" id="{schema_id}"><summary><span>{html.escape(name)}</span><small>{html.escape(path)}</small></summary>' + code(read(path)) + '</details>')
    appendix.append('</section><section id="guide-examples" class="appendix"><p class="eyebrow">Comportamento verificável</p><h2>Exemplos do guia</h2><p>Corpos de resposta usados para conferir cenários de execução e retomada.</p>')
    for path in sorted((ROOT / "design/guide-examples").glob("*.json")):
        appendix.append(f'<details><summary>{html.escape(path.stem)}</summary>{code(json.loads(path.read_text(encoding="utf-8")))}</details>')
    appendix.append('</section><section id="protocol-bodies" class="appendix"><p class="eyebrow">Documentação por atividade</p><h2>Oito resources operacionais</h2><p>Textos compactos destinados ao agente, em inglês. O plano de implementação e suas explicações permanecem em português.</p>')
    for entry in read("resources/manifest.json")["resources"]:
        content = (ROOT / "resources" / entry["path"]).read_text(encoding="utf-8")
        rendered = markdown.markdown(content, extensions=["tables", "fenced_code"])
        appendix.append(f'<details><summary><span>{html.escape(entry["topic"])}</span><small>{number(entry["utf8_bytes"])} bytes · {entry["reference_tokens_cl100k_base"]} tokens de referência</small></summary><div class="protocol-body">{rendered}</div></details>')
    appendix.append('</section><section id="acceptance" class="appendix"><p class="eyebrow">Para o produto a construir</p><h2>Matriz de aceite</h2><p>Condições a exercitar contra o servidor, a UI e o ambiente real. A definição destes casos não significa que já foram executados.</p><div class="table-wrap"><table><thead><tr><th>Caso</th><th>Fase</th><th>Dado / quando</th><th>Resultado esperado</th></tr></thead><tbody>')
    for case in read("tests/acceptance-matrix.json")["cases"]:
        appendix.append(f'<tr><td><code>{html.escape(case["id"])}</code></td><td>{case["phase"]}</td><td>{html.escape(case["given"])}<br><em>{html.escape(case["when"])}</em></td><td>{html.escape(case["then"])}</td></tr>')
    appendix.append('</tbody></table></div></section>')
    handoff = (ROOT / "IMPLEMENTATION_HANDOFF.md").read_text(encoding="utf-8")
    handoff = re.sub(r"^# .*?\n", "", handoff, count=1)
    appendix.append('<section id="codex-handoff" class="appendix"><p class="eyebrow">Instrução completa</p><h2>Handoff para o Codex</h2>' + markdown.markdown(handoff, extensions=["tables", "fenced_code", "sane_lists"]) + '</section>')
    appendix.append('<section id="implementation-tasks" class="appendix"><p class="eyebrow">Backlog de construção</p><h2>33 tarefas com dependências e aceite</h2><p>Estas unidades de trabalho são a especificação de execução para o Codex. Seu registro neste plano não indica implementação concluída.</p>')
    for task in read("implementation/tasks.json")["tasks"]:
        steps = ''.join(f'<li>{html.escape(step)}</li>' for step in task["implementation"])
        deps = ', '.join(task["depends_on"]) or 'Nenhuma'
        acceptance_ids = ', '.join(task["acceptance_ids"]) or 'Entrega estrutural ou fechamento da fase'
        paths = ', '.join(task["artifacts"])
        appendix.append(f'<details><summary><span>{html.escape(task["id"] + " — " + task["title"])}</span><small>{html.escape(task["phase"] + " · depende de " + deps)}</small></summary><ul>{steps}</ul><p><strong>Artefatos:</strong> {html.escape(paths)}</p><p><strong>Aceites:</strong> {html.escape(acceptance_ids)}</p><p><strong>Conclusão:</strong> {html.escape(task["done_when"])}</p></details>')
    appendix.append('</section><section id="startup-contract" class="appendix"><p class="eyebrow">Entrada única do CLI</p><h2>Contrato completo de startup</h2>')
    startup_body = (ROOT / "design/startup.md").read_text(encoding="utf-8")
    startup_body = re.sub(r"^# .*?\n", "", startup_body, count=1)
    appendix.append(markdown.markdown(startup_body, extensions=["tables", "fenced_code", "sane_lists"]))
    appendix.append('<details><summary>Contrato de startup e casos detalhados em JSON</summary>' + code(read("design/startup.json")) + '</details></section>')
    appendix.append('<section id="repository-layout" class="appendix"><p class="eyebrow">Decisão de arquitetura R3</p><h2>Monorepo com projeto único</h2>')
    layout_body = (ROOT / "design/REPOSITORY_LAYOUT.md").read_text(encoding="utf-8")
    layout_body = re.sub(r"^# .*?\n", "", layout_body, count=1)
    appendix.append(markdown.markdown(layout_body, extensions=["tables", "fenced_code", "sane_lists"]))
    appendix.append('<details><summary>Mapa normativo do repositório em JSON</summary>' + code(read("design/repository-layout.json")) + '</details></section>')
    appendix.append('<section id="reuse-map" class="appendix"><p class="eyebrow">Fontes fixadas por commit</p><h2>Mapa de reaproveitamento</h2>')
    dispositions = {"adapt": "Adaptar", "rewrite": "Reescrever", "exclude": "Excluir", "reuse_pattern": "Reaproveitar padrão", "optional_extension": "Extensão opcional"}
    for component in read("design/reuse-map.json")["components"]:
        source_links = "".join(f'<li><a href="{html.escape(source["url"], quote=True)}">{html.escape(source["repository"] + ": " + source["path"])}</a></li>' for source in component["sources"])
        target_paths = ', '.join(component.get("implementation_targets", [])) or 'Sem componente obrigatório no runtime inicial'
        appendix.append(f'<details><summary><span>{html.escape(component["component"])}</span><small>{dispositions[component["disposition"]]}</small></summary><p><strong>Observado:</strong> {html.escape(component["observed_upstream"])}</p><p><strong>Recorte Lite:</strong> {html.escape(component["lite_change"])}</p><p><strong>Destino no monorepo:</strong> {html.escape(target_paths)}</p><ul class="source-links">{source_links}</ul></details>')
    appendix.append('</section>')
    css = """
    :root{--ink:#17232a;--muted:#52616c;--line:#dce4e8;--paper:#fff;--wash:#f3f6f6;--accent:#0d766d;--deep:#123a39;--gold:#e5bd69}
    *{box-sizing:border-box}html{scroll-behavior:smooth;scroll-padding-top:24px}body{margin:0;background:var(--wash);color:var(--ink);font:16px/1.7 system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
    a{color:var(--accent);text-underline-offset:3px}a:hover{color:#084a44}button,input{font:inherit}code,pre{font-family:ui-monospace,SFMono-Regular,Consolas,monospace}code{font-size:.87em;background:#edf2f3;padding:.12em .33em;border-radius:4px;overflow-wrap:anywhere}
    pre{font-size:13px;line-height:1.6;background:#102b31;color:#ecf3f3;border-radius:12px;padding:21px;overflow:auto;max-height:620px}pre code{font-size:inherit;background:none;padding:0;border-radius:0;overflow-wrap:normal}
    .hero{background:linear-gradient(120deg,#102f31,#16514b);color:#f7fbfb;padding:56px max(28px,calc((100vw - 1320px)/2)) 42px;border-bottom:4px solid var(--gold)}.eyebrow{font-size:12px;font-weight:750;letter-spacing:.16em;text-transform:uppercase;margin:0 0 10px;color:var(--accent)}.hero .eyebrow{color:#b9d8d3}
    .hero h1{font-size:clamp(38px,5vw,64px);line-height:1.08;letter-spacing:-.04em;margin:12px 0 19px;font-weight:760}.hero .subtitle{max-width:800px;font-size:20px;line-height:1.5;color:#deece8}.hero .meta{margin-top:21px;color:#bed4cf;font-size:13px}.hero a{color:#e6f5ef}
    .metrics{display:flex;gap:14px;flex-wrap:wrap;margin-top:30px}.metric{border:1px solid #628a7e;border-radius:12px;padding:15px 22px;min-width:155px;background:#ffffff08}.metric strong{display:block;font-size:28px;line-height:1.2;font-weight:730;color:white}.metric span{display:block;font-size:12px;color:#c5dcd5;margin-top:7px}
    .layout{max-width:1390px;margin:auto;padding:32px 24px 90px;display:grid;grid-template-columns:255px minmax(0,1fr);gap:32px}.sidebar{position:sticky;top:20px;align-self:start;max-height:calc(100vh - 40px);overflow:auto;font-size:12px;line-height:1.55;padding:18px 12px 18px 0}.sidebar h2{font-size:11px;text-transform:uppercase;letter-spacing:.14em;color:var(--muted);margin:0 0 12px}.sidebar ul{list-style:none;margin:0;padding:0}.sidebar li{margin:0 0 7px}.sidebar a{display:block;text-decoration:none;color:#475a62;padding:5px 10px;border-left:2px solid transparent}.sidebar a:hover{border-left-color:var(--accent);color:var(--accent);background:#e9f0ed}.sidebar .appendix-links{border-top:1px solid var(--line);padding-top:14px;margin-top:18px}
    main{min-width:0;background:white;border:1px solid var(--line);border-radius:16px;padding:38px 42px;box-shadow:0 10px 30px #17373904}p{margin:0 0 1.15em}h2{font-size:27px;letter-spacing:-.025em;line-height:1.28;margin:48px 0 18px;padding-top:12px;border-top:1px solid var(--line)}h3{font-size:19px;line-height:1.4;margin:30px 0 12px;letter-spacing:-.01em}h4{font-size:16px;margin:24px 0 12px}main>h2:first-of-type{margin-top:28px}ul,ol{padding-left:24px;margin:12px 0 24px}li{margin:8px 0}strong{font-weight:700}
    table{border-collapse:collapse;width:100%;margin:22px 0 28px;font-size:13px;line-height:1.6;table-layout:auto}th{background:#edf4f2;color:#28423d;font-size:11px;letter-spacing:.03em;text-transform:uppercase;text-align:left;border-bottom:2px solid #b8d1c8;padding:12px 13px}td{padding:13px;border-bottom:1px solid var(--line);vertical-align:top;overflow-wrap:anywhere}td code{font-size:11.5px}tbody tr:nth-child(even){background:#fafcfb}.table-wrap{overflow:auto}
    .appendix{margin-top:54px;border-top:3px solid var(--accent);padding-top:26px}.appendix>h2{border:0;padding:0;margin:0 0 18px}.appendix>.eyebrow{margin-bottom:7px}details{border:1px solid var(--line);border-radius:9px;padding:0 17px;margin:11px 0;background:#fcfdfd}summary{cursor:pointer;padding:15px 0;color:#244c46;font-size:14px;line-height:1.5}summary span{font-weight:650}summary small{display:block;font-size:11px;color:var(--muted);margin-top:4px;overflow-wrap:anywhere}details[open]{background:white;border-color:#86b5a7}details p{font-size:14px}details pre{margin:0 0 17px;font-size:12px}details>ul{font-size:12px}details .protocol-body{font-size:14px}.protocol-body h1{font-size:22px}.schema-controls{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:20px 0;padding:15px;background:#edf4f2;border-radius:10px}.schema-controls label{font-size:12px;font-weight:700}.schema-controls input{min-width:200px;flex:1;padding:8px 12px;border:1px solid #bed3ca;border-radius:6px;font-size:13px}.schema-controls button{border:1px solid #bed3ca;background:white;border-radius:6px;padding:8px 11px;font-size:12px;color:#254b43}.source-links a{overflow-wrap:anywhere}.footer{margin-top:50px;padding-top:20px;border-top:1px solid var(--line);font-size:12px;color:var(--muted)}
    @media(max-width:1050px){.layout{grid-template-columns:210px minmax(0,1fr);gap:20px;padding:20px 15px}main{padding:25px}body{font-size:15px}td,th{padding:10px}}
    @media(max-width:760px){.hero{padding:32px 22px}.hero .subtitle{font-size:17px}.metrics{gap:9px}.metric{min-width:135px;flex:1;padding:12px}.layout{display:block;padding:14px 10px}.sidebar{position:static;max-height:none;padding:15px 12px 20px}.sidebar .toc{max-height:200px;overflow:auto}.sidebar .appendix-links{display:flex;flex-wrap:wrap;gap:4px;margin-top:10px;padding-top:8px}.sidebar .appendix-links a{font-size:11px}main{padding:22px 17px;border-radius:10px}h2{font-size:23px}table{display:block;overflow:auto;font-size:12px}td{min-width:130px}pre{font-size:11px;padding:15px}}
    @media print{body{background:white;font-size:10pt}.hero{background:#123a39!important;padding:25px;color:white;break-after:page}.sidebar,.schema-controls{display:none}.layout{display:block;padding:0;max-width:none}main{border:0;box-shadow:none;padding:0}h2{break-after:avoid}table{font-size:8pt}pre{white-space:pre-wrap;max-height:none;font-size:8pt}details:not([open]){display:none}.appendix{break-before:page}a{color:inherit;text-decoration:none}}
    """
    document = f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="description" content="Plano de construção do Pulse Lite, com 19 ferramentas, oito resources, schemas completos e progresso sem recibos formais."><title>Pulse Lite — plano consolidado R3 para Codex</title><style>{css}</style></head>
<body><header class="hero"><p class="eyebrow">Plano consolidado para Codex · R3 · contratos 2.0-plan</p><h1>Pulse Lite</h1><p class="subtitle">Especificação clara, execução local e um guia confiável do que ainda falta.</p><div class="metrics"><div class="metric"><strong>19</strong><span>ferramentas globais</span></div><div class="metric"><strong>8</strong><span>resources por atividade</span></div><div class="metric"><strong>2</strong><span>percentuais calculados</span></div><div class="metric"><strong>{verification['reference_tests']}/{verification['reference_tests']}</strong><span>testes da referência</span></div></div><p class="meta">18 de novembro de 2026 · Base auditada: Pulse 0.4.3 · Sem aprovação humana obrigatória ou recibos formais</p></header>
<div class="layout"><nav class="sidebar" aria-label="Sumário"><h2>Neste plano</h2>{toc}<div class="appendix-links"><a href="#repository-layout">Monorepo e src/core</a><a href="#schema-browser">Schemas completos</a><a href="#guide-examples">Exemplos do guia</a><a href="#protocol-bodies">Resources integrais</a><a href="#acceptance">Matriz de aceite</a><a href="#codex-handoff">Handoff para Codex</a><a href="#implementation-tasks">33 tarefas</a><a href="#startup-contract">Startup completo</a><a href="#reuse-map">Mapa de reuso</a></div></nav><main>{body}{''.join(appendix)}<footer class="footer">Plano verificável para orientar a construção. Medidas de arquivos e testes de referência não equivalem a um aplicativo implementado ou a desempenho observado de modelos locais.</footer></main></div>
<script>document.getElementById('schema-filter').addEventListener('input',function(){{const q=this.value.toLowerCase().trim();document.querySelectorAll('details.schema').forEach(function(el){{el.hidden=!el.dataset.name.includes(q);}});}});document.getElementById('collapse-schemas').addEventListener('click',function(){{document.querySelectorAll('details.schema').forEach(function(el){{el.open=false;}});}});</script></body></html>"""
    target = ROOT / "pulse-lite-construction-plan.html"
    target.write_text(document, encoding="utf-8")
    print(json.dumps({"html": str(target), "utf8_bytes": len(document.encode("utf-8")), "plan_words": len(plan.split()), "embedded_schema_documents": 43}, indent=2))


if __name__ == "__main__":
    main()
