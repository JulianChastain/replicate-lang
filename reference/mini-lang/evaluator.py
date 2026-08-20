from parser import (
    Lam,
    Var,
    Con,
    App,
    Expr,
    BinOp,
    IntLit,
    Anno,
    Let,
    Match,
    Pattern,
    PVar,
    PWild,
    PInt,
    PCon,
    tuple_arity,
)
from dataclasses import dataclass


@dataclass
class Closure:
    param: str
    body: Expr
    env: dict[str, "Value"]


# A constructor applied to some of its arguments. It's a finished value
# once len(args) == arity; until then applying it collects one more.
@dataclass(frozen=True)
class ConValue:
    name: str
    arity: int
    args: tuple["Value", ...] = ()


Value = Closure | ConValue | int | str


class MatchError(RuntimeError):
    """No branch of a match fit the value."""


class DivisionByZero(RuntimeError):
    """`n // 0` or `n % 0`."""


def match_pattern(p: Pattern, v: Value, bindings: dict[str, Value]) -> bool:
    """Whether `v` fits `p`, adding the pattern's variables to `bindings`."""
    match p:
        case PVar(name):
            bindings[name] = v
            return True
        case PWild():
            return True
        case PInt(n):
            return v == n
        case PCon(name, args):
            return (
                isinstance(v, ConValue)
                and v.name == name
                and len(v.args) == len(args)
                and all(match_pattern(q, w, bindings) for q, w in zip(args, v.args))
            )


def show_value(v: Value) -> str:
    """Print a value the way it would be written in source."""
    if _is_function(v):
        return "<function>"
    if (items := _list_items(v)) is not None:
        return "[" + ", ".join(show_value(item) for item in items) + "]"
    if isinstance(v, ConValue) and tuple_arity(v.name) is not None:
        return "(" + ", ".join(show_value(arg) for arg in v.args) + ")"
    if isinstance(v, ConValue):
        parts = [v.name]
        for arg in v.args:
            s = show_value(arg)
            if (
                isinstance(arg, ConValue)
                and arg.args
                and not _is_function(arg)
                and tuple_arity(arg.name) is None
                and _list_items(arg) is None
            ):
                s = f"({s})"
            parts.append(s)
        return " ".join(parts)
    return str(v)


def _list_items(v: Value) -> list[Value] | None:
    """The elements, if `v` is a finished list built from Cons and Nil."""
    items = []
    while isinstance(v, ConValue) and v.name == "Cons" and len(v.args) == 2:
        items.append(v.args[0])
        v = v.args[1]
    if isinstance(v, ConValue) and v.name == "Nil" and not v.args:
        return items
    return None


def _is_function(v: Value) -> bool:
    return isinstance(v, Closure) or (
        isinstance(v, ConValue) and len(v.args) < v.arity
    )


def bind(env: dict[str, Value], name: str, value: Expr, rec: bool) -> dict[str, Value]:
    """A copy of `env` with `name` bound to `value`'s result.

    For `let rec`, closures made while evaluating `value` capture the new
    environment, which gets `name` added afterwards, so they can call it.
    """
    new_env = dict(env)
    new_env[name] = eval(value, new_env if rec else env)
    return new_env


# Continuation frames for eval's explicit stack. Each says what to do with
# the value of the subexpression being evaluated.
_APP_ARG = 0  # (_APP_ARG, arg, env): the function is done, evaluate arg
_APP_CALL = 1  # (_APP_CALL, function): the argument is done, call
_BIN_RHS = 2  # (_BIN_RHS, op, rhs, env): lhs is done, evaluate rhs
_BIN_APPLY = 3  # (_BIN_APPLY, op, lhs value)
_MATCH = 4  # (_MATCH, branches, env): pick a branch for the scrutinee
_LET = 5  # (_LET, name, body, env): bind the value, evaluate body
_LET_REC = 6  # (_LET_REC, name, body, new_env): add the value to new_env


