# Mini-Core

Mini-Core is a small, strict, statically typed functional language: integers, booleans, first-class functions, `let`, `let rec` and `if`, with simple types. Your job is to build a program, `minicore`, that parses, typechecks and runs Mini-Core programs exactly as this document describes.

Sections 1–6 are normative. Wherever a section says "must", a grader checks it. Text marked *Note* explains a rule and adds nothing to it.

## Contents

1. The command-line contract
2. Lexical structure
3. Grammar
4. Types and typing rules
5. Evaluation
6. Output
7. Worked examples
8. Limits

---

## 1. The command-line contract

    minicore run FILE

`minicore run FILE` reads the Mini-Core program in `FILE` and writes **exactly one line** to standard output, ending in a newline. The line is one of:

| Outcome | The line |
| --- | --- |
| The program is not in the grammar (§2, §3) | `ParseError` |
| It parses, but is not well-typed (§4) | `TypeError` |
| It is well-typed, and evaluation fails (§5.4) | `RuntimeError` |
| It is well-typed and evaluates to a value | the value, printed as in §6 |

After `ParseError`, `TypeError` or `RuntimeError`, the line may go on with a colon and a message (`TypeError: expected Int, got Bool`). Only the word before the colon is compared, never the message.

The checks happen in this order, and the first failure decides the line:

1. **Parse** the whole file. Any lexical or grammar error is a `ParseError`.
2. **Typecheck** the whole program. This includes code that would never run, such as the untaken branch of an `if`. Any error is a `TypeError`.
3. **Evaluate.** Only then can a `RuntimeError` happen.

So a program that has both a type error and a division by zero prints `TypeError`. A program that fails to parse prints `ParseError` even if it would also be ill-typed.

Exit status: 0 after printing a value, 1 after printing an error line. Standard error is ignored, so you may print diagnostics there. The grader runs every program in a fresh process, with a wall-clock limit of 5 seconds. Going over the limit, crashing, or printing anything else on the first line counts as a wrong answer.

`FILE` is UTF-8. Mini-Core source is ASCII: a non-ASCII character anywhere in the file, comments included, is a `ParseError`.

## 2. Lexical structure

A program is a sequence of tokens, optionally separated by whitespace and comments. The lexer always takes the longest token it can at the current position.

- **Whitespace** is space, tab, newline, carriage return, form feed and vertical tab.
- **Comments** start with `--` and run to the end of the line. `--` starts a comment wherever it appears outside one, so `1--1` is the program `1`.
- **Integer literals** are one or more decimal digits `0`–`9`. Leading zeros are allowed (`007` is 7). There is no size limit: `123456789012345678901234567890` is one literal. There are no negative literals; write `0 - 5`.
- **Lowercase identifiers** match `[a-z_][A-Za-z0-9_]*`, except the keywords below and the lone `_`.
- **Uppercase names** match `[A-Z][A-Za-z0-9_]*`. Only `True` and `False` (in expressions) and `Int` and `Bool` (in types) are valid. Any other uppercase name is a `ParseError`.
- **Keywords**: `let rec in if then else`. These are reserved too, and using any of them as an identifier is a `ParseError`: `match with type forall`.
- **Symbols**: `( ) -> / + - * // % == < = :`
  - `/` followed by `/` is the single token `//`. A lone `/` starts a lambda.
  - `-` followed by `>` is `->`. A `-` followed by `-` starts a comment. Any other `-` is minus.
  - `=` followed by `=` is `==`.

Any other character, such as `>`, `!`, `&`, `[`, `,`, `.`, `|`, a quote or a lone `_`, is a `ParseError`. Tokens need no space between them where the longest-match rule already separates them: `12abc` is the integer `12` followed by the identifier `abc`.

## 3. Grammar

A program is a single expression. In EBNF, with `{ x }` for zero or more and `[ x ]` for optional:

    program  ::= expr EOF

    expr     ::= lambda | let | letrec | if | cmp
    lambda   ::= "/" IDENT "->" expr
    let      ::= "let" IDENT [ ":" type ] "=" expr "in" expr
    letrec   ::= "let" "rec" IDENT ":" type "=" expr "in" expr
    if       ::= "if" expr "then" expr "else" expr

    cmp      ::= add [ ( "==" | "<" ) add ]
    add      ::= mul { ( "+" | "-" ) mul }
    mul      ::= app { ( "*" | "//" | "%" ) app }
    app      ::= atom { atom }
    atom     ::= IDENT | INT | "True" | "False"
               | "(" expr ")"
               | "(" expr ":" type ")"

    type     ::= tatom [ "->" type ]
    tatom    ::= "Int" | "Bool" | "(" type ")"

What the grammar implies, spelled out:

