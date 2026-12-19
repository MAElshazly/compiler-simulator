import sys  # Reads command-line arguments and sets the process exit status.
from itertools import zip_longest  # Aligns trace columns with different numbers of wrapped lines.
from pathlib import Path  # Locates and reads the source file.
from shutil import get_terminal_size  # Gets the terminal width for the parser trace table.
from textwrap import shorten, wrap  # Truncates the input preview and wraps long trace cells.


# Each key is a nonterminal. Each pair lists the next tokens (lookahead)
# that select the production on its right.
# In the comments, → introduces a production and | separates alternatives.
# ε is the empty production. It leaves the lookahead token unconsumed.
# id is an identifier, num is a numeric literal, and $ marks end of input.
RULES = {
    # The start rule parses the whole file as a list of statements.
    "Program": [("int float id for $", "Statements")],  # Program → Statements

    # Read statements until a closing brace or the end of input.
    "Statements": [("int float id for", "Statement Statements"), ("} $", "")],  # Statements → Statement Statements | ε

    # A type starts a declaration, an identifier starts an assignment, and for starts a loop.
    "Statement": [("int float", "Declaration ;"), ("id", "Assignment ;"), ("for", "For")],  # Statement → Declaration ; | Assignment ; | For

    # Give a variable a type and name, with an optional initial value.
    "Declaration": [("int float", "Type DeclaredName Initializer")],  # Declaration → Type DeclaredName Initializer

    # Select one of the supported variable types.
    "Type": [("int", "int"), ("float", "float")],  # Type → int | float

    # Record the identifier as a declaration for semantic checking.
    "DeclaredName": [("id", "id")],  # DeclaredName → id

    # Record the identifier as a use so the compiler can check for a prior declaration.
    "UsedName": [("id", "id")],  # UsedName → id

    # Read an initial value after =, or leave the declaration uninitialized before ;.
    "Initializer": [("=", "= Expression"), (";", "")],  # Initializer → = Expression | ε

    # Assign the expression on the right to the named variable on the left.
    "Assignment": [("id", "UsedName = Expression")],  # Assignment → UsedName = Expression

    # Parse the three parts of the loop header and the statements inside braces.
    "For": [("for", "for ( ForStart ; Condition ; Update ) { Statements }")],  # For → for ( ForStart ; Condition ; Update ) { Statements }

    # Begin the loop with a variable declaration or an assignment.
    "ForStart": [("int float", "Declaration"), ("id", "Assignment")],  # ForStart → Declaration | Assignment

    # Compare two arithmetic expressions to form the loop condition.
    "Condition": [("id num ( + -", "Expression Relation Expression")],  # Condition → Expression Relation Expression

    # Match the comparison operator between the two expressions.
    "Relation": [("<", "<"), ("<=", "<="), (">", ">"), (">=", ">="), ("==", "=="), ("!=", "!=")],  # Relation → < | <= | > | >= | == | !=

    # Start the loop update with the name of the variable to change.
    "Update": [("id", "UsedName UpdateTail")],  # Update → UsedName UpdateTail

    # Assign a new expression, increment, or decrement the variable.
    "UpdateTail": [("=", "= Expression"), ("++", "++"), ("--", "--")],  # UpdateTail → = Expression | ++ | --

    # Start with a term and allow addition or subtraction of more terms.
    "Expression": [("id num ( + -", "Term ExpressionTail")],  # Expression → Term ExpressionTail

    # Continue at + or -. Finish before a semicolon, closing parenthesis, or comparison operator.
    "ExpressionTail": [("+", "+ Term ExpressionTail"), ("-", "- Term ExpressionTail"),
                       ("; ) < <= > >= == !=", "")],  # ExpressionTail → + Term ExpressionTail | - Term ExpressionTail | ε

    # Group multiplication, division, and remainder before addition and subtraction.
    "Term": [("id num ( + -", "Factor TermTail")],  # Term → Factor TermTail

    # Continue at *, /, or %. Leave the next token for the enclosing rule when the term ends.
    "TermTail": [("*", "* Factor TermTail"), ("/", "/ Factor TermTail"),
                 ("%", "% Factor TermTail"), ("+ - ; ) < <= > >= == !=", "")],  # TermTail → * Factor TermTail | / Factor TermTail | % Factor TermTail | ε

    # Read a variable, a number, a parenthesized expression, or a factor with a unary sign.
    "Factor": [("id", "UsedName"), ("num", "num"), ("(", "( Expression )"),
               ("+", "+ Factor"), ("-", "- Factor")],  # Factor → UsedName | num | ( Expression ) | + Factor | - Factor
}


def scan(source):
    """Phase 1. Read characters and make (kind, text, line, column) tokens."""
    tokens = []
    errors = []
    keywords = ("int", "float", "for")
    pairs = ("++", "--", "<=", ">=", "==", "!=")

    # Walk each source line and keep its 1-based line and column numbers.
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

            # Read the whole word before checking whether it is a keyword.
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
                # Read the full candidate so a malformed number gets one error.
                while position < len(line) and (line[position].isalnum() or line[position] in "._"):
                    position += 1
                number = line[start:position]
                if not number.replace(".", "").isdecimal() or number.count(".") > 1:
                    errors.append(f"Malformed number {number!r} at line {line_number}, column {column}.")
                else:
                    tokens.append(("num", number, line_number, column))
            elif pair in pairs:
                # Match <= as one token before checking single characters like <.
                tokens.append((pair, pair, line_number, column))
                position += 2
            elif char in "+-*/%=<>(){};":
                tokens.append((char, char, line_number, column))
                position += 1
            else:
                errors.append(f"Invalid character {char!r} at line {line_number}, column {column}.")
                position += 1

    # The parser uses $ as the end-of-input marker.
    tokens.append(("$", "end of file", line_number, len(line) + 1))
    return tokens, errors


