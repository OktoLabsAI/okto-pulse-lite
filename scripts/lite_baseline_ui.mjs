/** Inventory the pinned Community TS/JS modules with the TypeScript parser. */
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { isAbsolute, join, posix, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('..', import.meta.url));
const [snapshotArg, tsArg, outputArg = join(root, 'inventory')] = process.argv.slice(2);
if (!snapshotArg) {
  throw new Error('Usage: node scripts/lite_baseline_ui.mjs COMMUNITY_SNAPSHOT [TYPESCRIPT_MODULE] [OUTPUT]');
}
const require = createRequire(new URL('../frontend/package.json', import.meta.url));
const ts = require(tsArg ? resolve(tsArg) : 'typescript');
const snapshot = resolve(snapshotArg);
const output = resolve(outputArg);
const ref = 'refs/tags/upstream/community/v0.4.3';
const baselineCaptures = JSON.parse(readFileSync(join(root, 'inventory/ui-baseline-captures.json'), 'utf8'));
const communityCommit = execFileSync('git', ['-C', root, 'rev-parse', `${ref}^{commit}`], {
  encoding: 'utf8',
}).trim();
if (baselineCaptures.baseline_commit !== communityCommit) {
  throw new Error('Baseline UI captures refer to a different Community commit');
}
const sources = execFileSync('git', ['-C', root, 'ls-tree', '-rz', ref, '--', 'frontend'], {
  encoding: 'utf8',
}).split('\0').filter(Boolean);
const modules = new Map();
const tests = [];
const apiCalls = [];

function hasModifier(node, kind) {
  return node.modifiers?.some((modifier) => modifier.kind === kind);
}

function location(tree, node) {
  return tree.getLineAndCharacterOfPosition(node.getStart(tree)).line + 1;
}

function apiPath(node) {
  if (!node) return null;
  if (ts.isStringLiteralLike(node)) return node.text.split('?')[0];
  if (!ts.isTemplateExpression(node)) return null;
  let path = node.head.text;
  if (path.includes('?')) return path.split('?')[0];
  for (const span of node.templateSpans) {
    // Dynamic expressions after a path segment are commonly optional query
    // suffixes. Expressions following a slash represent route placeholders.
    if (path.endsWith('/')) path += '{}';
    path += span.literal.text;
    if (path.includes('?')) return path.split('?')[0];
  }
  return path;
}

function apiMethod(options) {
  if (!options || !ts.isObjectLiteralExpression(options)) return 'GET';
  const method = options.properties.find((item) => ts.isPropertyAssignment(item) && item.name.getText() === 'method');
  if (!method) return 'GET';
  return ts.isStringLiteralLike(method.initializer) ? method.initializer.text : '?';
}

function ownerName(node) {
  for (let parent = node.parent; parent; parent = parent.parent) {
    if (ts.isMethodDeclaration(parent) || ts.isPropertyAssignment(parent)
        || ts.isFunctionDeclaration(parent) || ts.isVariableDeclaration(parent)) {
      return parent.name?.getText() ?? '';
    }
  }
  return '';
}

for (const entry of sources) {
  const [metadata, path] = entry.split('\t');
  const [, , blob] = metadata.split(' ');
  if (!/\.(?:[cm]?[jt]s|[jt]sx)$/.test(path)) continue;
  const bytes = readFileSync(join(snapshot, path));
  const actualBlob = createHash('sha1').update(`blob ${bytes.length}\0`).update(bytes).digest('hex');
  if (actualBlob !== blob) throw new Error(`Snapshot bytes differ from pinned blob: ${path}`);
  const text = bytes.toString('utf8');
  const tree = ts.createSourceFile(path, text, ts.ScriptTarget.Latest, true);
  if (tree.parseDiagnostics.length) {
    throw new Error(`TypeScript parser rejected ${path}: ${tree.parseDiagnostics[0].messageText}`);
  }
  const imports = new Set();
  const apiReferences = new Set();
  const symbols = [];
  const isTest = /(?:\.(?:test|spec)\.[cm]?[jt]sx?$|\/tests\/)/.test(path);

  function visit(node) {
    if ((ts.isImportDeclaration(node) || ts.isExportDeclaration(node)) && node.moduleSpecifier) {
      imports.add(node.moduleSpecifier.text);
    }
    if (ts.isCallExpression(node) && node.expression.kind === ts.SyntaxKind.ImportKeyword) {
      const [target] = node.arguments;
      if (target && ts.isStringLiteralLike(target)) imports.add(target.text);
    }
    if (ts.isStringLiteralLike(node) || ts.isTemplateExpression(node)) {
      const value = node.text ?? node.getText(tree).slice(1, -1);
      if (value.startsWith('/api/') || value.startsWith('/v1/')) apiReferences.add(value);
    }
    if (path.startsWith('frontend/src/') && !isTest && ts.isCallExpression(node)) {
      const fn = node.expression.getText(tree);
      if (/^(?:apiClient\.(?:fetchJson|fetch)|collectListPages|fetch)$/.test(fn)) {
        const [address, options] = node.arguments;
        const route = apiPath(address);
        if (route?.startsWith('/')) {
          const method = apiMethod(options);
          const requestPath = route.startsWith('/api/') || route === '/health' || route === '/config.js'
            ? route
            : `/api/v1${route}`;
          apiReferences.add(`${method} ${requestPath}`);
          apiCalls.push({ path, line: location(tree, node), owner: ownerName(node), method, route: requestPath });
        }
      }
    }
    if (isTest && ts.isCallExpression(node)) {
      const call = node.expression.getText(tree);
      const [title] = node.arguments;
      if (/^(?:test|it|describe)(?:\.(?:only|skip|todo|fixme|describe|serial|parallel))*$/.test(call)
          && title && ts.isStringLiteralLike(title)) {
        tests.push({ path, line: location(tree, node), symbol: call, title: title.text, git_blob: blob });
      }
    }
    ts.forEachChild(node, visit);
  }

  function addSymbol(node, owner, name) {
    const exported = hasModifier(owner, ts.SyntaxKind.ExportKeyword);
    const exportedAs = hasModifier(owner, ts.SyntaxKind.DefaultKeyword) ? 'default' : exported ? name : '';
    if (exported || (/^[A-Z]/.test(name) && /\.[jt]sx$/.test(path))) {
      symbols.push({ symbol: name, exported_as: exportedAs, line: location(tree, node) });
    }
  }

  for (const statement of tree.statements) {
    if (ts.isVariableStatement(statement)) {
      for (const declaration of statement.declarationList.declarations) {
        addSymbol(declaration, statement, declaration.name.getText(tree));
      }
    } else if (ts.isExportDeclaration(statement) || ts.isExportAssignment(statement)) {
      const clause = statement.exportClause;
      if (clause && ts.isNamedExports(clause)) {
        for (const entry of clause.elements) {
          symbols.push({
            symbol: (entry.propertyName ?? entry.name).text,
            exported_as: entry.name.text,
            line: location(tree, entry),
          });
        }
      } else {
        symbols.push({
          symbol: statement.expression?.getText(tree) ?? clause?.getText(tree) ?? '*',
          exported_as: ts.isExportAssignment(statement) ? 'default' : '*',
          line: location(tree, statement),
        });
      }
    } else if (statement.name && ts.isIdentifier(statement.name)) {
      addSymbol(statement, statement, statement.name.text);
    } else if (hasModifier(statement, ts.SyntaxKind.DefaultKeyword)) {
      symbols.push({ symbol: 'default', exported_as: 'default', line: location(tree, statement) });
    }
  }
  visit(tree);
  modules.set(path, { blob, imports, symbols, apiReferences, consumers: new Set() });
}

