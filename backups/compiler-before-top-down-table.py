import sys
from pathlib import Path


# Grammar and predictive parsing table. Each row gives the next token(s)
# that select a production, followed by the right-hand side of that rule.
# An empty right-hand side means epsilon.
RULES = {
    "Program": [("int float id for $", "Statements")],
    "Statements": [("int float id for", "Statement Statements"), ("} $", "")],
    "Statement": [("int float", "Declaration ;"), ("id", "Assignment ;"), ("for", "For")],
    "Declaration": [("int float", "Type DeclaredName Initializer")],
    "Type": [("int", "int"), ("float", "float")],
    "DeclaredName": [("id", "id")],
    "UsedName": [("id", "id")],
    "Initializer": [("=", "= Expression"), (";", "")],
    "Assignment": [("id", "UsedName = Expression")],
    "For": [("for", "for ( ForStart ; Condition ; Update ) { Statements }")],
    "ForStart": [("int float", "Declaration"), ("id", "Assignment")],
    "Condition": [("id num ( + -", "Expression Relation Expression")],
    "Relation": [("<", "<"), ("<=", "<="), (">", ">"), (">=", ">="), ("==", "=="), ("!=", "!=")],
    "Update": [("id", "UsedName UpdateTail")],
    "UpdateTail": [("=", "= Expression"), ("++", "++"), ("--", "--")],
    "Expression": [("id num ( + -", "Term ExpressionTail")],
    "ExpressionTail": [("+", "+ Term ExpressionTail"), ("-", "- Term ExpressionTail"),
                       ("; ) < <= > >= == !=", "")],
    "Term": [("id num ( + -", "Factor TermTail")],
    "TermTail": [("*", "* Factor TermTail"), ("/", "/ Factor TermTail"),
                 ("%", "% Factor TermTail"), ("+ - ; ) < <= > >= == !=", "")],
    "Factor": [("id", "UsedName"), ("num", "num"), ("(", "( Expression )"),
               ("+", "+ Factor"), ("-", "- Factor")],
}


def scan(source):
    """Phase 1. Read characters and make (kind, text, line, column) tokens."""
    tokens = []
    errors = []
    keywords = ("int", "float", "for")
    pairs = ("++", "--", "<=", ">=", "==", "!=")

    for line_number, line in enumerate(source.split("\n"), start=1):
        position = 0
        while position < len(line):
            char = line[position]
            pair = line[position:position + 2]
            start = position
            column = start + 1

            if char.isspace():
                position += 1
                continue
            if pair == "//":
                break

            if char.isalpha() or char == "_":
                position += 1
                while position < len(line) and (line[position].isalnum() or line[position] == "_"):
                    position += 1
                word = line[start:position]
                kind = "id"
                if word in keywords:
                    kind = word
                tokens.append((kind, word, line_number, column))
            elif char.isdecimal() or char == ".":
                while position < len(line) and (line[position].isalnum() or line[position] in "._"):
                    position += 1
                number = line[start:position]
                if not number.replace(".", "").isdecimal() or number.count(".") > 1:
                    errors.append(f"Malformed number {number!r} at line {line_number}, column {column}.")
                else:
                    tokens.append(("num", number, line_number, column))
            elif pair in pairs:
                tokens.append((pair, pair, line_number, column))
                position += 2
            elif char in "+-*/%=<>(){};":
                tokens.append((char, char, line_number, column))
                position += 1
            else:
                errors.append(f"Invalid character {char!r} at line {line_number}, column {column}.")
                position += 1

    tokens.append(("$", "end of file", line_number, len(line) + 1))
    return tokens, errors


def parse(tokens):
    """Phase 2. Expand the leftmost nonterminal and match tokens in order."""
    stack = ["$", "Program"]
    position = 0
    steps = []
    names = []

    while stack:
        symbol = stack.pop()
        kind, text, line, column = tokens[position]
        if symbol in RULES:
            production = None
            for choices, rule in RULES[symbol]:
                if kind in choices.split():
                    production = rule
                    break
            if production is None:
                return steps, [], f"Unexpected {text!r} in {symbol} at line {line}, column {column}."

            steps.append(f"{symbol} -> {production or 'epsilon'}")
            stack.extend(reversed(production.split()))

            # The grammar puts the type directly before a declared name.
            if symbol == "DeclaredName":
                declared_type = tokens[position - 1][1]
                names.append((text, declared_type, line, column))
            elif symbol == "UsedName":
                names.append((text, None, line, column))
        elif symbol == kind:
            position += 1
        else:
            return steps, [], f"Expected {symbol!r}, found {text!r} at line {line}, column {column}."

    return steps, names, None


def check_variables(names):
    """Phase 3. Report an identifier used before its declaration."""
    symbol_table = {}
    errors = []

    for name, declared_type, line, column in names:
        if declared_type is not None:
            symbol_table[name] = (declared_type, line, column)
        elif name not in symbol_table:
            errors.append(f"Undeclared variable {name!r} at line {line}, column {column}.")

    return symbol_table, errors


def compile_source(source):
    print("\nPhase 1 - Lexical analysis")
    tokens, lexical_errors = scan(source)
    for kind, text, line, column in tokens:
        if kind != "$":
            print(f"{line}:{column}  {kind:<6} {text}")
    if lexical_errors:
        for error in lexical_errors:
            print(f"Lexical error: {error}")
        return 1

    print("\nPhase 2 - Syntax analysis")
    steps, names, syntax_error = parse(tokens)
    for step in steps:
        print(step)
    if syntax_error:
        print(f"Syntax error: {syntax_error}")
        return 1
    print("Syntax accepted.")

    print("\nPhase 3 - Undeclared-variable check")
    symbol_table, semantic_errors = check_variables(names)
    print("Symbol table")
    for name, (declared_type, line, column) in symbol_table.items():
        print(f"{name:<12} {declared_type:<6} declared at {line}:{column}")
    if semantic_errors:
        for error in semantic_errors:
            print(f"Semantic error: {error}")
        return 1
    print("No undeclared variables. Program accepted.")
    return 0


def main():
    if len(sys.argv) > 2:
        print("Usage: python compiler.py [source-file]")
        return 2

    source_path = Path(__file__).parent / "examples" / "valid_for.c"
    if len(sys.argv) == 2:
        source_path = Path(sys.argv[1])
    try:
        source = source_path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as error:
        print(f"Could not read {source_path}: {error}")
        return 2

    print(f"Source: {source_path}")
    print(source.rstrip())
    return compile_source(source)


if __name__ == "__main__":
    sys.exit(main())
