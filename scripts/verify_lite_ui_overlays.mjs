/** Inventory explicit overlay markup and its React call sites in the pinned frontend. */
import { execFileSync } from 'node:child_process';
import { readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { posix, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { topLevelSymbols } from './lite_ui_symbols.mjs';

const repository = fileURLToPath(new URL('..', import.meta.url));
const inventory = new URL('../inventory/', import.meta.url);
const require = createRequire(new URL('../frontend/package.json', import.meta.url));
const ts = require('typescript');
const ref = 'refs/tags/upstream/community/v0.4.3';
const roles = new Set(['alertdialog', 'dialog', 'menu']);
const rendererName = /^[A-Z].*(?:Modal|Dialog|Menu|Popover|Dropdown)$/;
const menuGuardName = /^(?:show\w*menu|\w*menu(?:open|visible|expanded))$/i;
const virtualRoot = resolve(repository, '.tagged-ui-inventory').replaceAll('\\', '/');

function git(args, options = {}) {
  return execFileSync('git', args, { cwd: repository, maxBuffer: 64 * 1024 * 1024, ...options });
}

function blobSources() {
  const entries = git(['ls-tree', '-rz', ref, '--', 'frontend/src'], { encoding: 'utf8' })
    .split('\0').filter(Boolean).map(entry => {
      const [metadata, path] = entry.split('\t');
      const [, type, blob] = metadata.split(' ');
      return { type, path, blob };
    }).filter(({ type, path }) => type === 'blob' && /\.[jt]sx?$/.test(path)
      && !/(?:\.(?:test|spec)\.[jt]sx?$|\/(?:__tests__|__mocks__|tests)\/)/.test(path));
  const bytes = git(['cat-file', '--batch'], { input: entries.map(({ blob }) => blob).join('\n') + '\n' });
  let offset = 0;
  const sources = new Map();
  for (const { path, blob } of entries) {
    const end = bytes.indexOf(10, offset);
    const [actual, type, size] = bytes.subarray(offset, end).toString('ascii').split(' ');
    const last = end + 1 + Number(size);
    if (actual !== blob || type !== 'blob' || bytes[last] !== 10) {
      throw new Error('Invalid Git blob framing for ' + path);
    }
    sources.set(virtualRoot + '/' + path, { blob, path, text: bytes.subarray(end + 1, last).toString('utf8') });
    offset = last + 1;
  }
  if (offset !== bytes.length) throw new Error('Unconsumed Git blob data');
  return sources;
}

function makeProgram(sources) {
  const options = {
    allowJs: true, jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.ESNext,
    moduleResolution: ts.ModuleResolutionKind.Bundler, target: ts.ScriptTarget.Latest,
    baseUrl: virtualRoot + '/frontend', paths: { '@/*': ['src/*'] }, noLib: true, types: [],
  };
  const dirs = new Set();
  for (const source of sources.keys()) {
    for (let dir = posix.dirname(source); dir.startsWith(virtualRoot); dir = posix.dirname(dir)) dirs.add(dir);
  }
  const host = ts.createCompilerHost(options);
  host.getCurrentDirectory = () => virtualRoot;
  host.directoryExists = path => dirs.has(path.replaceAll('\\', '/'));
  host.fileExists = path => sources.has(path.replaceAll('\\', '/'));
  host.readFile = path => sources.get(path.replaceAll('\\', '/'))?.text;
  host.realpath = path => path.replaceAll('\\', '/');
  host.getSourceFile = (path, target) => {
    const text = host.readFile(path);
    return text === undefined ? undefined : ts.createSourceFile(path, text, target, true);
  };
  return ts.createProgram([...sources.keys()], options, host);
}

function attributes(node) {
  const props = new Map();
  for (const property of node.attributes.properties) {
    if (!ts.isJsxAttribute(property)) continue;
    const raw = property.initializer;
    const expression = raw && ts.isJsxExpression(raw) ? raw.expression : raw;
    props.set(property.name.getText(), expression);
  }
  return props;
}

function possibleStrings(node) {
  if (!node) return [];
  if (ts.isStringLiteralLike(node)) return [node.text];
  if (ts.isConditionalExpression(node)) {
    return [...new Set([...possibleStrings(node.whenTrue), ...possibleStrings(node.whenFalse)])];
  }
  return [];
}

function location(tree, node) {
  const { line, character } = tree.getLineAndCharacterOfPosition(node.getStart(tree));
  return { line: line + 1, column: character + 1 };
}

function label(props) {
  for (const name of ['aria-label', 'aria-labelledby', 'title']) {
    const values = possibleStrings(props.get(name));
    if (values.length) return { attribute: name, values };
  }
  return null;
}

function directRole(node, props) {
  const values = possibleStrings(props.get('role')).filter(role => roles.has(role));
  if (node.tagName.getText() === 'dialog' && !values.length) values.push('dialog');
  return values;
}

function menuGuard(node) {
  let parent = ts.isJsxOpeningElement(node) ? node.parent.parent : node.parent;
  while (ts.isParenthesizedExpression(parent)) parent = parent.parent;
  if (ts.isBinaryExpression(parent)
      && parent.operatorToken.kind === ts.SyntaxKind.AmpersandAmpersandToken
      && ts.isIdentifier(parent.left) && menuGuardName.test(parent.left.text)) {
    return parent.left.text;
  }
  return null;
}

function extract() {
  const sourceCommit = git(['rev-parse', ref + '^{commit}'], { encoding: 'utf8' }).trim();
  const captureCatalog = JSON.parse(readFileSync(new URL('ui-baseline-captures.json', inventory), 'utf8'));
  if (captureCatalog.baseline_commit !== sourceCommit) throw new Error('Overlay and capture baselines differ');

  const sources = blobSources();
  const program = makeProgram(sources);
  const checker = program.getTypeChecker();
  const overlays = [];
  const namedRenderers = [];
  const menuBranches = [];
  const sourcesByDeclaration = new Map();
  const jsx = [];
  for (const tree of program.getSourceFiles()) {
    if (tree.parseDiagnostics.length) throw new Error('Invalid pinned JSX source: ' + tree.fileName);
    const source = sources.get(tree.fileName.replaceAll('\\', '/'));
    const declarations = new Map(topLevelSymbols(ts, tree).map(entry => [entry.node, entry]));
    const namedCandidates = new Map();
    function bind(surface, owner) {
      if (!owner) return;
      if (!sourcesByDeclaration.has(owner.node)) sourcesByDeclaration.set(owner.node, []);
      sourcesByDeclaration.get(owner.node).push(surface);
    }
    function visit(node, owner) {
      owner = declarations.get(node) ?? owner;
      if (ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) {
        const props = attributes(node);
        const roleNames = directRole(node, props);
        const place = location(tree, node);
        const declaration = owner ? `${owner.symbol}:${owner.exported_as}:${owner.line}` : '<module>::1';
        const identity = `ui_components:community:${source.path}#${declaration}`;
        const surface = {
          id: `${source.path}:${place.line}:${place.column}`,
          path: source.path, git_blob: source.blob, ...place, jsx_tag: node.tagName.getText(),
          label: label(props), declaration: identity,
          primary_capture: captureCatalog.entries[identity]?.path ?? null,
          additional_capture_count: captureCatalog.additional_captures?.[identity]?.length ?? 0,
        };
        if (roleNames.length) {
          const overlay = { ...surface, roles: roleNames, component_uses: [] };
          overlays.push(overlay);
          bind(overlay, owner);
        }
        if (owner && rendererName.test(owner.symbol) && !namedCandidates.has(owner)) {
          namedCandidates.set(owner, surface);
        }
        const guard = menuGuard(node);
        if (guard) {
          menuBranches.push({ ...surface, guard });
        }
        jsx.push({ node, place, source, props, identity });
      }
      ts.forEachChild(node, child => visit(child, owner));
    }
    visit(tree);
    for (const [owner, candidate] of namedCandidates) {
      if (!sourcesByDeclaration.has(owner.node)) {
        const renderer = { ...candidate, name: owner.symbol, component_uses: [] };
        bind(renderer, owner);
        namedRenderers.push(renderer);
      }
    }
  }
  for (const { node, place, source, props, identity } of jsx) {
    let symbol = checker.getSymbolAtLocation(node.tagName);
    if (symbol?.flags & ts.SymbolFlags.Alias) symbol = checker.getAliasedSymbol(symbol);
    for (const declaration of symbol?.declarations ?? []) {
      for (const surface of sourcesByDeclaration.get(declaration) ?? []) {
        surface.component_uses.push({
          path: source.path, git_blob: source.blob, ...place, declaration: identity, label: label(props),
        });
      }
    }
  }
  const renderers = [...overlays, ...namedRenderers];
  const allSites = [...renderers, ...menuBranches];
  const counts = {
    jsx_modules: [...sources.values()].filter(({path}) => /\.[jt]sx$/.test(path)).length,
    explicit_overlays: overlays.length,
    explicit_dialogs: overlays.filter(surface => surface.roles.some(role => role.endsWith('dialog'))).length,
    explicit_menus: overlays.filter(surface => surface.roles.includes('menu')).length,
    additional_named_renderers: namedRenderers.length,
    inline_menu_branches: menuBranches.length,
    renderer_declarations: new Set(allSites.map(surface => surface.declaration)).size,
    renderers_without_capture: new Set(allSites.filter(surface => !surface.primary_capture)
      .map(surface => surface.declaration)).size,
    renderers_without_resolved_jsx_calls: new Set(renderers.filter(surface => !surface.component_uses.length)
      .map(surface => surface.declaration)).size,
    component_uses: renderers.reduce((sum, surface) => sum + surface.component_uses.length, 0),
  };
  return {
    baseline_commit: sourceCommit, typescript: ts.version,
    scope: 'Native dialog elements, explicit JSX dialog, alertdialog and menu roles, additional JSX renderers named for overlays, and direct JSX menu branches with a matching state guard. Component call sites and declaration captures are source references. Branch behavior and names computed dynamically require runtime review.',
    counts, overlays, named_renderers: namedRenderers, inline_menus: menuBranches,
  };
}

const [mode = '--verify', path = fileURLToPath(new URL('r5-tagged-ui-overlays.json', inventory))] = process.argv.slice(2);
const current = extract();
if (mode === '--output') {
  writeFileSync(path, JSON.stringify(current, null, 2) + '\n');
} else if (mode === '--verify') {
  const recorded = JSON.parse(readFileSync(path, 'utf8'));
  if (JSON.stringify(recorded) !== JSON.stringify(current)) throw new Error('Pinned UI overlay inventory differs from replay');
} else {
  throw new Error('Expected --output or --verify');
}
console.log(JSON.stringify(current.counts));
