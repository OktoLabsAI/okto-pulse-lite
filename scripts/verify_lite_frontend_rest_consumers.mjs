/** Match production frontend transports and typed Dashboard callers to installed REST routes. */
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { topLevelSymbols } from './lite_ui_symbols.mjs';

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
function scan(commit, registered, repository) {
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

  function bindArguments(declaration, call, bindings) {
    const bound = new Map(bindings);
    declaration.parameters.forEach((parameter, index) => bound.set(
      checker.getSymbolAtLocation(parameter.name), call.arguments[index] ?? parameter.initializer,
    ));
    return bound;
  }

  function literalPaths(node, active = new Set(), bindings = null) {
    if (!node || active.has(node)) return null;
    active.add(node);
    try {
      if (ts.isStringLiteralLike(node)) return [node.text.split('?')[0]];
      const recurse = (expression) => literalPaths(expression, active, bindings);
      if (ts.isParenthesizedExpression(node) || ts.isAsExpression(node)) return recurse(node.expression);
      if (ts.isCallExpression(node)) {
        const called = checker.getResolvedSignature(node)?.getDeclaration();
        if (called?.getSourceFile() === api && ts.isFunctionDeclaration(called)) {
          return recurse(oneReturn(called));
        }
        if (bindings && called?.getSourceFile() === node.getSourceFile() && ts.isFunctionDeclaration(called)) {
          return literalPaths(oneReturn(called), active, bindArguments(called, node, bindings));
        }
      }
      if (ts.isConditionalExpression(node)) {
        const left = recurse(node.whenTrue);
        const right = recurse(node.whenFalse);
        return left && right && [...left, ...right];
      }
      if (ts.isIdentifier(node)) {
        const symbol = checker.getSymbolAtLocation(node);
        if (bindings?.has(symbol)) return recurse(bindings.get(symbol));
        const value = symbol?.valueDeclaration;
        if (value && ts.isVariableDeclaration(value) && value.parent.flags & ts.NodeFlags.Const) {
          return recurse(value.initializer);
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
            return recurse(property?.initializer);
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
          const literal = stringTypes(span.expression) || recurse(span.expression);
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

  function siteOf(node) {
    const source = node.getSourceFile();
    const start = source.getLineAndCharacterOfPosition(node.getStart(source));
    return `frontend/${sourcePath(source.fileName)}:${start.line + 1}:${start.character + 1}`;
  }

  const declarationBySite = new Map();
  const declarationsByModule = new Map();
  function consumerSite(node) {
    const site = siteOf(node);
    if (declarationBySite.has(site)) return site;
    const source = node.getSourceFile();
    const path = `frontend/${sourcePath(source.fileName)}`;
    if (!declarationsByModule.has(source)) {
      const declarations = topLevelSymbols(ts, source).map(({ node, symbol, exported_as, line }) =>
        [node, `ui_components:${repository}:${path}#${symbol}:${exported_as}:${line}`]);
      declarationsByModule.set(source, new Map(declarations));
    }
    const declarations = declarationsByModule.get(source);
    let declaration = `ui_components:${repository}:${path}#<module>::1`;
    for (let owner = node; owner !== source; owner = owner.parent) {
      if (declarations.has(owner)) {
        declaration = declarations.get(owner);
        break;
      }
    }
    declarationBySite.set(site, declaration);
    return site;
  }

  function uiRouteDependencies(methods, auxiliary) {
    const dependencies = new Map();
    const add = (site, routes) => {
      const declaration = declarationBySite.get(site);
      if (!declaration || !routes.length) throw new Error(`Missing REST dependency for ${site}`);
      if (!dependencies.has(declaration)) dependencies.set(declaration, { operations: new Set(), sites: new Set() });
      const binding = dependencies.get(declaration);
      binding.sites.add(site);
      for (const route of routes) binding.operations.add(route);
    };
    for (const member of methods) {
      if (member.effective_routes.length) {
        for (const site of [...member.calls, ...member.references]) add(site, member.effective_routes);
      }
    }
    for (const { chain, operations } of auxiliary.resolved) {
      for (const site of chain) add(site, operations);
    }
    return Object.fromEntries([...dependencies.keys()].sort().map((id) => {
      const { operations, sites } = dependencies.get(id);
      return [id, { operations: [...operations].sort(), sites: [...sites].sort() }];
    }));
  }

  function directTransport(declaration) {
    if (!declaration?.name) return null;
    const path = sourcePath(declaration.getSourceFile().fileName);
    const name = declaration.name.getText();
    if (name === 'fetch' && path.endsWith('/typescript/lib/lib.dom.d.ts')) return 'browser';
    if (!['fetch', 'fetchJson'].includes(name)) return null;
    const owner = declaration.parent.name?.getText();
    if ((path === 'src/lib/authFetch.ts' && owner === 'AuthenticatedFetch')
        || (path === 'src/services/policy-governance-api.ts' && owner === 'PolicyGovernanceTransport')
        || (path === 'src/services/research-decisions-api.ts' && owner === 'ResearchDecisionTransport')) return 'api';
    return null;
  }

  // Resolve a forwarding client's RequestInit in spread order. An unresolved
  // spread may set method, unless a later literal method overrides it.
  function forwardedMethod(options, bindings, seen = new Set()) {
    if (!options) return undefined;
    if (seen.has(options)) return null;
    seen.add(options);
    if (ts.isIdentifier(options)) {
      const symbol = checker.getSymbolAtLocation(options);
      return bindings.has(symbol) ? forwardedMethod(bindings.get(symbol), bindings, seen) : null;
    }
    if (!ts.isObjectLiteralExpression(options)) return null;
    let method;
    for (const property of options.properties) {
      if (ts.isSpreadAssignment(property)) {
        const spread = forwardedMethod(property.expression, bindings, new Set(seen));
        if (spread !== undefined) method = spread;
        continue;
      }
      if (ts.isComputedPropertyName(property.name)) {
        method = null;
      } else if ((ts.isIdentifier(property.name) || ts.isStringLiteralLike(property.name))
          && property.name.text === 'method') {
        method = ts.isPropertyAssignment(property) && ts.isStringLiteralLike(property.initializer)
          ? property.initializer.text : null;
      }
    }
    return method;
  }

  function callableOwner(node) {
    for (let owner = node.parent; owner; owner = owner.parent) {
      if (ts.isFunctionDeclaration(owner) || ts.isFunctionExpression(owner) || ts.isArrowFunction(owner)
          || ts.isMethodDeclaration(owner)) return owner;
    }
    return null;
  }

  function resolveOutsideDashboard(transports, callers) {
    const resolved = [];
    const unresolved = [];
    const outsideApi = [];
    for (const { node, transport } of transports) {
      const origin = consumerSite(node);
      const owner = callableOwner(node);
      const start = { bindings: new Map(), chain: [origin], visited: new Set([node]), owner };
      const queue = [start];
      for (const context of queue) {
        const paths = literalPaths(node.arguments[0], new Set(), context.bindings)?.map((path) => path.split('?')[0]);
        const forwarded = forwardedMethod(node.arguments[1], context.bindings);
        const method = forwarded === undefined ? 'GET' : forwarded;
        const trace = { transport, chain: context.chain };
        const apiPaths = transport === 'api'
          ? paths?.map((path) => path.startsWith('/api/') ? path : path.startsWith('/') ? '/api/v1' + path : path)
          : paths;
        if (method && apiPaths?.every((path) => path.startsWith('/api/'))) {
          const matches = apiPaths.map((path) => matchRoute(installed, method, path));
          const operations = [...new Set(matches.filter(Boolean))].sort();
          if (operations.length) resolved.push({ ...trace, operations });
          const missing = apiPaths.filter((_, i) => !matches[i]);
          if (missing.length) unresolved.push({ ...trace, reason: 'unmatched_openapi', method, paths: missing });
          continue;
        }
        if (apiPaths?.every((path) => path.startsWith('/') && !path.startsWith('/api/'))) {
          outsideApi.push({ ...trace, paths: [...new Set(apiPaths)].sort() });
          continue;
        }
        const sites = (callers.get(context.owner) ?? []).filter((call) => !context.visited.has(call));
        if (sites.length && context.chain.length < 5) {
          for (const call of sites) {
            queue.push({
              bindings: bindArguments(context.owner, call, context.bindings),
              chain: [...context.chain, consumerSite(call)],
              visited: new Set([...context.visited, call]),
              owner: callableOwner(call),
            });
          }
        } else {
          unresolved.push({ ...trace, reason: method ? 'unresolved_path' : 'unresolved_method',
            method, paths: apiPaths ?? null });
        }
      }
    }
    const routes = [...new Set(resolved.flatMap((entry) => entry.operations))].sort();
    const paths = [...new Set(resolved.flatMap(({ chain }) => chain.map((site) => site.replace(/:\d+:\d+$/, ''))))].sort();
    const moduleBlobs = Object.fromEntries(paths.map((path) => {
      const bytes = Buffer.from(sources.get(path.slice('frontend/'.length)));
      return [path, createHash('sha1').update(`blob ${bytes.length}\0`).update(bytes).digest('hex')];
    }));
    return { direct_transport_sites: transports.length, routes, resolved, unresolved, outside_api: outsideApi,
      module_blobs: moduleBlobs };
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
  const auxiliaryTransports = [];
  const callers = new Map();
  for (const source of program.getSourceFiles()) {
    const path = sourcePath(source.fileName);
    if (!sources.has(path) || testPath.test(path) || source === api || source.isDeclarationFile) continue;
    if (source.parseDiagnostics.length) throw new Error(`Source parser rejected ${commit}:${path}`);
    inspected += 1;
    visit(source, (node) => {
      if (ts.isCallExpression(node)) {
        const declaration = checker.getResolvedSignature(node)?.getDeclaration();
        members.get(declaration)?.calls.push(consumerSite(node));
        if (declaration) {
          if (!callers.has(declaration)) callers.set(declaration, []);
          callers.get(declaration).push(node);
        }
        const transport = path !== 'src/lib/authFetch.ts' && directTransport(declaration);
        if (transport) auxiliaryTransports.push({ node, transport });
      }
      if (ts.isPropertyAccessExpression(node) && !(ts.isCallExpression(node.parent) && node.parent.expression === node)) {
        const declarations = checker.getSymbolAtLocation(node.name)?.getDeclarations() ?? [];
        const related = new Set(declarations.map((declaration) => members.get(declaration)).filter(Boolean));
        for (const method of related) method.references.push(consumerSite(node));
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
  const auxiliary = resolveOutsideDashboard(auxiliaryTransports, callers);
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
    outside_dashboard: auxiliary,
    ui_route_dependencies: uiRouteDependencies(methods, auxiliary),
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
const tagged = scan(pinned, operations(baseline), 'community');
const lite = scan(release.product_commit, installedOperations, 'lite');
const result = {
  scope: 'Typed Dashboard API consumers and auxiliary browser and authenticated REST transports from non-test frontend source. Direct and delegated calls are matched to the installed OpenAPI method and path template. The UI index assigns each site to its enclosing inventoried declaration, falling back to the module record. Runtime reachability is outside this source comparison.',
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
console.log(JSON.stringify(Object.fromEntries(Object.entries(result.editions).map(
  ([name, { methods, registered_operations, routes_with_typed_consumers, outside_dashboard, ui_route_dependencies, ...summary }]) =>
    [name, { ...summary, routes_with_typed_consumers: Object.keys(routes_with_typed_consumers).length,
      auxiliary_transport_sites: outside_dashboard.direct_transport_sites,
      auxiliary_routes: outside_dashboard.routes.length, unbound_auxiliary_calls: outside_dashboard.unresolved.length,
      ui_declarations_with_typed_routes: Object.keys(ui_route_dependencies).length }],
))));
