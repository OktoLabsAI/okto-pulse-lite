"""Verify the self-contained report and its embedded contracts, without a browser."""
from __future__ import annotations

from collections import Counter
from html.parser import HTMLParser
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ReportParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids = []
        self.anchors = []
        self.external_dependencies = []
        self.schema_stack = []
        self.schema_bodies = {}
        self.code_depth = 0
        self.lang = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get('id'):
            self.ids.append(attrs['id'])
        if tag == 'html':
            self.lang = attrs.get('lang')
        if tag == 'a' and attrs.get('href', '').startswith('#'):
            self.anchors.append(attrs['href'][1:])
        if tag == 'script' and attrs.get('src'):
            self.external_dependencies.append(attrs['src'])
        if tag == 'link' and attrs.get('rel') == 'stylesheet':
            self.external_dependencies.append(attrs.get('href'))
        if tag == 'details':
            key = attrs.get('id') if 'schema' in attrs.get('class', '').split() else None
            self.schema_stack.append(key)
            if key:
                self.schema_bodies[key] = ''
        if tag == 'code':
            self.code_depth += 1

    def handle_endtag(self, tag):
        if tag == 'details':
            self.schema_stack.pop()
        if tag == 'code':
            self.code_depth -= 1

    def handle_data(self, data):
        if self.code_depth and self.schema_stack and self.schema_stack[-1]:
            self.schema_bodies[self.schema_stack[-1]] += data


def main():
    path = ROOT / 'pulse-lite-construction-plan.html'
    body = path.read_text(encoding='utf-8')
    parser = ReportParser()
    parser.feed(body)
    assert parser.lang == 'pt-BR'
    assert not parser.external_dependencies
    assert not [key for key, count in Counter(parser.ids).items() if count > 1]
    assert set(parser.anchors) <= set(parser.ids)
    assert not parser.schema_stack and parser.code_depth == 0
    schemas = {}
    for folder, prefix in [('contracts/inputs', ''), ('contracts/outputs', 'output-'), ('contracts/domain', 'domain-')]:
        for source in (ROOT / folder).glob('*.schema.json'):
            schemas['schema-' + prefix + source.name.removesuffix('.schema.json')] = source
    schemas.update({
        'schema-domain-union': ROOT / 'contracts/domain.schema.json',
        'schema-guide-body': ROOT / 'design/guide.output.schema.json',
        'schema-extra-cli-config-schema': ROOT / 'design/cli-config.schema.json',
        'schema-extra-manifest-schema': ROOT / 'resources/manifest.schema.json',
        'schema-extra-tasks-schema': ROOT / 'implementation/tasks.schema.json',
    })
    assert set(schemas) == set(parser.schema_bodies)
    for key, source in schemas.items():
        assert json.loads(parser.schema_bodies[key]) == json.loads(source.read_text(encoding='utf-8')), key
    assert {'codex-handoff', 'implementation-tasks', 'startup-contract', 'protocol-bodies', 'acceptance', 'repository-layout'} <= set(parser.ids)
    assert 'schema-filter' in parser.ids and 'collapse-schemas' in parser.ids
    assert '@media(max-width:760px)' in body and '@media print' in body
    result = {
        'status': 'passed', 'version': '2.0-plan', 'plan_revision': 'R3',
        'kind': 'Static HTML structure and exact embedded-schema verification',
        'html_bytes': len(body.encode('utf-8')),
        'html_sha256': hashlib.sha256(body.encode('utf-8')).hexdigest(),
        'embedded_schemas_exact': len(schemas),
        'anchors_checked': len(parser.anchors),
        'duplicate_ids': 0, 'missing_anchor_targets': 0,
        'external_script_or_stylesheet_dependencies': 0,
        'browser_render_performed': False,
        'limitations': ['No visual screenshot or browser interaction was performed; responsive CSS and local schema filtering are present but not browser-tested.']
    }
    (ROOT / 'render-verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
