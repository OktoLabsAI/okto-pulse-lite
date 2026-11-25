/** Reject changes to KEEP declarations in changed pinned frontend modules. */
import { execFileSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { declarationSignature, topLevelSymbols } from './lite_ui_symbols.mjs';

const [requestedCandidate = 'HEAD'] = process.argv.slice(2);
const root = fileURLToPath(new URL('..', import.meta.url));
const ts = createRequire(new URL('../frontend/package.json', import.meta.url))('typescript');
const printer = ts.createPrinter({ removeComments: true });
const baselineRef = 'refs/tags/upstream/community/v0.4.3';
const sourcePath = /\.(?:[cm]?[jt]s|[jt]sx)$/;

function git(...args) {
  return execFileSync('git', ['-C', root, ...args], { encoding: 'utf8', maxBuffer: 32 * 1024 * 1024 });
}

function commit(ref) {
  return git('rev-parse', '--verify', '--end-of-options', `${ref}^{commit}`).trim();
}

function sources(ref) {
  const entries = git('ls-tree', '-rz', ref, '--', 'frontend/src').split('\0').filter(Boolean);
  const files = new Map();
  for (const entry of entries) {
    const tab = entry.indexOf('\t');
    const [mode, type, blob] = entry.slice(0, tab).split(' ');
    const path = entry.slice(tab + 1);
    if (type === 'blob' && sourcePath.test(path) && (mode === '100644' || mode === '100755')) {
      files.set(path, blob);
    }
  }
  return files;
}

function declarations(path, blob) {
  const tree = ts.createSourceFile(path, git('cat-file', 'blob', blob), ts.ScriptTarget.Latest, true);
  if (tree.parseDiagnostics.length) {
    throw new Error(`TypeScript parser rejected ${path}: ${tree.parseDiagnostics[0].messageText}`);
  }
  const groups = new Map();
  for (const item of topLevelSymbols(ts, tree)) {
    const key = JSON.stringify([item.symbol, item.exported_as]);
    const id = `ui_components:community:${path}#${item.symbol}:${item.exported_as}:${item.line}`;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push({ id, signature: declarationSignature(ts, printer, tree, item) });
  }
  return groups;
}

const baseline = commit(baselineRef);
const candidate = commit(requestedCandidate);
const captures = JSON.parse(git('show', `${candidate}:inventory/ui-baseline-captures.json`));
if (baseline !== captures.baseline_commit) {
  throw new Error('The Community tag disagrees with the pinned UI inventory');
}
const coverage = JSON.parse(git('show', `${candidate}:inventory/feature-preservation-coverage.json`)).surfaces;
const candidateFiles = sources(candidate);
const differences = [];
let checkedFiles = 0;
let checkedDeclarations = 0;

for (const [path, blob] of sources(baseline)) {
  const currentBlob = candidateFiles.get(path);
  if (blob === currentBlob) continue;
  const original = declarations(path, blob);
  const current = currentBlob ? declarations(path, currentBlob) : new Map();
  let checkedFile = false;
  for (const [key, group] of original) {
    const kept = group.filter(({ id }) => {
      const entry = coverage[id];
      if (!entry) throw new Error(`Missing inventory entry: ${id}`);
      return entry.disposition === 'KEEP';
    });
    if (!kept.length) continue;
    checkedFile = true;
    checkedDeclarations += kept.length;
    const signatures = (current.get(key) ?? []).map(item => item.signature);
    if (kept.length === group.length) {
      // Keep overload order and reject appended declarations under the same
      // name when the whole original group is classified KEEP.
      if (JSON.stringify(signatures) !== JSON.stringify(kept.map(item => item.signature))) {
        differences.push(...kept.map(item => item.id));
      }
    } else {
      let from = 0;
      for (const item of kept) {
        const next = signatures.indexOf(item.signature, from);
        if (next < 0) differences.push(item.id);
        else from = next + 1;
      }
    }
  }
  checkedFiles += Number(checkedFile);
}

console.log(JSON.stringify({
  baseline, candidate, typescript: ts.version, checkedFiles, checkedDeclarations, differences,
}));
if (differences.length) {
  console.error(`Changed or missing UI declarations classified KEEP: ${differences.length}`);
  process.exitCode = 1;
}
