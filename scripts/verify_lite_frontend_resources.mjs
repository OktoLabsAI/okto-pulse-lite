/** Compare packaged diagram modules after resolving generated chunk names. */
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('..', import.meta.url));
const ts = createRequire(new URL('../frontend/package.json', import.meta.url))('typescript');
const report = 'inventory/r5-packaged-diagram-resources.json';
const baselineRoot = 'src/okto_pulse/community/frontend_dist';
const candidateRoot = 'src/pulse_lite/frontend_dist';
const contract = 'pulse-frontend-contract.json';
const [ref = 'HEAD', option, output, ...extra] = process.argv.slice(2);
if (extra.length || (option !== undefined && (option !== '--write-evidence' || !output))) {
  throw new Error('Usage: node scripts/verify_lite_frontend_resources.mjs [candidate [--write-evidence path]]');
}

function git(args, input) {
  return execFileSync('git', ['-C', root, ...args], { input, maxBuffer: 32 * 1024 * 1024 });
}

const text = (...args) => git(args).toString('utf8');
const checksum = bytes => createHash('sha256').update(bytes).digest('hex');

function loadBundle(commit, path) {
  const tree = text('rev-parse', commit + ':' + path).trim();
  const files = new Map();
  for (const item of text('ls-tree', '-rz', tree).split('\0').filter(Boolean)) {
    const tab = item.indexOf('\t');
    const [mode, kind, blob] = item.slice(0, tab).split(' ');
    assert.equal(mode, '100644');
    assert.equal(kind, 'blob');
    files.set(item.slice(tab + 1), { blob });
  }
  const inputs = [...files.values()].map(({ blob }) => blob).join('\n') + '\n';
  const blobs = git(['cat-file', '--batch'], inputs);
  let offset = 0;
  for (const file of files.values()) {
    const headerEnd = blobs.indexOf(10, offset);
    assert(headerEnd > offset, 'Missing Git blob header');
    const [oid, kind, size] = blobs.subarray(offset, headerEnd).toString().split(' ');
    assert.equal(oid, file.blob);
    assert.equal(kind, 'blob');
    const end = headerEnd + 1 + Number(size);
    assert.equal(blobs[end], 10);
    file.bytes = blobs.subarray(headerEnd + 1, end);
    offset = end + 1;
  }
  assert.equal(offset, blobs.length);

  const entries = JSON.parse(files.get(contract).bytes).files;
  const listed = new Set(entries.map(entry => entry.path));
  assert.equal(entries.length, listed.size);
  assert.deepEqual(listed, new Set([...files.keys()].filter(name => name !== contract)));
  for (const { path: name, sha256, size } of entries) {
    assert.equal(checksum(files.get(name).bytes), sha256, name);
    assert.equal(files.get(name).bytes.length, size, name);
  }
  return { tree, files, manifestEntries: entries.length };
}

function bundledImports(name, source) {
  const tree = ts.createSourceFile(name, source, ts.ScriptTarget.Latest, true, ts.ScriptKind.JS);
  assert.equal(tree.parseDiagnostics.length, 0, name);
  const imports = [];
  function visit(node) {
    let specifier;
    if (ts.isImportDeclaration(node) || ts.isExportDeclaration(node)) {
      specifier = node.moduleSpecifier;
    } else if (ts.isCallExpression(node) && node.expression.kind === ts.SyntaxKind.ImportKeyword) {
      [specifier] = node.arguments;
    }
    if (specifier && (ts.isStringLiteral(specifier) || ts.isNoSubstitutionTemplateLiteral(specifier))
        && /^\.\/[A-Za-z0-9_.-]+\.js$/.test(specifier.text)) {
      const start = specifier.getStart(tree) + 1;
      const end = specifier.end - 1;
      assert.equal(source.slice(start, end), specifier.text);
      imports.push({ path: 'assets/' + specifier.text.slice(2), start, end });
    }
    ts.forEachChild(node, visit);
  }
  visit(tree);
  return imports;
}

