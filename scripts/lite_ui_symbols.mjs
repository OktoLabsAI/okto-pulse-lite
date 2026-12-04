export function topLevelSymbols(ts, tree) {
  const declarations = [];
  const hasModifier = (node, kind) => node.modifiers?.some(modifier => modifier.kind === kind);

  function add(node, owner, symbol, exportedAs) {
    const line = tree.getLineAndCharacterOfPosition(node.getStart(tree)).line + 1;
    declarations.push({ symbol, exported_as: exportedAs, line, node, owner });
  }

  function addNamed(node, owner, name) {
    const exported = hasModifier(owner, ts.SyntaxKind.ExportKeyword);
    const alias = hasModifier(owner, ts.SyntaxKind.DefaultKeyword) ? 'default' : exported ? name : '';
    if (exported || (/^[A-Z]/.test(name) && /\.[jt]sx$/.test(tree.fileName))) {
      add(node, owner, name, alias);
    }
  }

  for (const statement of tree.statements) {
    if (ts.isVariableStatement(statement)) {
      for (const declaration of statement.declarationList.declarations) {
        addNamed(declaration, statement, declaration.name.getText(tree));
      }
    } else if (ts.isExportDeclaration(statement) || ts.isExportAssignment(statement)) {
      const clause = statement.exportClause;
      if (clause && ts.isNamedExports(clause)) {
        for (const specifier of clause.elements) {
          add(specifier, statement, (specifier.propertyName ?? specifier.name).text, specifier.name.text);
        }
      } else {
        const name = statement.expression?.getText(tree) ?? clause?.getText(tree) ?? '*';
        add(statement, statement, name, ts.isExportAssignment(statement) ? 'default' : '*');
      }
    } else if (statement.name && ts.isIdentifier(statement.name)) {
      addNamed(statement, statement, statement.name.text);
    } else if (hasModifier(statement, ts.SyntaxKind.DefaultKeyword)) {
      add(statement, statement, 'default', 'default');
    }
  }
  return declarations;
}

export function declarationSignature(ts, printer, tree, { node, owner }) {
  const print = part => part && printer.printNode(ts.EmitHint.Unspecified, part, tree);
  if (ts.isVariableDeclaration(node)) {
    return JSON.stringify([
      owner.modifiers?.map(print),
      owner.declarationList.flags & ts.NodeFlags.BlockScoped,
      print(node),
    ]);
  }
  if (ts.isExportSpecifier(node)) {
    // A re-export can change its source or become type-only while retaining
    // the same local name and export alias.
    return JSON.stringify([
      owner.isTypeOnly, print(owner.moduleSpecifier), print(owner.attributes), print(node),
    ]);
  }
  return print(node);
}
