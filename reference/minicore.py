"""The Mini-Core reference: mini-lang behind the CLI contract in spec/SPEC.md.

    minicore run FILE

prints the program's value, or one line starting ParseError, TypeError or
RuntimeError. mini-lang accepts a superset of Mini-Core, so before typing
anything this file rejects whatever is outside the Mini-Core grammar
(match, type declarations, tuples, lists, forall, type variables, and
constructors other than True and False) as a ParseError.
"""
import os
import sys
import threading

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "mini-lang"))

from lexer import lex, TokenType  # noqa: E402
from parser import (  # noqa: E402
    Parser, Var, Con, Lam, App, IntLit, BinOp, Anno, Let, Match, PCon,
    IntType, FunType, TCon,
)
from errors import TypeCheckError  # noqa: E402
from evaluator import eval, show_value  # noqa: E402
from program import Session  # noqa: E402

# The whole Mini-Core prelude: Bool, so that `if`, `==` and `<` work.
PRELUDE = "type Bool = True | False"

# Tokens mini-lang has that Mini-Core's grammar doesn't.
_OUTSIDE_GRAMMAR = {
    TokenType.LBRACKET, TokenType.RBRACKET, TokenType.FORALL, TokenType.TYPE,
    TokenType.MATCH, TokenType.WITH, TokenType.BAR, TokenType.COMMA,
    TokenType.UNDERSCORE, TokenType.DOT,
}
_CONSTRUCTORS = {"True", "False"}


class ParseError(Exception):
    pass


def _gate_type(t):
    match t:
        case IntType() | TCon("Bool", ()):
            return
        case FunType(param, result):
            _gate_type(param)
            _gate_type(result)
        case _:
            raise ParseError("types are Int, Bool and A -> B")


def _gate_expr(e):
    """Raise ParseError if `e` uses anything outside Mini-Core."""
    stack = [e]
    while stack:
        match stack.pop():
            case Var(_) | IntLit(_):
                pass
            case Con(name) if name in _CONSTRUCTORS:
                pass
            case Con(name):
                raise ParseError(f"unknown constructor {name}")
            case Lam(_, body):
                stack.append(body)
            case App(fn, arg):
                stack += [fn, arg]
            case BinOp(_, lhs, rhs):
                stack += [lhs, rhs]
            case Anno(inner, t):
                _gate_type(t)
                stack.append(inner)
            case Let(name, t, value, body, rec):
                if t is not None:
                    _gate_type(t)
                # mini-lang evaluates a recursive value before binding its
                # name, so `let rec x : Int = x + 1` would crash it. Mini-Core
                # allows only lambdas there.
                if rec and not isinstance(value, Lam):
                    raise ParseError(f"let rec {name} must bind a lambda")
                stack += [value, body]
            # `if` is the only match the parser can produce once the
            # `match` token is gone.
            case Match(cond, ((PCon("True", ()), a), (PCon("False", ()), b))):
                stack += [cond, a, b]
            case other:
                raise ParseError(f"not Mini-Core: {other}")


def parse(src: str):
    if not src.isascii():
        raise ParseError("source must be ASCII")
    try:
        tokens = lex(src)
    except SyntaxError as err:
        raise ParseError(str(err)) from err
    for tok in tokens:
        if tok.type in _OUTSIDE_GRAMMAR:
            raise ParseError(f"unexpected {tok.value!r}")
    try:
        expr = Parser(tokens)()
    except SyntaxError as err:
        raise ParseError(str(err)) from err
    _gate_expr(expr)
    return expr


def run(src: str) -> str:
    """The one line `minicore run` prints for a program."""
    try:
        expr = parse(src)
    except ParseError as err:
        return _error("ParseError", err)
    session = Session()
    session.run_source(PRELUDE)
    try:
        session.typecheck(expr)
    except TypeCheckError as err:
        return _error("TypeError", err)
    try:
        return show_value(eval(expr, session.values))
    except RecursionError:
        # Python running out of stack is the reference's bug, not the
        # program's; let it crash rather than pass as a Mini-Core error.
        raise
    except RuntimeError as err:
        return _error("RuntimeError", err)


def _error(category: str, err: Exception) -> str:
    message = " ".join(str(err).split())
    return f"{category}: {message}"


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] != "run":
        print("usage: minicore run FILE", file=sys.stderr)
        return 2
    with open(argv[1], encoding="utf-8", errors="replace") as f:
        line = run(f.read())
    print(line)
    return 1 if line.split(":")[0] in ("ParseError", "TypeError", "RuntimeError") else 0


def run_with_big_stack(fn, *args):
    """Call fn on a thread with a deep stack. The lexer, parser and
    typechecker recurse on the program's syntax, so deeply nested source
    needs more than Python's default 1000 frames."""
    # Mini-Core integers are unbounded, in literals and in output.
    sys.set_int_max_str_digits(0)
    sys.setrecursionlimit(1_000_000)
    threading.stack_size(1 << 29)
    result = []
    thread = threading.Thread(target=lambda: result.append(fn(*args)))
    thread.start()
    thread.join()
    if not result:
        return 70  # fn raised; the thread already printed the traceback
    return result[0]


if __name__ == "__main__":
    sys.exit(run_with_big_stack(main, sys.argv[1:]))