- **Lambda, `let`, `let rec` and `if` extend as far right as possible.** `/x -> x + 1` is `/x -> (x + 1)`. `if c then a else b + 1` is `if c then a else (b + 1)`.
- **They can't be operands or arguments without parentheses.** `f /x -> x`, `1 + if c then 1 else 2` and `f let x = 1 in x` are all `ParseError`s. Write `f (/x -> x)`.
- **Application** is left-associative and binds tighter than every operator: `f x y` is `(f x) y`, and `f x + 1` is `(f x) + 1`.
- **`*`, `//` and `%`** share a precedence level and are left-associative. **`+` and `-`** share a looser level, also left-associative: `10 - 3 - 2` is 5.
- **`==` and `<` don't associate.** `a < b < c` is a `ParseError`; write `(a < b) == c`, which may then be a type error.
- **Annotations** appear only inside parentheses: `(e : T)`. Type arrows are right-associative: `Int -> Int -> Int` is `Int -> (Int -> Int)`.
- **`let rec` requires** both the type annotation and a lambda on the right of `=`, possibly in parentheses. Anything else there, such as `let rec x : Int = 1 in x` or `let rec f : Int -> Int = (/x -> x : Int -> Int) in f`, is a `ParseError`. A missing annotation is a `ParseError` too.
- There is no unary minus, no `>`, `<=`, `&&` or `||`, and no `not`. They can be written with what's here: `if a < b then False else True`.

## 4. Types and typing rules

### 4.1 Types

    τ ::= Int | Bool | τ → τ

`→` is the `->` of the surface syntax. There are no type variables, polymorphism, products or user-defined types.

### 4.2 Well-typed programs

A typing context Γ is a list of bindings `x : τ`. Looking up `x` in Γ finds the **rightmost** binding of `x`, so later bindings shadow earlier ones. `Γ, x : τ` adds a binding on the right.

