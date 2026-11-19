/** Check the settings form's preserved rows and TypeScript interfaces. */
import { readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { join } from 'node:path';

const require = createRequire(new URL('../frontend/package.json', import.meta.url));
const ts = require('typescript');
const [baselineRoot, liteRoot, reportPath] = process.argv.slice(2);
if (!baselineRoot || !liteRoot || !reportPath) {
  throw new Error('Usage: node scripts/verify_lite_board_settings_ui.mjs BASELINE LITE REPORT');
}

const formPath = 'frontend/src/components/board/BoardSettingsForm.tsx';
const typePath = 'frontend/src/types/index.ts';
const names = ['BoardSettings', 'CodeTraceabilitySettings'];
const printer = ts.createPrinter({ removeComments: true });
const removedRow = '"Allow agent self-answering"';
const removedSetting = 'allow_agent_self_answering';

function readSource(root, file, kind) {
  const text = readFileSync(join(root, file), 'utf8');
  const source = ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true, kind);
  if (source.parseDiagnostics.length) throw new Error(`Cannot parse ${file}`);
  return source;
}

function measure(root) {
  const source = readSource(root, typePath, ts.ScriptKind.TS);
  const form = readSource(root, formPath, ts.ScriptKind.TSX);
  const interfaces = new Map();
  for (const statement of source.statements) {
    if (ts.isInterfaceDeclaration(statement) && names.includes(statement.name.text)) {
      interfaces.set(statement.name.text, printer.printNode(ts.EmitHint.Unspecified, statement, source));
    }
  }
  const rows = [];
  const fields = new Set();
  function visit(node) {
    if ((ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) && node.tagName.getText(form) === 'SettingRow') {
      const label = node.attributes.properties.find(item => ts.isJsxAttribute(item) && item.name.getText(form) === 'label');
      rows.push(label.initializer.getText(form));
    }
    if (ts.isPropertyAccessExpression(node) && node.expression.getText(form) === 'settings') {
      fields.add(node.name.text);
    }
    ts.forEachChild(node, visit);
  }
  visit(form);
  return { interfaces, rows, fields: [...fields].sort() };
}

const baseline = measure(baselineRoot);
const lite = measure(liteRoot);
const expectedRows = baseline.rows.filter(row => row !== removedRow);
const expectedFields = baseline.fields.filter(field => field !== removedSetting);
if (names.some(name => !baseline.interfaces.has(name) || baseline.interfaces.get(name) !== lite.interfaces.get(name))) {
  throw new Error('A preserved settings interface differs from the pinned declaration');
}
if (baseline.rows.length - expectedRows.length !== 1 || !baseline.fields.includes(removedSetting)
    || JSON.stringify(expectedRows) !== JSON.stringify(lite.rows) || JSON.stringify(expectedFields) !== JSON.stringify(lite.fields)) {
  throw new Error('The settings form differs outside the approved self-answering control');
}
const report = {
  form: formPath,
  exact_interfaces: names,
  baseline_setting_rows: baseline.rows.length,
  lite_setting_rows: lite.rows.length,
  approved_removed_control: { label: JSON.parse(removedRow), field: removedSetting, authority: 'M03/R02' },
};
writeFileSync(reportPath, JSON.stringify(report, null, 2) + '\n');
console.log(`Preserved ${lite.rows.length} settings rows and ${names.length} TypeScript interfaces`);
