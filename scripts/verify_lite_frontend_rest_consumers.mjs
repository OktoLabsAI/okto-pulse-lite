/** Bind Dashboard API calls to typed consumers and installed OpenAPI routes. */
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('..', import.meta.url));
const frontend = resolve(root, 'frontend');
const ts = createRequire(join(frontend, 'package.json'))('typescript');
const [option, output, ...extra] = process.argv.slice(2);
if (extra.length || (option !== undefined && (option !== '--write-evidence' || !output))) {
  throw new Error('Usage: node scripts/verify_lite_frontend_rest_consumers.mjs [--write-evidence path]');
}

function git(args, input) {
  return execFileSync('git', ['-C', root, ...args], { input, maxBuffer: 64 * 1024 * 1024 });
}

const pinned = git(['rev-parse', 'refs/tags/upstream/community/v0.4.3^{commit}']).toString().trim();
const releasePath = 'inventory/r5-lineage-node-keyboard-verification.json';
const catalogPath = 'inventory/r5-frontend-rest-consumer-bindings.json';
const release = JSON.parse(readFileSync(join(root, releasePath)));
const recorded = output ? null : JSON.parse(readFileSync(join(root, catalogPath)));

function sourcesAt(commit) {
  const entries = git(['ls-tree', '-rz', commit, '--', 'frontend/src']).toString().split('\0').filter(Boolean);
  const files = entries.map((entry) => {
    const [info, path] = entry.split('\t');
    return [path.slice('frontend/'.length), info.split(' ')[2]];
  }).filter(([path]) => /\.[cm]?[jt]sx?$/.test(path));
  const packed = git(['cat-file', '--batch'], files.map(([, blob]) => blob + '\n').join(''));
  const sources = new Map();
  let offset = 0;
  for (const [path, blob] of files) {
    const newline = packed.indexOf(10, offset);
    const [actual, kind, size] = packed.subarray(offset, newline).toString().split(' ');
    if (actual !== blob || kind !== 'blob') throw new Error(`Expected ${blob} for ${path}`);
    const end = newline + 1 + Number(size);
    sources.set(path, packed.subarray(newline + 1, end).toString());
    offset = end + 1;
  }
  if (offset !== packed.length) throw new Error('Unexpected Git blob output');
  return sources;
}

function editionProgram(commit) {
  const sources = sourcesAt(commit);
  const configBytes = git(['show', `${commit}:frontend/tsconfig.json`]).toString();
  const config = ts.parseConfigFileTextToJson('tsconfig.json', configBytes);
  if (config.error) throw new Error(ts.flattenDiagnosticMessageText(config.error.messageText, '\n'));
  const { options, errors } = ts.convertCompilerOptionsFromJson(config.config.compilerOptions, frontend);
  if (errors.length) throw new Error(ts.flattenDiagnosticMessageText(errors[0].messageText, '\n'));
  const host = ts.createCompilerHost(options, true);
  const dirs = new Set(['src']);
  for (const path of sources.keys()) {
    for (let dir = dirname(path); dir !== '.' && !dirs.has(dir); dir = dirname(dir)) dirs.add(dir);
  }
  const sourcePath = (path) => relative(frontend, path).replaceAll('\\', '/');
  const inSource = (path) => path === 'src' || path.startsWith('src/');
  const real = { fileExists: host.fileExists, directoryExists: host.directoryExists, readFile: host.readFile, getSourceFile: host.getSourceFile };
  Object.assign(host, {
    fileExists: (filename) => inSource(sourcePath(filename)) ? sources.has(sourcePath(filename)) : real.fileExists(filename),
    directoryExists: (filename) => inSource(sourcePath(filename)) ? dirs.has(sourcePath(filename)) : real.directoryExists(filename),
    readFile: (filename) => inSource(sourcePath(filename)) ? sources.get(sourcePath(filename)) : real.readFile(filename),
    getSourceFile(filename, languageVersion, onError, shouldCreateNewSourceFile) {
      const path = sourcePath(filename);
      if (!inSource(path)) return real.getSourceFile(filename, languageVersion, onError, shouldCreateNewSourceFile);
      const text = sources.get(path);
      return text === undefined ? undefined : ts.createSourceFile(filename, text, languageVersion, true);
    },
  });
  const program = ts.createProgram([...sources.keys()].map((path) => join(frontend, path)), options, host);
  return { program, sourcePath, sources };
}

const lineOf = (node) => {
  const source = node.getSourceFile();
  return source.getLineAndCharacterOfPosition(node.getStart(source)).line + 1;
};