def eval(e: Expr, env: dict[str, "Value"]):
    """Evaluate e in env, call by value, left to right.

    The interpreter keeps its own stack of continuation frames instead of
    recursing in Python, so recursion in the program is limited by memory,
    not Python's stack. Calls, branches and let bodies push no frame, so
    tail calls run in constant space.
    """
    stack: list[tuple] = []
    # Either `e` is an expression to evaluate in `env`, or e is None and
    # `v` is the value just computed, to hand to the top frame.
    v: Value = 0
    while True:
        if e is not None:
            # Dispatch on the node's class with `is`: this loop is the
            # interpreter's hot path, and class patterns are much slower.
            cls = e.__class__
            if cls is App:
                stack.append((_APP_ARG, e.arg, env))
                e = e.func
            elif cls is Var or cls is Con:
                # Constructors are put in the environment when their type
                # is declared, as ConValues with no arguments yet.
                v, e = env[e.name], None
            elif cls is IntLit:
                v, e = e.value, None
            elif cls is BinOp:
                stack.append((_BIN_RHS, e.op, e.rhs, env))
                e = e.lhs
            elif cls is Match:
                stack.append((_MATCH, e.branches, env))
                e = e.scrutinee
            elif cls is Lam:
                v, e = Closure(e.param, e.body, env), None
            elif cls is Let:
                if e.rec:
                    env = dict(env)
                    stack.append((_LET_REC, e.name, e.body, env))
                else:
                    stack.append((_LET, e.name, e.body, env))
                e = e.value
            elif cls is Anno:
                e = e.expr
            else:
                raise TypeError(f"Unknown ast node {e}")
            continue
        if not stack:
            return v
        frame = stack.pop()
        tag = frame[0]
        if tag == _APP_ARG:
            _, e, env = frame
            stack.append((_APP_CALL, v))
        elif tag == _APP_CALL:
            closure = frame[1]
            if closure.__class__ is Closure:
                env = closure.env.copy()
                env[closure.param] = v
                e = closure.body
            elif isinstance(closure, ConValue) and len(closure.args) < closure.arity:
                v = ConValue(closure.name, closure.arity, closure.args + (v,))
            else:
                raise TypeError(f"Can't call nonfunction {closure}")
        elif tag == _BIN_RHS:
            _, op, e, env = frame
            stack.append((_BIN_APPLY, op, v))
        elif tag == _BIN_APPLY:
            v = _binop(frame[1], frame[2], v)
        elif tag == _MATCH:
            # The first branch that fits wins.
            _, branches, env = frame
            for pattern, body in branches:
                if pattern.__class__ is PCon and not pattern.args:
                    # A nullary constructor, as in every `if`: no bindings.
                    if v.__class__ is ConValue and v.name == pattern.name and not v.args:
                        e = body
                        break
                    continue
                bindings: dict[str, Value] = {}
                if match_pattern(pattern, v, bindings):
                    env = {**env, **bindings}
                    e = body
                    break
            else:
                raise MatchError(f"no branch matches {show_value(v)}")
        elif tag == _LET:
            _, name, e, env = frame
            env = {**env, name: v}
        else:  # _LET_REC
            _, name, e, env = frame
            env[name] = v


_TRUE, _FALSE = ConValue("True", 0), ConValue("False", 0)

_OPS = {
    "+": lambda l, r: l + r,
    "-": lambda l, r: l - r,
    "*": lambda l, r: l * r,
    "==": lambda l, r: _TRUE if l == r else _FALSE,
    "<": lambda l, r: _TRUE if l < r else _FALSE,
    "//": lambda l, r: l // r if r else _divide_by_zero(l, "//"),
    "%": lambda l, r: l % r if r else _divide_by_zero(l, "%"),
}


def _divide_by_zero(l: int, op: str):
    # Python's // and % already round toward negative infinity, as
    # minilang's do: -7 // 2 is -4 and -7 % 2 is 1.
    raise DivisionByZero(f"{l} {op} 0: division by zero")


def _binop(op: str, l: Value, r: Value) -> Value:
    if l.__class__ is not int or r.__class__ is not int:
        raise TypeError(f"Cannot apply {op} to non-integers: {l} {op} {r}")
    return _OPS[op](l, r)
