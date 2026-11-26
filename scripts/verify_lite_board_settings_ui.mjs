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
const regressionControls = [
  { label: 'Require Bug regression coverage', field: 'require_test_task_for_bug', type: 'boolean' },
  { label: 'Minimum Bug severity', field: 'bug_test_gate_min_severity', type: 'string' },
];
const introducedFields = new Set(regressionControls.map(({ field }) => field));
const introducedRows = new Set(regressionControls.map(({ label }) => JSON.stringify(label)));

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
  const regressionMembers = [];
  for (const statement of source.statements) {
    if (ts.isInterfaceDeclaration(statement) && names.includes(statement.name.text)) {
      let declaration = statement;
      if (statement.name.text === 'BoardSettings') {
        const retainedMembers = statement.members.filter(member => {
          if (!member.name || !ts.isIdentifier(member.name) || !introducedFields.has(member.name.text)) return true;
          regressionMembers.push(printer.printNode(ts.EmitHint.Unspecified, member, source));
          return false;
        });
        declaration = ts.factory.updateInterfaceDeclaration(
          statement, statement.modifiers, statement.name, statement.typeParameters,
          statement.heritageClauses, retainedMembers,
        );
      }
      interfaces.set(statement.name.text, printer.printNode(ts.EmitHint.Unspecified, declaration, source));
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
  return { interfaces, regressionMembers, rows, fields: [...fields].sort() };
}

const baseline = measure(baselineRoot);
const lite = measure(liteRoot);
const expectedRows = baseline.rows.filter(row => row !== removedRow);
const expectedFields = baseline.fields.filter(field => field !== removedSetting);
const retainedRows = lite.rows.filter(row => !introducedRows.has(row));
const retainedFields = lite.fields.filter(field => !introducedFields.has(field));
const regressionMembers = regressionControls.map(({ field, type }) => `${field}?: ${type};`);
if (names.some(name => !baseline.interfaces.has(name) || baseline.interfaces.get(name) !== lite.interfaces.get(name))) {
  throw new Error('A preserved settings interface differs from the pinned declaration');
}
if (baseline.regressionMembers.length || JSON.stringify(lite.regressionMembers) !== JSON.stringify(regressionMembers)) {
  throw new Error('The added Bug regression fields differ from the authorized settings contract');
}
if (regressionControls.some(({ label, field }) => (
  baseline.rows.includes(JSON.stringify(label)) || baseline.fields.includes(field)
  || lite.rows.filter(row => row === JSON.stringify(label)).length !== 1 || !lite.fields.includes(field)
))) {
  throw new Error('The added Bug regression controls differ from the authorized form delta');
}
if (baseline.rows.length - expectedRows.length !== 1 || !baseline.fields.includes(removedSetting)
    || JSON.stringify(expectedRows) !== JSON.stringify(retainedRows)
    || JSON.stringify(expectedFields) !== JSON.stringify(retainedFields)) {
  throw new Error('A retained settings control differs from the pinned form');
}
const report = {
  form: formPath,
  exact_interfaces: ['CodeTraceabilitySettings'],
  interfaces_with_authorized_additions: ['BoardSettings'],
  baseline_setting_rows: baseline.rows.length,
  lite_setting_rows: lite.rows.length,
  retained_setting_rows: retainedRows.length,
  approved_removed_control: { label: JSON.parse(removedRow), field: removedSetting, authority: 'M03/R02' },
  approved_added_controls: regressionControls.map(control => ({ ...control, authority: 'M08/R06/A16' })),
};
writeFileSync(reportPath, JSON.stringify(report, null, 2) + '\n');
console.log(`Verified ${retainedRows.length} retained settings rows and ${regressionControls.length} authorized additions`);