The judgment Γ ⊢ e : τ means "in context Γ, expression e has type τ". It is defined by the rules below, written premises over conclusion. **A program e is well-typed if and only if ∅ ⊢ e : τ holds for some type τ.** Otherwise it is a `TypeError`.

    ─────────────── (Int)        ──────────────── (True)      ───────────────── (False)
    Γ ⊢ n : Int                  Γ ⊢ True : Bool              Γ ⊢ False : Bool

    x : τ is the rightmost binding of x in Γ
    ──────────────────────────────────────── (Var)
    Γ ⊢ x : τ

    Γ, x : τ₁ ⊢ e : τ₂
    ──────────────────────── (Lam)
    Γ ⊢ /x -> e : τ₁ → τ₂

    Γ ⊢ e₁ : τ₁ → τ₂     Γ ⊢ e₂ : τ₁
    ─────────────────────────────────── (App)
    Γ ⊢ e₁ e₂ : τ₂

    Γ ⊢ e₁ : Int     Γ ⊢ e₂ : Int     ⊕ ∈ { +, -, *, //, % }
    ─────────────────────────────────────────────────────────── (Arith)
    Γ ⊢ e₁ ⊕ e₂ : Int

    Γ ⊢ e₁ : Int     Γ ⊢ e₂ : Int     ⊲ ∈ { ==, < }
    ─────────────────────────────────────────────────── (Compare)
    Γ ⊢ e₁ ⊲ e₂ : Bool

    Γ ⊢ e₁ : Bool     Γ ⊢ e₂ : τ     Γ ⊢ e₃ : τ
    ───────────────────────────────────────────── (If)
    Γ ⊢ if e₁ then e₂ else e₃ : τ

    Γ ⊢ e : T
    ───────────────── (Anno)
    Γ ⊢ (e : T) : T

    Γ ⊢ e₁ : τ₁     Γ, x : τ₁ ⊢ e₂ : τ
    ───────────────────────────────────── (Let)
    Γ ⊢ let x = e₁ in e₂ : τ

    Γ ⊢ e₁ : T     Γ, x : T ⊢ e₂ : τ
    ─────────────────────────────────── (LetAnno)
    Γ ⊢ let x : T = e₁ in e₂ : τ

    Γ, f : T ⊢ e₁ : T     Γ, f : T ⊢ e₂ : τ
    ────────────────────────────────────────── (LetRec)
    Γ ⊢ let rec f : T = e₁ in e₂ : τ

T is a type written in the program, and τ ranges over all types.

What the rules mean in practice:

- **A lambda's parameter has no written type.** (Lam) lets τ₁ be *any* type that makes the rest of the program typecheck, so a checker has to infer it. `(/x -> x + 1) 2` is well-typed with x : Int. `/x -> x` on its own is well-typed too: any τ₁ works.
- **`let` is monomorphic.** A `let`-bound name has one type throughout its scope. So `let id = /x -> x in if id True then id 1 else 2` is a `TypeError`: `id` would need both Bool → Bool and Int → Int. There is no let-polymorphism.
- **No type is infinite.** `/x -> x x` is a `TypeError`, because no τ satisfies τ = τ → τ₂.
- **Equality and comparison work on integers only.** `True == True` and `(/x -> x) == (/x -> x)` are `TypeError`s.
- **Unbound variables are type errors, not parse errors.** `y + 1` alone prints `TypeError`.
- **Every subexpression is checked, reached or not.** `if True then 1 else (True + 1)` is a `TypeError`.
- **An annotation is a constraint and nothing more.** `(e : T)` has type T only if e does.

### 4.3 Checking it: bidirectional typing with unknowns (informative)

*Note:* any algorithm that decides exactly the relation above is correct. The reference uses Dunfield and Krishnaswami's bidirectional algorithm restricted to monotypes, which comes down to this:

- Two mutually recursive functions: `synth(Γ, e)` returns e's type, and `check(Γ, e, τ)` succeeds if e has type τ.
- **Unknowns.** An unannotated lambda's parameter gets a fresh *unknown* α̂ (a unification variable). It is solved when the program forces it to equal another type.
- **check** pushes types inward:
  - A lambda checked against τ₁ → τ₂ binds x : τ₁ and checks the body against τ₂.
  - `if` checks both branches against τ.
  - `let` checks its body against τ.
  - Everything else is synthesized and then made equal to τ.
- **synth** for e₁ e₂ synthesizes e₁'s type:
  - If it is τ₁ → τ₂, check e₂ against τ₁ and return τ₂.
  - If it is an unknown α̂, solve α̂ := α̂₁ → α̂₂ with fresh unknowns, then do the same.
  - Otherwise it's a `TypeError`.
- **Making types equal** solves unknowns. It is a `TypeError` if Int meets Bool, a base type meets an arrow, or an unknown would have to contain itself (the occurs check).
- **Unknowns left unsolved** at the end are fine. Any choice of type for them works.
- **Annotations** start a `check`: `(e : T)` checks e against T and synthesizes T.

Plain Hindley–Milner unification without generalization decides the same relation. Bidirectional checking just reports errors closer to where they are.

## 5. Evaluation

Evaluation is call-by-value and left to right. It runs only on well-typed programs.

### 5.1 Values

    v ::= n            an integer, of any size
        | True | False
        | ⟨x, e, ρ⟩    a closure: parameter x, body e, environment ρ

An environment ρ maps names to values; ρ[x ↦ v] is ρ with x bound to v. **Integers are mathematical integers.** They never overflow or wrap, and they are never rounded. Programs in the test suites produce integers with tens of thousands of digits.

### 5.2 Rules

ρ ⊢ e ⇓ v means "in environment ρ, e evaluates to v". In each rule the premises are evaluated in the order written, left to right.

    ρ ⊢ n ⇓ n     ρ ⊢ True ⇓ True     ρ ⊢ False ⇓ False     ρ ⊢ x ⇓ ρ(x)

    ρ ⊢ /x -> e ⇓ ⟨x, e, ρ⟩               ρ ⊢ (e : T) ⇓ v   if   ρ ⊢ e ⇓ v

    ρ ⊢ e₁ ⇓ ⟨x, e, ρ'⟩     ρ ⊢ e₂ ⇓ v₂     ρ'[x ↦ v₂] ⊢ e ⇓ v
    ───────────────────────────────────────────────────────────── (App)
    ρ ⊢ e₁ e₂ ⇓ v

    ρ ⊢ e₁ ⇓ n₁     ρ ⊢ e₂ ⇓ n₂
    ──────────────────────────────  where v = n₁ ⊕ n₂ as defined in 5.3
    ρ ⊢ e₁ ⊕ e₂ ⇓ v

    ρ ⊢ e₁ ⇓ True     ρ ⊢ e₂ ⇓ v              ρ ⊢ e₁ ⇓ False     ρ ⊢ e₃ ⇓ v
    ─────────────────────────────────          ─────────────────────────────────
    ρ ⊢ if e₁ then e₂ else e₃ ⇓ v              ρ ⊢ if e₁ then e₂ else e₃ ⇓ v

    ρ ⊢ e₁ ⇓ v₁     ρ[x ↦ v₁] ⊢ e₂ ⇓ v
    ─────────────────────────────────────  (also for let x : T = e₁ in e₂)
    ρ ⊢ let x = e₁ in e₂ ⇓ v

    ρ' = ρ[f ↦ ⟨x, e, ρ'⟩]     ρ' ⊢ e₂ ⇓ v
    ──────────────────────────────────────────  where e₁ is /x -> e
    ρ ⊢ let rec f : T = e₁ in e₂ ⇓ v

