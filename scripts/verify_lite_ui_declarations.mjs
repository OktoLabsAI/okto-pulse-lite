/** Reject changes to KEEP declarations in changed pinned frontend modules. */
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { declarationSignature, topLevelSymbols } from './lite_ui_symbols.mjs';
import { navigationEntries } from './lite_ui_navigation.mjs';

const [requestedCandidate = 'HEAD', option, output, ...extra] = process.argv.slice(2);
if (extra.length || (option !== undefined && (!['--write-evidence', '--write-navigation'].includes(option) || !output))) {
  throw new Error('Usage: node scripts/verify_lite_ui_declarations.mjs [candidate [--write-evidence|--write-navigation path]]');
}
const root = fileURLToPath(new URL('..', import.meta.url));
const ts = createRequire(new URL('../frontend/package.json', import.meta.url))('typescript');
const printer = ts.createPrinter({ removeComments: true });
const baselineRef = 'refs/tags/upstream/community/v0.4.3';
const sourcePath = /\.(?:[cm]?[jt]s|[jt]sx)$/;
const evidencePath = 'inventory/r5-ui-declaration-source-evidence.json';
const absencePath = 'inventory/r5-ui-declaration-absences.json';
const navigationPath = 'inventory/r5-ui-navigation-inventory.json';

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

function source(path, blob) {
  const tree = ts.createSourceFile(path, git('cat-file', 'blob', blob), ts.ScriptTarget.Latest, true);
  if (tree.parseDiagnostics.length) {
    throw new Error(`TypeScript parser rejected ${path}: ${tree.parseDiagnostics[0].messageText}`);
  }
  return tree;
}

function declarations(path, tree) {
  const groups = new Map();
  for (const item of topLevelSymbols(ts, tree)) {
    const key = JSON.stringify([item.symbol, item.exported_as]);
    const id = `ui_components:community:${path}#${item.symbol}:${item.exported_as}:${item.line}`;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push({ id, ...item, signature: declarationSignature(ts, printer, tree, item) });
  }
  return groups;
}

function moduleSignature(tree, groups, mutable) {
  const exempt = new Map();
  for (const key of mutable) {
    for (const { node, owner } of groups.get(key) ?? []) {
      // Only a declaration that owns the entire statement can exempt it.
      // A single binding or export specifier cannot exempt its neighbors.
      if (node === owner) exempt.set(owner, [key, node.kind]);
    }
  }
  return JSON.stringify(tree.statements
    .map(statement => exempt.get(statement) ?? printer.printNode(ts.EmitHint.Unspecified, statement, tree)));
}

const baseline = commit(baselineRef);
const candidate = commit(requestedCandidate);
const baselineFiles = sources(baseline);
const candidateFiles = sources(candidate);
const { definitions: baselineDefinitions, ...baselineNavigation } = navigationEntries(ts, baselineFiles, source);
const { definitions: candidateDefinitions, ...candidateNavigation } = navigationEntries(ts, candidateFiles, source);
if (JSON.stringify(baselineNavigation) !== JSON.stringify(candidateNavigation)) {
  throw new Error('A pinned SPA route or SDLC tab changed its navigation binding');
}
const navigation = {
  baseline, typescript: ts.version,
  baseline_definitions: baselineDefinitions, candidate_definitions: candidateDefinitions,
  ...baselineNavigation,
};
if (option === '--write-navigation') {
  writeFileSync(output, JSON.stringify(navigation, null, 2) + '\n', 'utf8');
  process.exit(0);
}
if (git('ls-tree', candidate, '--', navigationPath).trim()) {
  const recorded = JSON.parse(git('show', `${candidate}:${navigationPath}`));
  if (JSON.stringify(recorded) !== JSON.stringify(navigation)) {
    throw new Error('The recorded UI navigation inventory differs from the pinned and candidate source comparison');
  }
}
const captures = JSON.parse(git('show', `${candidate}:inventory/ui-baseline-captures.json`));
if (baseline !== captures.baseline_commit) {
  throw new Error('The Community tag disagrees with the pinned UI inventory');
}
const coverage = JSON.parse(git('show', `${candidate}:inventory/feature-preservation-coverage.json`)).surfaces;
const differences = [];
const absentDeclarations = new Set();
const files = {};
let checkedFiles = 0;
let checkedDeclarations = 0;
let checkedModules = 0;

