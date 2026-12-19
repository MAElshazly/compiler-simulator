# CCS3202 Assignment 12 — Compiler Simulator

## Start with the Lecture 6 example

Phase 3 follows two passes in `semantic.py`. `resolve_names` builds scope dictionaries and links every use to its declaration. `check_types` uses those links to infer expression types and check initializers, assignments, and `for` headers.

```c
x = 15;
int x = 10;
x = x + 5;
```

The example on slide 5 of Lecture 6 produces this diagnostic in the simulator. The uses on line 3 are valid because line 2 declares `x`.

```text
Semantic error: Undeclared variable 'x' at line 1, column 1.
```

## Run commands

Run these commands from the project folder. If your terminal is in the `Systems Notes` workspace root, enter the project folder first.

```powershell
cd 'Compiler Simulator - Mazen Amr 232004282'
```

### Default run, full parser input, and your own file

```powershell
python compiler.py
python compiler.py --full-input
python compiler.py --full-input examples/valid_for.c
python compiler.py example.c
```

With no filename, `compiler.py` opens `examples/valid_for.c`. The `--full-input` option shows the full remaining token sequence at each parser step. Save your own C-subset program in `example.c` to try the last command.

The simulator uses the Python standard library. The terminal prints the source, tokens, the top-down parser trace, and the final symbol table or diagnostic. Exit code `0` means acceptance, `1` means a compiler diagnostic, and `2` means a file or command-line error.

### Valid programs

```powershell
python compiler.py examples/valid_declarations.c
python compiler.py examples/valid_arithmetic.c
python compiler.py examples/valid_for.c
python compiler.py examples/valid_scope_promotion.c
```

### Lexical and syntax errors

```powershell
python compiler.py examples/lexical_bad_number.c
python compiler.py examples/syntax_missing_semicolon.c
python compiler.py examples/syntax_missing_parenthesis.c
python compiler.py examples/syntax_bad_for.c
```

### Phase 3 semantic errors

```powershell
python compiler.py examples/semantic_undeclared_target.c
python compiler.py examples/semantic_undeclared_operand.c
python compiler.py examples/semantic_use_before_declaration.c
python compiler.py examples/semantic_duplicate_declaration.c
python compiler.py examples/semantic_assignment_types.c
python compiler.py examples/semantic_invalid_operands.c
python compiler.py examples/semantic_loop_condition.c
python compiler.py examples/semantic_loop_update.c
python compiler.py examples/semantic_scope_escape.c
```

### Run every example at once

```powershell
Get-ChildItem examples -Filter *.c | ForEach-Object { python compiler.py $_.FullName }
Get-ChildItem examples -Filter *.c | ForEach-Object { python compiler.py --full-input $_.FullName }
```

The four `valid_` examples exit with code `0`. The other examples intentionally exit with code `1`. The report folder includes the full simulator output for all 17 cases.

## The three phases

| Phase | What the code does |
| --- | --- |
| `scan` | Reads the source one character at a time, skips whitespace and `//` comments, and creates tokens with their text, kind, line, and column. |
| `parse` | Predicts productions, matches tokens, and builds the syntax tree while recording the top-down trace. |
| `analyze_semantics` | Resolves names in source order and then infers types from the tree, starting with the operands. |

The C subset consists of statements directly in the input file. It supports `int` and `float` declarations, optional initializers, assignments, integer and decimal literals, and `for` loops with braced bodies. Each loop has a header scope, and its body has a child scope. A declaration is visible from its position to the end of its scope. Shadowing in an inner scope is valid. Redeclaring a name in the same scope is an error.

`+`, `-`, `*`, and `/` produce `int` when both operands are `int` and `float` when either is `float`. `%` requires two `int` operands. Parentheses and unary signs preserve the operand type. Assignment allows `int` to widen to `float` and rejects implicit `float` to `int`, following Lecture 6. The same rule applies to declaration initializers and assignment updates in `for`. Each `for` condition compares two numeric expressions and produces an internal Boolean result. Standalone arithmetic conditions are syntax errors under this grammar. Postfix `++` and `--` accept a declared `int` or `float` target.

## Grammar and leftmost derivation

The start symbol is `Program`. The scanner maps an identifier to `id` and a numeric literal to `num`. `epsilon` means the production contributes no symbols.

```text
Program        -> Statements
Statements     -> Statement Statements | epsilon
Statement      -> Declaration ; | Assignment ; | For
Declaration    -> Type DeclaredName Initializer
Type           -> int | float
DeclaredName   -> id
UsedName       -> id
Initializer    -> = Expression | epsilon
Assignment     -> UsedName = Expression
For            -> for ( ForStart ; Condition ; Update ) { Statements }
ForStart       -> Declaration | Assignment
Condition      -> Expression Relation Expression
Relation       -> < | <= | > | >= | == | !=
Update         -> UsedName UpdateTail
UpdateTail     -> = Expression | ++ | --
Expression     -> Term ExpressionTail
ExpressionTail -> + Term ExpressionTail | - Term ExpressionTail | epsilon
Term           -> Factor TermTail
TermTail       -> * Factor TermTail | / Factor TermTail | % Factor TermTail | epsilon
Factor         -> UsedName | num | ( Expression ) | + Factor | - Factor
```