Notes on the rules:

- **Closures capture their environment when they are made** (lexical scope). Shadowing a name later doesn't change what an existing closure sees.
- **In `let rec`, the closure's environment ρ′ contains the closure itself**, so the function can call itself.
- **Both operands of an operator are always evaluated**, left first. Only `if` skips code.
- **An application evaluates the function first, then the argument, then the body.**

### 5.3 Arithmetic

For integers a and b:

- `+`, `-` and `*` are exact integer addition, subtraction and multiplication.
- `a == b` is True if a and b are equal. `a < b` is True if a is less than b.
- **`a // b` is floor division**: the greatest integer q with q · b ≤ a when b > 0, or q · b ≥ a when b < 0. It rounds toward negative infinity, not toward zero.
- **`a % b` is a − b · (a // b).** The result is 0 or has the sign of b.
- If b is 0, `a // b` and `a % b` are a runtime error (§5.4).

| a | b | a // b | a % b |
| ---: | ---: | ---: | ---: |
| 7 | 2 | 3 | 1 |
| −7 | 2 | −4 | 1 |
| 7 | −2 | −4 | −1 |
| −7 | −2 | 3 | −1 |

### 5.4 Runtime errors

The only runtime error is **division or modulo by zero**. When it happens, evaluation stops and `minicore` prints `RuntimeError`. Because evaluation goes left to right, the first such division reached is the one that stops the program. No other output comes first.

*Note:* a well-typed program can't apply a non-function, add a boolean or reach an unbound variable. If your evaluator finds one of those, your typechecker has a bug.

## 6. Output

A value is printed as follows:

| Value | Printed as |
| --- | --- |
| an integer | its decimal digits, with a leading `-` if negative. No `+`, no leading zeros, no separators, no exponent. Zero is `0`. |
| `True` / `False` | `True` / `False` |
| a closure | `<function>` |

The line contains nothing else: no type, no quotes, and no spaces before or after.

## 7. Worked examples

Each program is followed by the line `minicore run` must print.

    -- arithmetic and precedence
    1 + 2 * 3 - 4                               3
    10 - 3 - 2                                  5
    (0 - 7) // 2                                -4
    (0 - 7) % 2                                 1
    2 * 3 == 6                                  True

    -- functions, closures, currying
    (/x -> /y -> x - y) 10 3                    7
    let add = /x -> /y -> x + y in add 1        <function>
    let k = 10 in let f = /x -> x + k in
      let k = 20 in f 1                         11

    -- recursion
    let rec fact : Int -> Int =
      /n -> if n < 1 then 1 else n * fact (n - 1)
    in fact 25                                  15511210043330985984000000

    -- types
    let id = /x -> x in
      if id True then id 1 else 2               TypeError
    if True then 1 else False                   TypeError
    /x -> x x                                   TypeError
    let f : Int -> Int = /x -> x in f True      TypeError
    nope                                        TypeError

    -- parse errors
    1 < 2 < 3                                   ParseError
    let rec f = /x -> x in f                    ParseError
    f /x -> x                                   ParseError
    (1, 2)                                      ParseError

    -- runtime errors and their order
    let z = 0 in 10 // z                        RuntimeError
    if False then 1 // 0 else 2                 2
    if True then 1 // 0 else False              TypeError

The 20 programs in `examples/` come with their expected output in matching `.expected` files.

## 8. Limits

These limits are part of the contract. The test suites go up to every one of them.

- **Integers.** They are unbounded (§5.1) in literals, intermediate values and output. A correct program may print an integer with tens of thousands of digits. Comparisons and division must stay exact past 2^53 and past 2^64: `9007199254740993 == 9007199254740992` is `False`.
- **Recursion depth.** A program may recurse at least **100,000** calls deep through calls that are *not* in tail position, as in `n + sum (n - 1)`. Running out of stack is a wrong answer, never a `RuntimeError`.
- **Tail calls.** A call in tail position must not grow the stack. Tail position means the body of a function, either branch of an `if` in tail position, or the body of a `let` in tail position. Loops written as tail recursion run for at least **500,000** iterations.
- **Time.** Every program has 5 seconds of wall-clock time. Most finish in milliseconds. One benchmark program must also finish within **10×** the time the reference implementation (a tree-walking interpreter written in Python) takes on it.
- **Memory.** 2 GB.
- **Source size and nesting.** A file is at most 1 MB. Expressions nest at most 1,000 levels deep: parentheses, operands, branches and `let` bodies. Each line has at most 4,000 characters, except that a single integer literal may be longer.
