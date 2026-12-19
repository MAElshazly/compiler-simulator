"""Phase 3. Resolve names and then type-check the parser's tree."""

NUMERIC_TYPES = ("int", "float")


def walk(root):
    """Visit each node on entry and again after visiting its children."""
    stack = [(root, True)]
    while stack:
        node, entering = stack.pop()
        yield node, entering
        if entering:
            stack.append((node, False))
            stack.extend((child, True) for child in reversed(node.children))


def report(errors, token, message):
    _, _, line, column = token
    errors.append((line, column, message))


def resolve_names(program, errors):
    # Pass 1 visits declarations and uses in source order. Each scope has its
    # own dictionary, so the nearest declaration wins and a later one cannot.
    scopes = [("global", {})]
    symbols = []
    for node, entering in walk(program):
        if not entering:
            if node.symbol == "For":
                scopes.pop()
            continue

        if node.symbol == "For":
            _, _, line, column = node.children[0].token
            scopes.append((f"for@{line}:{column}", {}))
        elif node.symbol == "{":
            _, _, line, column = node.token
            scopes.append((f"body@{line}:{column}", {}))
        elif node.symbol == "}":
            scopes.pop()
        elif node.symbol == "Declaration":
            type_node, name_node, _ = node.children
            token = name_node.children[0].token
            _, name, line, column = token
            scope, declarations = scopes[-1]
            if name in declarations:
                first = declarations[name]
                report(errors, token, f"Duplicate declaration of {name!r} in scope {scope!r} "
                                      f"(first declared at {first[3]}:{first[4]})")
            else:
                declared_type = type_node.children[0].symbol
                entry = (name, declared_type, scope, line, column)
                declarations[name] = entry
                name_node.binding = entry
                symbols.append(entry)
        elif node.symbol == "UsedName":
            token = node.children[0].token
            name = token[1]
            for _, declarations in reversed(scopes):
                if name in declarations:
                    node.binding = declarations[name]
                    break
            if node.binding is None:
                report(errors, token, f"Undeclared variable {name!r}")
    return symbols


def arithmetic_type(node, errors):
    # Expression and Term have the same shape. Fold each operator chain
    # left to right after its operands have already received their types.
    first, tail = node.children
    result = first.value_type
    while tail.children:
        operator, operand, tail = tail.children
        right = operand.value_type
        if result is None or right is None:
            result = None  # An operand already has a diagnostic.
        elif operator.symbol == "%" and (result, right) != ("int", "int"):
            report(errors, operator.token, f"Invalid operands for '%': expected int and int, got {result} and {right}")
            result = None
        elif right == "float":
            result = "float"
    return result


def check_assignment(name_node, expression, errors, operation):
    # Follow Lecture 6: int may widen to float. Implicit narrowing is an error.
    entry = name_node.binding
    if entry and entry[1] == "int" and expression.value_type == "float":
        token = name_node.children[0].token
        report(errors, token, f"Type mismatch in {operation} of {entry[0]!r}: cannot assign float to int")


def check_types(program, errors):
    # Pass 2 visits children before parents. This lets the parent use types
    # already inferred for its operands, including parenthesized expressions.
    for node, entering in walk(program):
        if entering:
            continue

        if node.symbol == "UsedName" and node.binding:
            node.value_type = node.binding[1]
        elif node.symbol == "Factor":
            first = node.children[0]
            if first.symbol == "num":
                node.value_type = "float" if "." in first.token[1] else "int"
            elif first.symbol == "UsedName":
                node.value_type = first.value_type
            else:
                # Parentheses and unary signs both preserve the operand type.
                node.value_type = node.children[1].value_type
        elif node.symbol in ("Expression", "Term"):
            node.value_type = arithmetic_type(node, errors)
        elif node.symbol == "Declaration":
            _, name_node, initializer = node.children
            if initializer.children:
                check_assignment(name_node, initializer.children[1], errors, "initializer")
        elif node.symbol == "Assignment":
            name_node, _, expression = node.children
            check_assignment(name_node, expression, errors, "assignment")
        elif node.symbol == "Update":
            name_node, tail = node.children
            if tail.children[0].symbol == "=":
                check_assignment(name_node, tail.children[1], errors, "for update")
            # ++ and -- are valid for either declared type in this subset.
            # Pass 1 already checks that the target is declared.
        elif node.symbol == "Condition":
            left, relation, right = node.children
            types = (left.value_type, right.value_type)
            if None not in types:
                if all(value_type in NUMERIC_TYPES for value_type in types):
                    node.value_type = "bool"
                else:
                    report(errors, relation.children[0].token, "Invalid for condition: expected two numeric operands")


def analyze_semantics(program):
    errors = []
    symbols = resolve_names(program, errors)
    check_types(program, errors)
    diagnostics = [f"{message} at line {line}, column {column}."
                   for line, column, message in sorted(errors, key=lambda error: error[:2])]
    return symbols, diagnostics