for (const [path, blob] of baselineFiles) {
  const currentBlob = candidateFiles.get(path);
  if (blob === currentBlob) continue;
  const baselineTree = source(path, blob);
  const currentTree = currentBlob ? source(path, currentBlob) : undefined;
  const original = declarations(path, baselineTree);
  const current = currentTree ? declarations(path, currentTree) : new Map();
  const matched = {};
  const mutable = [];
  const record = ({ id, signature }) => {
    matched[id] = createHash('sha256').update(signature).digest('hex');
  };
  let checkedFile = false;
  for (const [key, group] of original) {
    if (!current.has(key)) {
      for (const { id } of group) absentDeclarations.add(id);
    }
    const kept = group.filter(({ id }) => {
      const entry = coverage[id];
      if (!entry) throw new Error(`Missing inventory entry: ${id}`);
      return entry.disposition === 'KEEP';
    });
    if (!kept.length) {
      mutable.push(key);
      continue;
    }
    checkedFile = true;
    checkedDeclarations += kept.length;
    const signatures = (current.get(key) ?? []).map(item => item.signature);
    if (kept.length === group.length) {
      // Keep overload order and reject appended declarations under the same
      // name when the whole original group is classified KEEP.
      if (JSON.stringify(signatures) !== JSON.stringify(kept.map(item => item.signature))) {
        differences.push(...kept.map(item => item.id));
      } else {
        kept.forEach(record);
      }
    } else {
      let from = 0;
      for (const item of kept) {
        const next = signatures.indexOf(item.signature, from);
        if (next < 0) {
          differences.push(item.id);
        } else {
          record(item);
          from = next + 1;
        }
      }
    }
  }
  const evidence = { baseline_blob: blob, candidate_blob: currentBlob, declarations: matched };
  const moduleId = `ui_components:community:${path}#<module>::1`;
  const moduleEntry = coverage[moduleId];
  if (!moduleEntry) throw new Error(`Missing inventory entry: ${moduleId}`);
  if (moduleEntry.disposition === 'KEEP') {
    const signature = moduleSignature(baselineTree, original, mutable);
    if (!currentTree || moduleSignature(currentTree, current, mutable) !== signature) {
      differences.push(moduleId);
    } else {
      evidence.module = { id: moduleId, digest: createHash('sha256').update(signature).digest('hex') };
    }
    checkedModules += 1;
  }
  if (checkedFile || evidence.module) {
    checkedFiles += 1;
    files[path] = evidence;
  }
}

const reviewed = JSON.parse(git('show', `${candidate}:${absencePath}`));
if (reviewed.baseline !== baseline) {
  throw new Error('The UI declaration absence review must use the pinned Community tag');
}
const reviewedAbsences = new Set(reviewed.groups.flatMap(group => group.declarations));
const unreviewed = [...absentDeclarations].filter(id => !reviewedAbsences.has(id));
const stale = [...reviewedAbsences].filter(id => !absentDeclarations.has(id));
const keptAbsences = [...reviewedAbsences].filter(id => coverage[id]?.disposition === 'KEEP');
if (unreviewed.length || stale.length || keptAbsences.length) {
  throw new Error(JSON.stringify({ unreviewedAbsences: unreviewed, staleAbsenceReviews: stale, missingKeepDeclarations: keptAbsences }));
}

console.log(JSON.stringify({
  baseline, candidate, typescript: ts.version, checkedFiles, checkedDeclarations, checkedModules,
  reviewedAbsences: reviewedAbsences.size, differences,
}));
if (differences.length) {
  console.error(`Changed or missing UI declarations or modules classified KEEP: ${differences.length}`);
  process.exitCode = 1;
} else {
  const evidence = {
    baseline,
    typescript: ts.version,
    checked_files: checkedFiles,
    checked_declarations: checkedDeclarations,
    checked_modules: checkedModules,
    scope: 'Matched KEEP declarations and, for modules classified KEEP, the ordered top-level syntax outside approved standalone declarations. Digests exclude comments.',
    files,
  };
  if (output) {
    writeFileSync(output, JSON.stringify(evidence, null, 2) + '\n', 'utf8');
  } else if (git('ls-tree', candidate, '--', evidencePath).trim()) {
    const recorded = JSON.parse(git('show', `${candidate}:${evidencePath}`));
    if (JSON.stringify(recorded) !== JSON.stringify(evidence)) {
      throw new Error('The recorded UI declaration evidence differs from the pinned source comparison');
    }
  }
}
