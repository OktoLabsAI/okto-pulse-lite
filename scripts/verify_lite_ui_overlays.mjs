/** Inventory explicit overlay markup and its React call sites in the pinned frontend. */
import { execFileSync } from 'node:child_process';
import { readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { posix, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { topLevelSymbols } from './lite_ui_symbols.mjs';
import { restEntrypointReport, restEntrypoints } from './lite_ui_rest_entrypoints.mjs';

const repository = fileURLToPath(new URL('..', import.meta.url));
const inventory = new URL('../inventory/', import.meta.url);
const require = createRequire(new URL('../frontend/package.json', import.meta.url));
const ts = require('typescript');
const ref = 'refs/tags/upstream/community/v0.4.3';
const roles = new Set(['alertdialog', 'dialog', 'menu']);
const rendererName = /^[A-Z].*(?:Modal|Dialog|Menu|Popover|Dropdown)$/;
const menuGuardName = /^(?:show\w*menu|\w*menu(?:open|visible|expanded))$/i;
const contextualControlNames = new Map([
  ['specSearchOpen', 'spec-filter'],
  ['showDropdown', 'mention-suggestions'],
  ['showElementMenu', 'architecture-connection'],
]);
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

function guardedJsxCondition(node) {
  let parent = ts.isJsxOpeningElement(node) ? node.parent.parent : node.parent;
  while (ts.isParenthesizedExpression(parent)) parent = parent.parent;
  if (!ts.isBinaryExpression(parent) || parent.operatorToken.kind !== ts.SyntaxKind.AmpersandAmpersandToken) {
    return null;
  }
  let condition = parent.left;
  while (ts.isParenthesizedExpression(condition)) condition = condition.expression;
  return condition;
}

function menuGuard(node) {
  const condition = guardedJsxCondition(node);
  if (!condition) return null;
  const isMenuState = expression => ts.isIdentifier(expression) && menuGuardName.test(expression.text);
  if (isMenuState(condition)) return condition.text;
  if (ts.isBinaryExpression(condition) && condition.operatorToken.kind === ts.SyntaxKind.EqualsEqualsEqualsToken
      && (isMenuState(condition.left) || isMenuState(condition.right))) {
    return condition.getText();
  }
  return null;
}

function contextualControl(node) {
  const condition = guardedJsxCondition(node);
  if (!condition) return null;
  let guard = condition;
  while (ts.isBinaryExpression(guard) && guard.operatorToken.kind === ts.SyntaxKind.AmpersandAmpersandToken) {
    guard = guard.left;
  }
  if (!ts.isIdentifier(guard) || !contextualControlNames.has(guard.text)) return null;
  return { kind: contextualControlNames.get(guard.text), guard: condition.getText() };
}

function symbolDeclarations(checker, expression) {
  let symbol = checker.getSymbolAtLocation(expression);
  if (symbol?.flags & ts.SymbolFlags.Alias) symbol = checker.getAliasedSymbol(symbol);
  return symbol?.declarations ?? [];
}

function constInitializer(declaration) {
  if (ts.isVariableDeclaration(declaration) && ts.isVariableDeclarationList(declaration.parent)
      && (declaration.parent.flags & ts.NodeFlags.Const)) {
    return declaration.initializer;
  }
  return undefined;
}

function componentDeclarations(checker, expression) {
  const declarations = new Set(symbolDeclarations(checker, expression));
  for (const declaration of declarations) {
    const target = constInitializer(declaration);
    if (target && (ts.isIdentifier(target) || ts.isPropertyAccessExpression(target))) {
      for (const alias of symbolDeclarations(checker, target)) declarations.add(alias);
    }
  }
  return declarations;
}

function importedFrom(checker, identifier, specifier, name) {
  return checker.getSymbolAtLocation(identifier)?.declarations?.some(declaration =>
    ts.isImportSpecifier(declaration)
    && (declaration.propertyName ?? declaration.name).text === name
    && declaration.parent.parent.parent.moduleSpecifier?.text === specifier
  );
}

function applicationMounts(tree, checker, source) {
  const mounts = [];
  function visit(node) {
    if (ts.isCallExpression(node) && ts.isPropertyAccessExpression(node.expression)
        && node.expression.name.text === 'render' && ts.isCallExpression(node.expression.expression)
        && importedFrom(checker, node.expression.expression.expression, 'react-dom/client', 'createRoot')
        && node.arguments.some(argument => ts.isJsxElement(argument) || ts.isJsxSelfClosingElement(argument))) {
      mounts.push({
        declaration: `ui_components:community:${source.path}#<module>::1`,
        path: source.path, git_blob: source.blob, ...location(tree, node),
      });
    }
    ts.forEachChild(node, visit);
  }
  visit(tree);
  return mounts;
}

function reactFlowNodeBindings(jsx, checker, identityByNode) {
  const bindings = [];
  for (const { node, identity, props, source, place } of jsx) {
    const nodeTypes = props.get('nodeTypes');
    if (!nodeTypes || !importedFrom(checker, node.tagName, '@xyflow/react', 'ReactFlow')) continue;
    const [registry, extra] = symbolDeclarations(checker, nodeTypes);
    const map = registry && !extra && constInitializer(registry);
    if (!map || !ts.isObjectLiteralExpression(map)) continue;
    for (const property of map.properties) {
      if (!ts.isPropertyAssignment(property)) continue;
      const targets = [...componentDeclarations(checker, property.initializer)]
        .map(declaration => identityByNode.get(declaration)).filter(Boolean);
      if (targets.length !== 1) continue;
      bindings.push({
        owner: identity, renderer: targets[0], node_type: property.name.getText(),
        path: source.path, git_blob: source.blob, ...place,
      });
    }
  }
  return bindings;
}

function graphHelpContentBinding(jsx, checker, identityByNode) {
  const entry = jsx.find(({ source, owner }) =>
    source.path === 'frontend/src/components/knowledge/KGHelpModal.tsx' && owner?.symbol === 'KGHelpModal'
  );
  if (!entry) throw new Error('Missing tagged Knowledge Graph Help renderer');

  const nodes = [];
  function visit(node) {
    if (ts.isConditionalExpression(node)) {
      let alternate = node.whenFalse;
      while (ts.isParenthesizedExpression(alternate)) alternate = alternate.expression;
      if (ts.isPropertyAccessExpression(alternate) && alternate.name.text === 'node'
          && ts.isPropertyAccessExpression(alternate.expression) && alternate.expression.name.text === 'body') {
        nodes.push(alternate);
      }
    }
    ts.forEachChild(node, visit);
  }
  visit(entry.owner.node);
  const [body, extra] = nodes;
  if (!body || extra) throw new Error('Missing unique tagged Graph Help JSX body slot');
  const [section] = symbolDeclarations(checker, body.expression.expression);
  const selection = section && constInitializer(section);
  if (!selection || !ts.isBinaryExpression(selection)
      || selection.operatorToken.kind !== ts.SyntaxKind.QuestionQuestionToken
      || !ts.isCallExpression(selection.left) || !ts.isPropertyAccessExpression(selection.left.expression)
      || selection.left.expression.name.text !== 'find' || !ts.isElementAccessExpression(selection.right)) {
    throw new Error('Missing tagged Graph Help section selection');
  }
  const [registry] = symbolDeclarations(checker, selection.left.expression.expression);
  const [fallback] = symbolDeclarations(checker, selection.right.expression);
  const array = registry && constInitializer(registry);
  const renderer = identityByNode.get(registry);
  if (registry !== fallback || !array || !ts.isArrayLiteralExpression(array) || !renderer) {
    throw new Error('Graph Help selected body has no pinned JSX registry');
  }
  return {
    owner: entry.identity, renderer, path: entry.source.path, git_blob: entry.source.blob,
    ...location(body.getSourceFile(), body),
  };
}

function jsxValueBindings(jsx, expressions, checker, applicationPath) {
  const jsxOwners = new Map(jsx.map(({ node, identity }) => [node, identity]));
  const functionReturns = new Map();
  function returnedExpressions(declaration) {
    if (functionReturns.has(declaration)) return functionReturns.get(declaration);
    const results = [];
    function visit(node) {
      if (ts.isFunctionLike(node)) return;
      if (ts.isReturnStatement(node) && node.expression) results.push(node.expression);
      ts.forEachChild(node, visit);
    }
    if (declaration.body) visit(declaration.body);
    functionReturns.set(declaration, results);
    return results;
  }

  const bindings = new Map();
  for (const { expression, owner, source } of expressions) {
    if (!applicationPath.has(owner)) continue;
    const seen = new Map();
    const active = new Set();
    const targets = new Set();
    function resolve(node, keys = []) {
      if (!node || active.has(node)) return;
      const signature = JSON.stringify(keys);
      if (!seen.has(node)) seen.set(node, new Set());
      if (seen.get(node).has(signature)) return;
      seen.get(node).add(signature);
      active.add(node);
      try {
        resolveValue(node, keys);
      } finally {
        active.delete(node);
      }
    }

    function resolveValue(node, keys) {
      if (ts.isParenthesizedExpression(node)) return resolve(node.expression, keys);
      if (!keys.length && ts.isJsxFragment(node)) {
        for (const child of node.children) resolve(child);
        return;
      }
      if (!keys.length && ts.isJsxExpression(node)) return resolve(node.expression);
      if (!keys.length && (ts.isJsxElement(node) || ts.isJsxSelfClosingElement(node))) {
        const tag = ts.isJsxElement(node) ? node.openingElement : node;
        const identity = jsxOwners.get(tag);
        if (identity && !applicationPath.has(identity)) targets.add(identity);
        return;
      }
      if (ts.isPropertyAccessExpression(node)) return resolve(node.expression, [node.name.text, ...keys]);
      if (ts.isElementAccessExpression(node)) {
        const argument = node.argumentExpression;
        const key = argument && (ts.isStringLiteralLike(argument) || ts.isNumericLiteral(argument))
          ? argument.text : null;
        return resolve(node.expression, [key, ...keys]);
      }
      if (ts.isIdentifier(node)) {
        for (const declaration of symbolDeclarations(checker, node)) {
          resolve(constInitializer(declaration), keys);
          if (!ts.isParameter(declaration)) continue;
          const callback = declaration.parent;
          const call = callback.parent;
          if (callback.parameters[0] === declaration && ts.isCallExpression(call)
              && call.arguments[0] === callback && ts.isPropertyAccessExpression(call.expression)
              && call.expression.name.text === 'map') {
            resolve(call.expression.expression, [null, ...keys]);
          }
        }
        return;
      }
      if (ts.isCallExpression(node)) {
        if (ts.isPropertyAccessExpression(node.expression) && node.expression.name.text === 'find') {
          return resolve(node.expression.expression, [null, ...keys]);
        }
        for (const declaration of symbolDeclarations(checker, node.expression)) {
          if (ts.isFunctionDeclaration(declaration)) {
            for (const value of returnedExpressions(declaration)) resolve(value, keys);
          }
        }
        return;
      }
      const [key, ...remaining] = keys;
      if (keys.length && ts.isArrayLiteralExpression(node)) {
        node.elements.forEach((value, index) => {
          if (key === null || key === String(index)) resolve(value, remaining);
        });
      } else if (keys.length && ts.isObjectLiteralExpression(node)) {
        for (const property of node.properties) {
          if (ts.isPropertyAssignment(property)
              && (ts.isIdentifier(property.name) || ts.isStringLiteralLike(property.name))
              && (key === null || key === property.name.text)) resolve(property.initializer, remaining);
        }
      } else if (ts.isConditionalExpression(node)) {
        resolve(node.whenTrue, keys);
        resolve(node.whenFalse, keys);
      } else if (ts.isBinaryExpression(node)
                 && (node.operatorToken.kind === ts.SyntaxKind.QuestionQuestionToken
                     || node.operatorToken.kind === ts.SyntaxKind.BarBarToken)) {
        resolve(node.left, keys);
        resolve(node.right, keys);
      }
    }
    resolve(expression);
    for (const renderer of targets) {
      const key = owner + '\n' + renderer;
      if (!bindings.has(key)) {
        bindings.set(key, {
          owner, renderer, path: source.path, git_blob: source.blob,
          ...location(expression.getSourceFile(), expression), expression: expression.getText(),
        });
      }
    }
  }
  return [...bindings.values()];
}

function unlinkedSourceReferences(program, checker, sources, identityByNode, identities) {
  const references = Object.fromEntries(identities.map(identity => [identity, []]));
  for (const tree of program.getSourceFiles()) {
    const source = sources.get(tree.fileName.replaceAll('\\', '/'));
    function visit(node) {
      if (ts.isIdentifier(node)) {
        const declarations = symbolDeclarations(checker, node);
        for (const declaration of declarations) {
          const identity = identityByNode.get(declaration);
          if (!Object.hasOwn(references, identity) || declaration.name === node) continue;
          const parent = node.parent;
          const kind = ts.isExportSpecifier(parent) || ts.isExportAssignment(parent) ? 'export'
            : ts.isImportSpecifier(parent) || ts.isImportClause(parent) ? 'import' : 'reference';
          references[identity].push({
            kind, path: source.path, git_blob: source.blob, ...location(tree, node), identifier: node.text,
          });
        }
      }
      ts.forEachChild(node, visit);
    }
    visit(tree);
  }
  return references;
}

function rendererCoverage(jsx, expressions, checker, program, sources, mounts, overlays, catalog) {
  const navigation = JSON.parse(readFileSync(new URL('r5-ui-navigation-capture-map.json', inventory), 'utf8'));
  if (navigation.baseline_commit !== catalog.baseline_commit) throw new Error('Renderer and navigation baselines differ');

  const screenIds = new Set(navigation.navigation_captures.map(entry => entry.declaration));
  const overlayIds = new Set([...overlays.overlays, ...overlays.named_renderers, ...overlays.inline_menus]
    .map(entry => entry.declaration));
  const renderers = new Map();
  const identityByNode = new Map();
  for (const { owner, identity, source, place } of jsx) {
    if (owner) identityByNode.set(owner.node, identity);
    if (!renderers.has(identity)) {
      const role = screenIds.has(identity) ? 'screen' : overlayIds.has(identity) ? 'overlay' : 'component';
      renderers.set(identity, {
        path: source.path, git_blob: source.blob, first_jsx: place, role, jsx_sites: 0,
        primary_capture: catalog.entries[identity]?.path ?? null,
        additional_capture_count: catalog.additional_captures?.[identity]?.length ?? 0,
        callers: new Set(), children: new Set(),
      });
    }
    renderers.get(identity).jsx_sites += 1;
  }
  for (const { node, identity } of jsx) {
    for (const declaration of componentDeclarations(checker, node.tagName)) {
      const target = identityByNode.get(declaration);
      if (!target || target === identity) continue;
      renderers.get(identity).children.add(target);
      renderers.get(target).callers.add(identity);
    }
  }
  for (const identity of [...screenIds, ...overlayIds]) {
    if (!renderers.has(identity)) throw new Error('Missing tagged renderer ' + identity);
  }
  const reachable = new Set(screenIds);
  for (const identity of reachable) {
    for (const child of renderers.get(identity).children) reachable.add(child);
  }
  if (!mounts.length || mounts.some(({ declaration }) => !renderers.has(declaration))) {
    throw new Error('Missing tagged application JSX mount');
  }
  const hostBindings = reactFlowNodeBindings(jsx, checker, identityByNode);
  const content = graphHelpContentBinding(jsx, checker, identityByNode);
  const applicationPath = new Set([...reachable, ...mounts.map(mount => mount.declaration)]);
  const hostChildren = new Map();
  for (const { owner, renderer } of [...hostBindings, content]) {
    if (!hostChildren.has(owner)) hostChildren.set(owner, new Set());
    hostChildren.get(owner).add(renderer);
  }
  for (const identity of applicationPath) {
    for (const child of renderers.get(identity).children) applicationPath.add(child);
    for (const child of hostChildren.get(identity) ?? []) applicationPath.add(child);
  }
  const valueBindings = jsxValueBindings(jsx, expressions, checker, applicationPath);
  for (const { owner, renderer } of valueBindings) {
    if (!hostChildren.has(owner)) hostChildren.set(owner, new Set());
    hostChildren.get(owner).add(renderer);
  }
  for (const identity of applicationPath) {
    for (const child of renderers.get(identity).children) applicationPath.add(child);
    for (const child of hostChildren.get(identity) ?? []) applicationPath.add(child);
  }
  const entrypoints = new Map(navigation.navigation_captures.map(({ declaration, type, identity }) =>
    [declaration, { type, identity }]));
  for (const declaration of overlayIds) {
    if (applicationPath.has(declaration) && !entrypoints.has(declaration)) {
      entrypoints.set(declaration, { type: 'overlay' });
    }
  }
  for (const { declaration } of mounts) entrypoints.set(declaration, { type: 'mount' });
  const sourceEntrypoints = new Map([...renderers.keys()].map(identity => [identity, []]));
  for (const entrypoint of [...entrypoints.keys()].sort()) {
    const branch = new Set([entrypoint]);
    for (const identity of branch) {
      sourceEntrypoints.get(identity).push(entrypoint);
      for (const child of [...renderers.get(identity).children, ...(hostChildren.get(identity) ?? [])]) {
        if (!entrypoints.has(child)) branch.add(child);
      }
    }
  }
  const rebuildReport = 'r5-ui-bundle-module-verification.json';
  const bundle = JSON.parse(readFileSync(new URL(rebuildReport, inventory), 'utf8'));
  const rebuiltModules = new Set([
    ...bundle.common_chunk_modules,
    ...Object.keys(bundle.preset_modules_excluded_from_lite_build.community_importers),
  ]);
  if (bundle.community.source_commit !== catalog.baseline_commit
      || rebuiltModules.size !== bundle.module_counts.assigned_to_output_chunks.community) {
    throw new Error('Tagged renderer module assignment evidence is incomplete');
  }
  const unlinked = { report: rebuildReport, in_rebuilt_chunks: [], outside_rebuilt_chunks: [] };
  for (const identity of [...renderers.keys()].sort()) {
    if (!applicationPath.has(identity)) {
      const group = rebuiltModules.has(renderers.get(identity).path) ? 'in_rebuilt_chunks' : 'outside_rebuilt_chunks';
      unlinked[group].push(identity);
    }
  }
  unlinked.in_rebuilt_source_references = unlinkedSourceReferences(
    program, checker, sources, identityByNode, unlinked.in_rebuilt_chunks,
  );
  const counts = {
    renderers: renderers.size, with_primary_capture: 0, without_primary_capture: 0,
    screens: 0, overlays: 0, components: 0, without_direct_screen_path: 0,
    missing_screen_capture: 0, missing_overlay_capture: 0,
    application_mounts: mounts.length, react_flow_node_bindings: hostBindings.length, graph_help_registries: 1,
    jsx_value_bindings: valueBindings.length,
    without_application_path: renderers.size - applicationPath.size,
    source_entrypoints: entrypoints.size, multiple_source_entrypoints: 0,
  };
  const declarations = Object.fromEntries([...renderers].sort(([left], [right]) => left < right ? -1 : left > right ? 1 : 0)
    .map(([identity, { callers, children, ...renderer }]) => {
      counts[renderer.role + 's'] += 1;
      counts[renderer.primary_capture ? 'with_primary_capture' : 'without_primary_capture'] += 1;
      if (renderer.role !== 'component' && !renderer.primary_capture) {
        counts['missing_' + renderer.role + '_capture'] += 1;
      }
      const direct_screen_path = reachable.has(identity);
      if (!direct_screen_path) counts.without_direct_screen_path += 1;
      const entries = sourceEntrypoints.get(identity);
      if (entries.length > 1) counts.multiple_source_entrypoints += 1;
      if (Boolean(entries.length) !== applicationPath.has(identity)) {
        throw new Error('Tagged renderer entrypoints disagree with application path for ' + identity);
      }
      return [identity, { ...renderer, direct_screen_path,
        application_path: applicationPath.has(identity), source_entrypoints: entries,
        callers: [...callers].sort(), children: [...children].sort() }];
    }));
  return {
    baseline_commit: catalog.baseline_commit, typescript: ts.version,
    scope: 'Declarations that own JSX in pinned Community application sources. Direct tag references follow immutable component aliases. Application source paths include the inventoried screens, the React mount, explicit React Flow and Graph Help registries, and statically resolved JSX value reads. Source entrypoints stop at the next named screen, mounted overlay, or React mount on each path. Capture bindings record observed browser states.',
    counts, mounts, react_flow_node_bindings: hostBindings, graph_help_registry: content,
    jsx_value_bindings: valueBindings,
    entrypoints: Object.fromEntries([...entrypoints].sort(([left], [right]) => left < right ? -1 : left > right ? 1 : 0)),
    unlinked_by_module_assignment: unlinked, declarations,
  };
}

function callName(expression, checker) {
  if (ts.isIdentifier(expression)) return expression;
  if (ts.isPropertyAccessExpression(expression) && ts.isIdentifier(expression.expression)
    && checker.getSymbolAtLocation(expression.expression)?.declarations?.some(ts.isNamespaceImport)) {
    return expression.name;
  }
  return null;
}

function directFunctionCalls(calls, identities, checker) {
  const edges = new Map();
  for (const { node, name, owner, source } of calls) {
    const resolved = checker.getResolvedSignature(node)?.getDeclaration();
    const declarations = new Set([
      ...(resolved ? [resolved] : []),
      ...symbolDeclarations(checker, node.expression),
    ]);
    for (const declaration of declarations) {
      let target;
      if (ts.isFunctionDeclaration(declaration) && declaration.body) {
        target = identities.get(declaration);
      } else if (ts.isVariableDeclaration(declaration) && declaration.initializer
          && (ts.isArrowFunction(declaration.initializer) || ts.isFunctionExpression(declaration.initializer))) {
        target = identities.get(declaration);
      } else if ((ts.isArrowFunction(declaration) || ts.isFunctionExpression(declaration))
          && ts.isVariableDeclaration(declaration.parent)) {
        target = identities.get(declaration.parent);
      }
      if (!target || owner === target) continue;
      const key = `${owner}\n${target}`;
      if (!edges.has(key)) {
        edges.set(key, {
          owner, target, path: source.path, git_blob: source.blob, callee: name.text,
          ...location(node.getSourceFile(), name),
        });
      }
    }
  }
  return [...edges.keys()].sort().map(key => edges.get(key));
}

function extract(includeRenderers, includeRest) {
  const sourceCommit = git(['rev-parse', ref + '^{commit}'], { encoding: 'utf8' }).trim();
  const captureCatalog = JSON.parse(readFileSync(new URL('ui-baseline-captures.json', inventory), 'utf8'));
  if (captureCatalog.baseline_commit !== sourceCommit) throw new Error('Overlay and capture baselines differ');

  const sources = blobSources();
  const program = makeProgram(sources);
  const checker = program.getTypeChecker();
  const overlays = [];
  const namedRenderers = [];
  const menuBranches = [];
  const contextualControls = [];
  const sourcesByDeclaration = new Map();
  const jsx = [];
  const expressions = [];
  const mounts = [];
  const calls = [];
  const identities = new Map();
  const localFunctions = new Map();
  for (const tree of program.getSourceFiles()) {
    if (tree.parseDiagnostics.length) throw new Error('Invalid pinned JSX source: ' + tree.fileName);
    const source = sources.get(tree.fileName.replaceAll('\\', '/'));
    if (source.path === 'frontend/src/main.tsx') mounts.push(...applicationMounts(tree, checker, source));
    const declarations = new Map(topLevelSymbols(ts, tree).map(entry => [entry.node, entry]));
    if (includeRest) {
      for (const entry of declarations.values()) {
        identities.set(entry.node, `ui_components:community:${source.path}#${entry.symbol}:${entry.exported_as}:${entry.line}`);
      }
      for (const statement of tree.statements) {
        if (!ts.isFunctionDeclaration(statement) || !statement.name || !statement.body || identities.has(statement)) continue;
        const place = location(tree, statement.name);
        const name = statement.name.text;
        const identity = `tagged_local_functions:${source.path}#${name}:${place.line}`;
        identities.set(statement, identity);
        localFunctions.set(identity, { path: source.path, git_blob: source.blob, name, ...place });
      }
    }
    const namedCandidates = new Map();
    function bind(surface, owner) {
      if (!owner) return;
      if (!sourcesByDeclaration.has(owner.node)) sourcesByDeclaration.set(owner.node, []);
      sourcesByDeclaration.get(owner.node).push(surface);
    }
    function visit(node, owner, callOwner) {
      owner = declarations.get(node) ?? owner;
      if (includeRest) {
        callOwner = identities.get(node) ?? callOwner;
        if (ts.isCallExpression(node)) {
          const name = callName(node.expression, checker);
          if (name) calls.push({ node, name, source, owner: callOwner });
        }
      }
      if (includeRenderers && owner && ts.isJsxExpression(node) && node.expression) {
        expressions.push({
          expression: node.expression, source,
          owner: `ui_components:community:${source.path}#${owner.symbol}:${owner.exported_as}:${owner.line}`,
        });
      }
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
        const control = contextualControl(node);
        if (control) {
          contextualControls.push({
            id: surface.id, path: source.path, git_blob: source.blob, ...place,
            declaration: identity, jsx_tag: surface.jsx_tag, ...control,
          });
        }
        jsx.push({ node, place, source, props, identity, owner });
      }
      ts.forEachChild(node, child => visit(child, owner, callOwner));
    }
    visit(tree, undefined, `ui_components:community:${source.path}#<module>::1`);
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
    contextual_controls: contextualControls.length,
    renderer_declarations: new Set(allSites.map(surface => surface.declaration)).size,
    renderers_without_capture: new Set(allSites.filter(surface => !surface.primary_capture)
      .map(surface => surface.declaration)).size,
    renderers_without_resolved_jsx_calls: new Set(renderers.filter(surface => !surface.component_uses.length)
      .map(surface => surface.declaration)).size,
    component_uses: renderers.reduce((sum, surface) => sum + surface.component_uses.length, 0),
  };
  const census = {
    baseline_commit: sourceCommit, typescript: ts.version,
    scope: 'Native dialog elements, explicit JSX dialog, alertdialog and menu roles, additional JSX renderers named for overlays, and direct JSX menu branches with a matching state guard. Contextual controls include guarded Spec filtering, mention completion and architecture connection details. Component call sites and declaration captures are source references.',
    counts, overlays, named_renderers: namedRenderers, inline_menus: menuBranches, contextual_controls: contextualControls,
  };
  if (!includeRenderers) return { current: census };
  const current = rendererCoverage(jsx, expressions, checker, program, sources, mounts, census, captureCatalog);
  const rest = includeRest ? restEntrypoints(current, directFunctionCalls(calls, identities, checker), localFunctions) : null;
  return { current, rest };
}

const [mode = '--verify', destination] = process.argv.slice(2);
const forRest = mode === '--output-rest-entrypoints';
const includeRest = forRest || (mode === '--verify-renderers' && !destination);
const forRenderers = forRest || mode === '--verify-renderers' || mode === '--output-renderers';
const basename = forRenderers ? 'r5-tagged-ui-renderers.json' : 'r5-tagged-ui-overlays.json';
const path = destination ?? fileURLToPath(new URL(basename, inventory));
const { current, rest } = extract(forRenderers, includeRest);
if (forRest) {
  writeFileSync(destination ?? new URL(restEntrypointReport, inventory), JSON.stringify(rest, null, 2) + '\n');
} else if (mode === '--output' || mode === '--output-renderers') {
  writeFileSync(path, JSON.stringify(current, null, 2) + '\n');
} else if (mode === '--verify' || mode === '--verify-renderers') {
  const recorded = JSON.parse(readFileSync(path, 'utf8'));
  if (JSON.stringify(recorded) !== JSON.stringify(current)) {
    throw new Error(forRenderers ? 'Pinned UI renderer inventory differs from replay' : 'Pinned UI overlay inventory differs from replay');
  }
  if (includeRest) {
    const dependencies = JSON.parse(readFileSync(new URL(restEntrypointReport, inventory), 'utf8'));
    if (JSON.stringify(dependencies) !== JSON.stringify(rest)) {
      throw new Error('Pinned UI entrypoint REST dependencies differ from source replay');
    }
  }
} else {
  throw new Error('Expected --output, --verify, --output-renderers, --verify-renderers or --output-rest-entrypoints');
}
console.log(JSON.stringify(forRest ? rest.counts : current.counts));