const verbs = new Set(['get', 'post', 'patch', 'put', 'delete', 'head', 'options', 'trace']);
function operations(openapi) {
  return Object.entries(openapi.paths).flatMap(([path, methods]) =>
    Object.keys(methods).filter((key) => verbs.has(key)).map((method) => `${method.toUpperCase()}:${path}`)).sort();
}

function routes(registered) {
  const result = new Map();
  for (const operation of registered) {
    const key = operation.replaceAll(/\{[^{}]+\}/g, '{}');
    if (result.has(key)) throw new Error(`Ambiguous OpenAPI operation: ${key}`);
    result.set(key, operation);
  }
  return result;
}

function matchRoute(installed, method, path) {
  const key = `${method}:${path}`;
  if (installed.has(key)) return installed.get(key);
  const segments = key.split('/');
  const compatible = [...installed].filter(([candidate]) => {
    const template = candidate.split('/');
    return template.length === segments.length && template.every((part, index) =>
      part === segments[index] || (part === '{}' && segments[index] !== ''));
  });
  return compatible.length === 1 ? compatible[0][1] : null;
}

const testPath = /(?:\.(?:test|spec)\.[cm]?[jt]sx?$|\/(?:__tests__|__mocks__|test|tests)\/)/;
function scan(commit, registered) {
  const { program, sourcePath, sources } = editionProgram(commit);
  const checker = program.getTypeChecker();
  const api = program.getSourceFile(join(frontend, 'src/services/api.ts'));
  const factory = api.statements.find((node) => ts.isFunctionDeclaration(node) && node.name?.text === 'createDashboardApi');
  const returned = factory?.body?.statements.find(ts.isReturnStatement)?.expression;
  if (!returned || !ts.isObjectLiteralExpression(returned) || returned.properties.some((item) => !ts.isMethodDeclaration(item))) {
    throw new Error(`Unexpected Dashboard API factory shape at ${commit}`);
  }
  const client = checker.getSymbolAtLocation(factory.parameters[0].name);
  const pagination = factory.body.statements.find((node) => ts.isFunctionDeclaration(node) && node.name?.text === 'collectListPages');
  const pager = pagination && checker.getSymbolAtLocation(pagination.name);
  if (!client || !pager) throw new Error(`Missing Dashboard API transport bindings at ${commit}`);
  const members = new Map(returned.properties.map((node) => [node, {
    name: node.name.getText(api), line: lineOf(node), transport: [], unresolved_transport: [],
    calls: [], references: [], delegates_to: [],
  }]));
  const installed = routes(registered);
  const placeholder = Symbol('dynamic path segment');

  function oneReturn(node) {
    const statements = node?.body?.statements;
    if (!statements?.length || !statements.slice(0, -1).every((statement) =>
      ts.isVariableStatement(statement) && statement.declarationList.flags & ts.NodeFlags.Const)) return null;
    const tail = statements.at(-1);
    return ts.isReturnStatement(tail) ? tail.expression : null;
  }

  function stringTypes(node) {
    const type = checker.getTypeAtLocation(node);
    const variants = type.isUnion() ? type.types : [type];
    return variants.every((variant) => variant.isStringLiteral()) ? variants.map((variant) => variant.value) : null;
  }

  function literalPaths(node, active = new Set()) {
    if (!node || active.has(node)) return null;
    active.add(node);
    try {
      if (ts.isStringLiteralLike(node)) return [node.text.split('?')[0]];
      if (ts.isParenthesizedExpression(node) || ts.isAsExpression(node)) return literalPaths(node.expression, active);
      if (ts.isCallExpression(node)) {
        const called = checker.getResolvedSignature(node)?.getDeclaration();
        if (called?.getSourceFile() === api && ts.isFunctionDeclaration(called)) {
          return literalPaths(oneReturn(called), active);
        }
      }
      if (ts.isConditionalExpression(node)) {
        const left = literalPaths(node.whenTrue, active);
        const right = literalPaths(node.whenFalse, active);
        return left && right && [...left, ...right];
      }
      if (ts.isIdentifier(node)) {
        const value = checker.getSymbolAtLocation(node)?.valueDeclaration;
        if (value && ts.isVariableDeclaration(value) && value.parent.flags & ts.NodeFlags.Const) {
          return literalPaths(value.initializer, active);
        }
      }
      if (ts.isElementAccessExpression(node) && ts.isIdentifier(node.expression)) {
        const map = checker.getSymbolAtLocation(node.expression)?.valueDeclaration;
        const keys = stringTypes(node.argumentExpression);
        if (keys && map && ts.isVariableDeclaration(map) && map.parent.flags & ts.NodeFlags.Const
            && map.initializer && ts.isObjectLiteralExpression(map.initializer)) {
          const properties = map.initializer.properties;
          if (!properties.every((property) => ts.isPropertyAssignment(property)
              && (ts.isIdentifier(property.name) || ts.isStringLiteralLike(property.name)))) return null;
          const found = keys.map((key) => {
            const property = properties.find((entry) => entry.name.text === key);
            return literalPaths(property?.initializer, active);
          });
          return found.every(Boolean) ? found.flat() : null;
        }
      }
      if (ts.isTemplateExpression(node)) {
        const head = node.head.text;
        if (head.includes('?')) return [head.split('?')[0]];
        let paths = [head];
        for (const span of node.templateSpans) {
          const suffix = span.literal.text;
          const literal = stringTypes(span.expression) || literalPaths(span.expression, active);
          const replacements = literal || [placeholder];
          if (replacements.includes(placeholder)
              && (!paths.every((path) => path.endsWith('/')) || (suffix && !/^[/?]/.test(suffix)))) return null;
          paths = paths.flatMap((path) => replacements.map((replacement) =>
            path + (replacement === placeholder ? '{}' : replacement) + suffix));
          if (paths.length > 64) return null;
          if (suffix.includes('?')) return paths.map((path) => path.split('?')[0]);
        }
        return paths;
      }
      return null;
    } finally {
      active.delete(node);
    }
  }

  function requestMethod(options, declaration) {
    if (!options) return 'GET';
    if (ts.isIdentifier(options)) {
      const symbol = checker.getSymbolAtLocation(options);
      const variable = symbol?.valueDeclaration;
      if (!variable || !ts.isVariableDeclaration(variable) || !(variable.parent.flags & ts.NodeFlags.Const)) return null;
      let stable = true;
      visit(declaration, (node) => {
        if (!ts.isIdentifier(node) || node === options || node === variable.name
            || checker.getSymbolAtLocation(node) !== symbol) return;
        const access = node.parent;
        if (!ts.isPropertyAccessExpression(access) || access.expression !== node || access.name.text !== 'body') {
          stable = false;
        }
      });
      if (!stable || !variable.initializer) return null;
      options = variable.initializer;
    }
    if (!ts.isObjectLiteralExpression(options) || options.properties.some((property) =>
      ts.isSpreadAssignment(property) || ts.isComputedPropertyName(property.name))) return null;
    const method = options.properties.find((property) => property.name &&
      (ts.isIdentifier(property.name) || ts.isStringLiteralLike(property.name)) && property.name.text === 'method');
    if (!method) return 'GET';
    return ts.isPropertyAssignment(method) && ts.isStringLiteralLike(method.initializer) ? method.initializer.text : null;
  }

  function visit(node, action) {
    action(node);
    ts.forEachChild(node, (child) => visit(child, action));
  }

  for (const [declaration, member] of members) {
    visit(declaration, (node) => {
      if (!ts.isCallExpression(node)) return;
      const delegate = members.get(checker.getResolvedSignature(node)?.getDeclaration());
      if (delegate && delegate !== member && !member.delegates_to.includes(delegate.name)) {
        member.delegates_to.push(delegate.name);
      }
      const target = node.expression;
      const paginated = ts.isIdentifier(target) && checker.getSymbolAtLocation(target) === pager;
      const direct = ts.isPropertyAccessExpression(target) && ['fetchJson', 'fetch'].includes(target.name.text)
        && checker.getSymbolAtLocation(target.expression) === client;
      if (!paginated && !direct) return;
      const method = paginated ? 'GET' : requestMethod(node.arguments[1], declaration);
      const paths = literalPaths(node.arguments[0])?.map((path) => path.split('?')[0]) ?? null;
      const matches = method && paths && paths.map((path) =>
        path.startsWith('/') && matchRoute(installed, method, path.startsWith('/api/') ? path : '/api/v1' + path));
      const line = lineOf(node);
      if (!matches || !matches.every(Boolean)) {
        const reason = method === null ? 'unresolved_method' : paths === null ? 'unresolved_path' : 'unmatched_openapi';
        member.unresolved_transport.push({ line, reason, method, paths });
      } else {
        member.transport.push({ line, routes: [...new Set(matches)].sort() });
      }
    });
  }

  let inspected = 0;
  for (const source of program.getSourceFiles()) {
    const path = sourcePath(source.fileName);
    if (!sources.has(path) || testPath.test(path) || source === api || source.isDeclarationFile) continue;
    if (source.parseDiagnostics.length) throw new Error(`Source parser rejected ${commit}:${path}`);
    inspected += 1;
    visit(source, (node) => {
      const site = () =>
        `frontend/${path}:${lineOf(node)}:${source.getLineAndCharacterOfPosition(node.getStart(source)).character + 1}`;
      if (ts.isCallExpression(node)) {
        members.get(checker.getResolvedSignature(node)?.getDeclaration())?.calls.push(site());
      }
      if (ts.isPropertyAccessExpression(node) && !(ts.isCallExpression(node.parent) && node.parent.expression === node)) {
        const declarations = checker.getSymbolAtLocation(node.name)?.getDeclarations() ?? [];
        const related = new Set(declarations.map((declaration) => members.get(declaration)).filter(Boolean));
        for (const method of related) method.references.push(site());
      }
    });
  }
  const methods = [...members.values()].sort((left, right) => left.name.localeCompare(right.name, 'en'));
  const byName = new Map(methods.map((member) => [member.name, member]));
  for (const member of methods) {
    member.calls.sort();
    member.references.sort();
    member.delegates_to.sort();
    const reachable = new Set([member.name]);
    const effective = new Set();
    for (const name of reachable) {
      const target = byName.get(name);
      for (const call of target.transport) for (const route of call.routes) effective.add(route);
      for (const delegate of target.delegates_to) reachable.add(delegate);
    }
    member.effective_routes = [...effective].sort();
  }
  const withConsumers = methods.filter((member) => member.calls.length || member.references.length);
  const consumersByRoute = new Map();
  for (const member of withConsumers) {
    for (const route of member.effective_routes) {
      if (!consumersByRoute.has(route)) consumersByRoute.set(route, []);
      consumersByRoute.get(route).push(member.name);
    }
  }
  return {
    source_commit: commit,
    modules_inspected: inspected,
    openapi_operations: installed.size,
    registered_operations: registered,
    dashboard_methods: methods.length,
    methods_with_typed_calls: methods.filter((member) => member.calls.length).length,
    methods_with_typed_references: methods.filter((member) => member.references.length).length,
    methods_with_matched_routes: withConsumers.filter((member) => member.effective_routes.length).length,
    routes_with_typed_consumers: Object.fromEntries([...consumersByRoute.keys()].sort().map((route) =>
      [route, consumersByRoute.get(route)])),
    unresolved_transport_calls: methods.reduce((total, member) => total + member.unresolved_transport.length, 0),
    methods,
  };
}