`Factor` handles parentheses and unary signs. `Term` groups multiplication, division, and remainder before `Expression` handles addition and subtraction. The separate `DeclaredName` and `UsedName` rules tell Phase 3 how each identifier is used.

`RULES` in `compiler.py` selects a production using the next input token, also called the lookahead. Each step starts below a horizontal divider and shows the parser stack and input **before** the action. The stack top is on the left, and brackets mark the lookahead. The input column shows a one-line preview, with `...` marking additional tokens. `Predict` applies a grammar rule, `Match` consumes one token, and `Accept` appears when the stack is empty and the input reaches `$`.

Above the trace, **Grammar rules used** lists each production selected for the current input once, in the order it was first used. For a syntax error, it lists the productions selected before the error.

Here are selected rows for `int x;`. The input column uses token kinds, so `x` appears there as `id`. The match action also shows the original text.

| Parser Stack | Input | Parser Action |
| --- | --- | --- |
| `Statement Statements` | `[int] id ; $` | `Predict Statement -> Declaration ;` |
| `int DeclaredName Initializer ; Statements` | `[int] id ; $` | `Match int` |
| `id Initializer ; Statements` | `[id] ; $` | `Match id (x)` |
| `Initializer ; Statements` | `[;] $` | `Predict Initializer -> epsilon` |
| `Empty` | `[$]` | `Accept` |

The `Predict` actions give this leftmost derivation.

```text
Program
=> Statements
=> Statement Statements
=> Declaration ; Statements
=> Type DeclaredName Initializer ; Statements
=> int DeclaredName Initializer ; Statements
=> int id Initializer ; Statements
=> int id ; Statements
=> int id ;
```

These are the FIRST and FOLLOW sets for the grammar. `$` marks the end of input. For a production that can be empty, FOLLOW tells the parser when it can take the empty production. For example, an `Initializer` is empty when the next token is `;`.

```text
Nonterminal     FIRST                    FOLLOW
Program         int float id for eps     $
Statements      int float id for eps     } $
Statement       int float id for         int float id for } $
Declaration     int float                ;
Type            int float                id
DeclaredName    id                       = ;
UsedName        id                       = ++ -- * / % + - < <= > >= == != ) ;
Initializer     = eps                    ;
Assignment      id                       ;
For             for                      int float id for } $
ForStart        int float id             ;
Condition       id num ( + -             ;
Relation        < <= > >= == !=           id num ( + -
Update          id                       )
UpdateTail      = ++ --                  )
Expression      id num ( + -             < <= > >= == != ) ;
ExpressionTail  + - eps                  < <= > >= == != ) ;
Term            id num ( + -             + - < <= > >= == != ) ;
TermTail        * / % eps                + - < <= > >= == != ) ;
Factor          id num ( + -             * / % + - < <= > >= == != ) ;
```

## Test programs and results

All inputs are in `examples/`. The observed result quotes the relevant part of the compiler output. Locations use `line:column`.

| Example | Expected behavior | Observed result |
| --- | --- | --- |
| `valid_for.c` | Accept a `for` with a declared loop variable | Program accepted |
| `valid_arithmetic.c` | Accept arithmetic, grouping, and a decimal | Program accepted |
| `valid_declarations.c` | Accept declarations and assignments | Program accepted |
| `valid_scope_promotion.c` | Accept shadowing, a numeric comparison, and widening | Program accepted |
| `lexical_bad_number.c` | Reject a number with two decimal points | Malformed number `1.2.3` at `1:11` |
| `syntax_missing_semicolon.c` | Reject a declaration missing its `;` | Unexpected `x` at `2:1` |
| `syntax_missing_parenthesis.c` | Reject an unclosed parenthesis | Expected `)`, found `;` at `1:15` |
| `syntax_bad_for.c` | Reject a missing `;` before the loop update | Unexpected `i` at `2:19` |
| `semantic_undeclared_target.c` | Report an undeclared assignment target | Undeclared variable `y` at `2:1` |
| `semantic_undeclared_operand.c` | Report an undeclared name in an expression | Undeclared variable `missing` at `2:5` |
| `semantic_use_before_declaration.c` | Report a use before the corresponding declaration | Undeclared variable `x` at `1:1` |
| `semantic_duplicate_declaration.c` | Reject two declarations of `count` in the global scope | Duplicate declaration at `2:7` |
| `semantic_assignment_types.c` | Reject implicit narrowing in an initializer and an assignment | Type mismatches at `1:5` and `4:1` |
| `semantic_invalid_operands.c` | Reject a floating-point operand on either side of `%` | Invalid operands at `3:20` and `4:13` |
| `semantic_loop_condition.c` | Reject invalid remainder arithmetic inside a condition | Invalid operands at `2:15` |
| `semantic_loop_update.c` | Reject implicit narrowing in the loop update | Type mismatch for `i` at `1:24` |
| `semantic_scope_escape.c` | Reject uses after the loop's scopes end | Undeclared variables at `4:1` and `4:9` |

## Lecture references

- [Lecture 3](../Notes/Lectures/lec3_compiler.pdf#page=5), slides 5–7, covers scanning tokens and selecting productions in leftmost order.
- [Lecture 6](../Notes/Lectures/lec6_compiler.pdf#page=3), slides 3–10, covers scope, symbol-table construction, name binding, and type checking.
