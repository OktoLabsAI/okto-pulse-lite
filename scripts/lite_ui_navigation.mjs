/** Extract the SPA route and SDLC tab destinations from the frontend syntax. */
import { posix } from 'node:path';
import { topLevelSymbols } from './lite_ui_symbols.mjs';

const APP = 'frontend/src/App.tsx';
const MAIN = 'frontend/src/main.tsx';
const STAGES = 'frontend/src/components/board/BoardStageContent.tsx';

export function navigationEntries(ts, files, parseSource) {
  const definitions = {};
  const trees = new Map();
  const printer = ts.createPrinter({ removeComments: true });

  function read(path) {
    if (!trees.has(path)) {
      const blob = files.get(path);
      if (!blob) throw new Error(`Navigation source missing: ${path}`);
      definitions[path] = blob;
      trees.set(path, parseSource(path, blob));
    }
    return trees.get(path);
  }

  function matching(root, predicate) {
    const matches = [];
    function visit(node) {
      if (predicate(node)) matches.push(node);
      ts.forEachChild(node, visit);
    }
    visit(root);
    return matches;
  }

  function unique(items, description) {
    if (items.length !== 1) throw new Error(`Expected one ${description}, got ${items.length}`);
    return items[0];
  }

  function resolve(path, specifier) {
    const base = specifier.startsWith('@/') ? `frontend/src/${specifier.slice(2)}`
      : posix.join(posix.dirname(path), specifier);
    const target = ['', '.ts', '.tsx', '/index.ts', '/index.tsx'].map(suffix => base + suffix)
      .find(candidate => files.has(candidate));
    if (!target) throw new Error(`Cannot resolve navigation import ${path} -> ${specifier}`);
    return target;
  }

  function destination(path, local) {
    const bindings = [];
    for (const statement of read(path).statements.filter(ts.isImportDeclaration)) {
      const clause = statement.importClause;
      if (!clause || clause.isTypeOnly) continue;
      if (clause.name?.text === local) bindings.push([statement.moduleSpecifier.text, 'default']);
      if (clause.namedBindings && ts.isNamedImports(clause.namedBindings)) {
        for (const item of clause.namedBindings.elements) {
          if (!item.isTypeOnly && item.name.text === local) {
            bindings.push([statement.moduleSpecifier.text, (item.propertyName ?? item.name).text]);
          }
        }
      }
    }
    const [specifier, exported] = unique(bindings, `import for ${local} in ${path}`);
    let target = resolve(path, specifier);
    let name = exported;
    const seen = new Set();
    while (!seen.has(target)) {
      seen.add(target);
      const forwarding = read(target).statements.filter(statement => ts.isExportDeclaration(statement)
        && !statement.isTypeOnly && statement.moduleSpecifier && statement.exportClause
        && ts.isNamedExports(statement.exportClause)).flatMap(statement => statement.exportClause.elements
        .filter(item => !item.isTypeOnly && item.name.text === name).map(item => [statement.moduleSpecifier.text, item]));
      if (!forwarding.length) {
        unique(topLevelSymbols(ts, read(target)).filter(item => item.exported_as === name),
          `component export ${name} in ${target}`);
        return { path: target, exported_as: name };
      }
      const [forwarded, item] = unique(forwarding, `re-export for ${name} in ${target}`);
      target = resolve(target, forwarded);
      name = (item.propertyName ?? item.name).text;
    }
    throw new Error(`Circular navigation re-export for ${local} in ${path}`);
  }

  const isCall = (node, name) => node && ts.isCallExpression(node) && node.expression.getText() === name;
  const isAnd = node => ts.isBinaryExpression(node) && node.operatorToken.kind === ts.SyntaxKind.AmpersandAmpersandToken;
  const isJsx = node => ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node);
  const render = node => unique(matching(node, child => isJsx(child) && /^[A-Z]/.test(child.tagName.getText())),
    `component in ${node.getSourceFile().fileName}:${node.getStart()}`).tagName.getText();
  const declaration = (tree, name) => unique(matching(tree, node => ts.isVariableDeclaration(node)
    && node.name.getText() === name), name).initializer;
  const pathCheck = node => isCall(node, 'window.location.pathname.startsWith') && ts.isStringLiteral(node.arguments[0]);
  const hasGuard = (node, name) => isAnd(node) ? hasGuard(node.left, name) || hasGuard(node.right, name)
    : ts.isIdentifier(node) && node.text === name;
  const literal = node => {
    if (!node || !ts.isStringLiteral(node)) throw new Error('Expected a navigation string literal');
    return node.text;
  };

  const app = read(APP);
  const stageView = read(STAGES);
  const history = matching(app, node => isCall(node, 'window.history.pushState')).map(node => literal(node.arguments[2]));
  const listener = unique(matching(app, node => isCall(node, 'window.addEventListener')
    && ts.isStringLiteral(node.arguments[0]) && node.arguments[0].text === 'popstate'), 'popstate listener');
  const onPopstate = declaration(app, listener.arguments[1].getText());
  if (!history.includes('/')) throw new Error('Missing return to the board in browser history');
  const mount = unique(matching(read(MAIN), node => isJsx(node) && node.tagName.getText() === 'App'), 'App mount');
  const routes = [{ path: '/', component: destination(MAIN, mount.tagName.getText()) }];
  for (const state of matching(app, node => ts.isVariableDeclaration(node) && ts.isArrayBindingPattern(node.name)
      && isCall(node.initializer, 'useState') && matching(node.initializer, pathCheck).length)) {
    const [visible, setVisible] = state.name.elements.map(item => item.getText());
    const path = literal(unique(matching(state.initializer, pathCheck), visible).arguments[0]);
    const update = unique(matching(onPopstate, node => isCall(node, setVisible)), `popstate update for ${path}`);
    if (!pathCheck(update.arguments[0]) || literal(update.arguments[0].arguments[0]) !== path || !history.includes(path)) {
      throw new Error(`Missing or inconsistent deep-link history for ${path}`);
    }
    const condition = unique(matching(app, node => isAnd(node) && hasGuard(node.left, visible)
      && matching(node.right, isJsx).length), `view for ${path}`);
    routes.push({ path, component: destination(APP, render(condition.right)),
      condition: printer.printNode(ts.EmitHint.Expression, condition.left, app) });
  }

  const tabs = declaration(app, 'STAGE_TABS');
  const defaultStage = unique(matching(app, node => ts.isVariableDeclaration(node) && ts.isArrayBindingPattern(node.name)
    && node.name.elements[0]?.getText() === 'activeTab'), 'default stage').initializer;
  const stages = tabs.elements.map(tab => {
    const field = name => literal(unique(tab.properties.filter(node => ts.isPropertyAssignment(node)
      && node.name.getText() === name), `stage ${name}`).initializer);
    const id = field('id');
    const branch = unique(matching(stageView, node => isAnd(node) && ts.isBinaryExpression(node.left)
      && node.left.operatorToken.kind === ts.SyntaxKind.EqualsEqualsEqualsToken && node.left.left.getText() === 'activeTab'
      && ts.isStringLiteral(node.left.right) && node.left.right.text === id), `panel for ${id}`);
    return { id, label: field('label'), component: destination(STAGES, render(branch.right)) };
  });
  const defaultStageId = literal(defaultStage.arguments[0]);
  unique(stages.filter(stage => stage.id === defaultStageId), `default stage ${defaultStageId}`);
  return { definitions, routes, stages, default_stage: defaultStageId };
}