const baselinePath = 'inventory/baseline-openapi.json';
const wireEvidence = JSON.parse(readFileSync(join(root, 'inventory/r5-current-rest-wire-contracts.json')));
const baselineBytes = readFileSync(join(root, baselinePath));
const baselineBlob = createHash('sha1').update(`blob ${baselineBytes.length}\0`).update(baselineBytes).digest('hex');
if (wireEvidence.baseline_commit !== pinned || wireEvidence.baseline_snapshot_git_blob !== baselineBlob) {
  throw new Error('Baseline OpenAPI digest differs from the tagged wire evidence');
}
const baseline = JSON.parse(baselineBytes);
let installedOperations = recorded?.editions.lite.registered_operations;
if (output) {
  const serviced = readFileSync(release.openapi.path);
  if (createHash('sha256').update(serviced).digest('hex') !== release.openapi.sha256) {
    throw new Error('Installed OpenAPI digest differs from the Lineage release');
  }
  installedOperations = operations(JSON.parse(serviced));
}
const tagged = scan(pinned, operations(baseline));
const lite = scan(release.product_commit, installedOperations);
const result = {
  scope: 'Typed Dashboard API calls and method references from production frontend modules. Direct and delegated transports are matched to the installed OpenAPI method and path template. Dynamic and unmatched transports remain unresolved.',
  typescript: ts.version,
  release_evidence: releasePath,
  wheel_sha256: release.wheel.sha256,
  baseline_openapi_git_blob: baselineBlob,
  installed_openapi_sha256: release.openapi.sha256,
  editions: { tagged, lite },
};
const json = JSON.stringify(result, null, 2) + '\n';
if (output) {
  writeFileSync(output, json);
} else if (readFileSync(join(root, catalogPath), 'utf8').replaceAll('\r\n', '\n') !== json) {
  throw new Error('Dashboard API consumer evidence differs from the pinned source and installed OpenAPI');
}
console.log(JSON.stringify(Object.fromEntries(Object.entries(result.editions).map(([name, { methods, registered_operations, routes_with_typed_consumers, ...summary }]) =>
  [name, { ...summary, routes_with_typed_consumers: Object.keys(routes_with_typed_consumers).length }]))));