def parse(tokens):
    """Phase 2. Return the top-down parser trace and the identifier records."""
    stack = ["$", "Program"]
    input_kinds = [token[0] for token in tokens]
    position = 0
    trace = []
    names = []
    error = None

    while stack:
        # Record the state before each action. Python keeps the stack top at
        # the right. The lecture displays it on the left and omits the bottom $.
        stack_text = " ".join(reversed(stack[1:])) or "Empty"
        input_text = " ".join(input_kinds[position:])
        symbol = stack.pop()
        kind, text, line, column = tokens[position]

        if symbol in RULES:
            # Predict a production using the next token kind (the lookahead).
            production = None
            for choices, rule in RULES[symbol]:
                if kind in choices.split():
                    production = rule
                    break
            if production is None:
                error = f"Unexpected {text!r} in {symbol} at line {line}, column {column}."
                break

            action = f"Predict {symbol} -> {production or 'epsilon'}"
            # Push from right to left so the first grammar symbol is popped next.
            # Predicting a rule leaves the input at the same token.
            stack.extend(reversed(production.split()))

            # Save declarations and uses for Phase 3. The grammar puts the
            # type immediately before a declared name.
            if symbol == "DeclaredName":
                declared_type = tokens[position - 1][1]
                names.append((text, declared_type, line, column))
            elif symbol == "UsedName":
                names.append((text, None, line, column))
        elif symbol != kind:
            error = f"Expected {symbol!r}, found {text!r} at line {line}, column {column}."
            break
        else:
            # Matching a terminal consumes one input token. With the grammar
            # stack empty, matching the two end markers accepts the syntax.
            position += 1
            action = f"Match {kind}"
            if kind == "$":
                action = "Accept"
            elif kind in ("id", "num"):
                action += f" ({text})"

        trace.append((stack_text, input_text, action))

    if error:
        trace.append((stack_text, input_text, f"Error: {error}"))
        return trace, [], error
    return trace, names, None


def print_parser_table(trace, full_input=False):
    """Print the three lecture columns, wrapping long cells for the terminal."""
    # Leave room for the separators and give spare space from short cells to Parser Action.
    text_width = max(get_terminal_size((112, 24)).columns, 64) - 6
    longest_input = max([len("Input")] + [len(row[1]) + 2 for row in trace])
    longest_stack = max([len("Parser Stack")] + [len(row[0]) for row in trace])
    input_width = min(longest_input, text_width // 4)
    if not full_input:
        input_width = min(input_width, 32)
    stack_width = min(longest_stack, (text_width - input_width) // 2)
    action_width = text_width - stack_width - input_width
    widths = (stack_width, input_width, action_width)
    divider = "-+-".join("-" * width for width in widths)
    print(f"{'Parser Stack':<{stack_width}} | {'Input':<{input_width}} | Parser Action")

    for stack_text, input_text, action in trace:
        # Bracket the lookahead. The preview shortens the display at a token boundary.
        lookahead, space, rest = input_text.partition(" ")
        display_input = f"[{lookahead}]{space}{rest}"
        if not full_input:
            display_input = shorten(display_input, width=input_width, placeholder=" ...")

        # Print one divider per step, above its first line. Pad shorter cells
        # so the wrapped lines for this step stay in the same columns.
        print(divider)
        row = (stack_text, display_input, action)
        cells = [wrap(cell, width) for cell, width in zip(row, widths)]
        for stack_line, input_line, action_line in zip_longest(*cells, fillvalue=""):
            print(f"{stack_line:<{stack_width}} | {input_line:<{input_width}} | {action_line}")


def check_variables(names):
    """Phase 3. Report an identifier used before its declaration."""
    symbol_table = {}
    errors = []

    # Read in source order so a later declaration cannot satisfy an earlier use.
    for name, declared_type, line, column in names:
        if declared_type is not None:
            symbol_table[name] = (declared_type, line, column)
        elif name not in symbol_table:
            errors.append(f"Undeclared variable {name!r} at line {line}, column {column}.")

    return symbol_table, errors


def compile_source(source, full_input=False):
    # Pass each phase's output to the next phase only if it succeeds.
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
    print("Top-down parser (stack top on the left, next input token in brackets)")
    trace, names, syntax_error = parse(tokens)
    print_parser_table(trace, full_input)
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
    # Separate the display option from the optional source filename.
    arguments = sys.argv[1:]
    full_input = "--full-input" in arguments
    if full_input:
        arguments.remove("--full-input")
    if len(arguments) > 1:
        print("Usage: python compiler.py [--full-input] [source-file]")
        return 2

    # With no source filename, run the bundled for-loop example.
    source_path = Path(__file__).parent / "examples" / "valid_for.c"
    if arguments:
        source_path = Path(arguments[0])
    try:
        source = source_path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as error:
        print(f"Could not read {source_path}: {error}")
        return 2

    print(f"Source: {source_path}")
    print(source.rstrip())
    return compile_source(source, full_input)


if __name__ == "__main__":
    sys.exit(main())