function reachableImports(files) {
  const html = files.get('index.html').bytes.toString('utf8');
  const pending = [...html.matchAll(/<script\b[^>]*\bsrc="\/?(assets\/[^"]+\.js)"/g)].map(match => match[1]);
  assert(pending.length > 0, 'Missing bundled HTML entrypoint');
  const graph = new Map();
  while (pending.length) {
    const name = pending.pop();
    if (graph.has(name)) continue;
    assert(files.has(name), 'Missing bundled import ' + name);
    const imports = bundledImports(name, files.get(name).bytes.toString('utf8'));
    graph.set(name, imports);
    pending.push(...imports.map(item => item.path));
  }
  return graph;
}

const logicalName = path => path.replace(/-[A-Za-z0-9_-]{8}(?=\.js$)/, '');
const baseline = text('rev-parse', 'refs/tags/upstream/community/v0.4.3^{commit}').trim();
const candidate = text('rev-parse', '--verify', '--end-of-options', ref + '^{commit}').trim();
const original = loadBundle(baseline, baselineRoot);
const current = loadBundle(candidate, candidateRoot);
const originalGraph = reachableImports(original.files);
const currentGraph = reachableImports(current.files);
const byLogicalName = new Map();
for (const path of currentGraph.keys()) {
  const key = logicalName(path);
  assert(!byLogicalName.has(key), 'Ambiguous bundled import purpose ' + key);
  byLogicalName.set(key, path);
}

const coverage = JSON.parse(text('show', candidate + ':inventory/feature-preservation-coverage.json')).surfaces;
const prefix = 'resource_candidates:community:' + baselineRoot + '/';
const resources = {};
for (const [id, entry] of Object.entries(coverage)) {
  if (!id.startsWith(prefix + 'assets/') || !id.endsWith('.js')) continue;
  assert.equal(entry.disposition, 'KEEP', id);
  const oldName = id.slice(prefix.length);
  const newName = byLogicalName.get(logicalName(oldName));
  assert(originalGraph.has(oldName) && newName, 'Missing reachable diagram module ' + id);

  const old = original.files.get(oldName);
  const next = current.files.get(newName);
  const rebindings = {};
  let normalized = old.bytes.toString('utf8');
  for (const { path, start, end } of [...originalGraph.get(oldName)].reverse()) {
    const target = byLogicalName.get(logicalName(path));
    assert(target, 'Missing replacement for imported asset ' + path);
    if (target !== path) {
      rebindings[path] = target;
      const replacement = './' + target.slice('assets/'.length);
      normalized = normalized.slice(0, start) + replacement + normalized.slice(end);
    }
  }
  assert(Buffer.from(normalized, 'utf8').equals(next.bytes), 'Changed diagram module ' + id);
  resources[id] = {
    baseline: { path: oldName, git_blob: old.blob, sha256: checksum(old.bytes) },
    candidate: { path: newName, git_blob: next.blob, sha256: checksum(next.bytes) },
    import_rebindings: rebindings,
  };
}
assert(Object.keys(resources).length > 0, 'Missing diagram resource inventory');

const evidence = {
  baseline_commit: baseline,
  typescript: ts.version,
  baseline_bundle_git_tree: original.tree,
  candidate_bundle_git_tree: current.tree,
  manifest_entries: { baseline: original.manifestEntries, lite: current.manifestEntries },
  resources,
};
if (output) {
  writeFileSync(output, JSON.stringify(evidence, null, 2) + '\n', 'utf8');
} else {
  const saved = JSON.parse(text('show', candidate + ':' + report));
  assert.deepEqual(saved.source, evidence, 'Packaged diagram source evidence differs from the Git bundle comparison');
}
console.log(JSON.stringify({ modules: Object.keys(resources).length, entries: evidence.manifest_entries }));