function resolveModule(source, specifier) {
  const candidate = specifier.startsWith('@/')
    ? `frontend/src/${specifier.slice(2)}`
    : specifier.startsWith('.')
      ? posix.join(posix.dirname(source), specifier)
      : '';
  if (!candidate || isAbsolute(candidate)) return null;
  for (const suffix of ['', '.ts', '.tsx', '.js', '.jsx', '.mts', '.mjs', '/index.ts', '/index.tsx']) {
    if (modules.has(candidate + suffix)) return candidate + suffix;
  }
  return null;
}

for (const [path, module] of modules) {
  module.internalImports = [...module.imports].map((name) => resolveModule(path, name)).filter(Boolean);
  for (const dependency of module.internalImports) modules.get(dependency).consumers.add(path);
}

function allApiReferences(start) {
  const graph = new Set([start]);
  const references = new Set();
  for (const path of graph) {
    const module = modules.get(path);
    for (const reference of module.apiReferences) references.add(reference);
    for (const dependency of module.internalImports) graph.add(dependency);
  }
  return [...references].sort();
}

const components = [];
const usage = [];
const apiByModule = {};
for (const [path, module] of modules) {
  if (!path.startsWith('frontend/src/')) continue;
  const [, , area, screen] = path.split('/');
  const consumers = [...module.consumers].sort();
  if (module.apiReferences.size) {
    usage.push({ path, references: [...module.apiReferences].sort(), direct_consumers: consumers });
  }
  apiByModule[path] = allApiReferences(path);
  for (const item of [{ symbol: '<module>', exported_as: '', line: 1 }, ...module.symbols]) {
    const id = `ui_components:community:${path}#${item.symbol}:${item.exported_as}:${item.line}`;
    components.push({
      id,
      repository: 'community', path, ...item,
      entry_point: area === 'components' ? screen.replace(/\.[jt]sx?$/, '') : area,
      consumers: JSON.stringify(consumers),
      api_reference_candidates: `frontend-api-by-module.json#/${path.replaceAll('/', '~1')}`,
      screenshot_baseline: baselineCaptures.entries[id]?.path ?? '',
      git_blob: module.blob, disposition: 'KEEP', justification: 'DEFAULT KEEP',
    });
  }
}
if (components.filter(row => row.screenshot_baseline).length !== Object.keys(baselineCaptures.entries).length) {
  throw new Error('Baseline UI captures include an unknown declaration');
}

function csv(filename, rows) {
  if (!rows.length) throw new Error(`Empty inventory: ${filename}`);
  const keys = Object.keys(rows[0]);
  const quote = (value) => `"${String(value ?? '').replaceAll('"', '""')}"`;
  const lines = rows.map((row) => keys.map((key) => quote(row[key])).join(','));
  writeFileSync(join(output, filename), [keys.join(','), ...lines, ''].join('\n'));
}

mkdirSync(output, { recursive: true });
csv('ui_components.csv', components);
csv('frontend_tests.csv', tests);
csv('frontend_api_calls.csv', apiCalls);
writeFileSync(join(output, 'frontend-api-reference-candidates.json'), JSON.stringify(usage, null, 2) + '\n');
writeFileSync(join(output, 'frontend-api-by-module.json'), JSON.stringify(apiByModule, null, 2) + '\n');
console.log(JSON.stringify({
  modules: modules.size, ui_surfaces: components.length, test_declarations: tests.length,
  baseline_capture_bindings: Object.keys(baselineCaptures.entries).length,
}));
