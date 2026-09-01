"""A type-directed generator of Mini-Core programs.

    python3 generator/gen.py SEED            print the program for SEED
    python3 generator/gen.py SEED --mutant   print its ill-typed mutant

`program(seed)` picks a target type and builds a well-typed term of that
type top-down: at each node it chooses among the productions that can
produce the type it needs, given the variables in scope. Every program
terminates by construction. The only recursion is the `let rec` template
in `_gen_rec`, whose argument is reduced modulo a small bound, whose body
calls itself exactly once and uses the recursive result linearly, so both
depth and integer growth stay bounded.

`mutant(seed)` takes the same program and breaks it in one place (see
`mutate`). Whether the result really is ill-typed is never assumed: the
reference decides every expected output.

Everything is driven by `Rng`, a fixed PRNG, so a seed means the same
program on every machine and Python version.
"""
import os
import re
import sys
from dataclasses import dataclass, replace

# ---------------------------------------------------------------------------
# Randomness
# ---------------------------------------------------------------------------

_MASK = (1 << 64) - 1


class Rng:
    """splitmix64. Python's `random` only promises that random() is stable
    across versions, not choice() or randrange(); this promises all of it."""

    def __init__(self, seed: int):
        self.state = seed & _MASK

    def next(self) -> int:
        self.state = (self.state + 0x9E3779B97F4A7C15) & _MASK
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & _MASK
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & _MASK
        return z ^ (z >> 31)

    def below(self, n: int) -> int:
        return self.next() % n

    def chance(self, p: float) -> bool:
        return self.next() < p * (1 << 64)

    def choice(self, xs):
        return xs[self.below(len(xs))]

    def weighted(self, pairs):
        """Pick from [(weight, value), ...]."""
        total = sum(w for w, _ in pairs)
        r = self.below(total)
        for w, v in pairs:
            if r < w:
                return v
            r -= w
        raise AssertionError


# ---------------------------------------------------------------------------
# Types and terms
# ---------------------------------------------------------------------------

INT, BOOL = "Int", "Bool"


@dataclass(frozen=True)
class Arrow:
    param: object
    result: object


def show_type(t) -> str:
    if isinstance(t, Arrow):
        p = show_type(t.param)
        if isinstance(t.param, Arrow):
            p = f"({p})"
        return f"{p} -> {show_type(t.result)}"
    return t


@dataclass(frozen=True)
class Lit:
    value: int


@dataclass(frozen=True)
class BoolLit:
    value: bool


@dataclass(frozen=True)
class Var:
    name: str


@dataclass(frozen=True)
class Lam:
    param: str
    body: object


@dataclass(frozen=True)
class App:
    fn: object
    arg: object


@dataclass(frozen=True)
class Bin:
    op: str
    lhs: object
    rhs: object


@dataclass(frozen=True)
class If:
    cond: object
    then: object
    other: object


@dataclass(frozen=True)
class Let:
    name: str
    type: object  # None if unannotated
    value: object
    body: object


@dataclass(frozen=True)
class LetRec:
    name: str
    type: object
    value: object  # always a Lam
    body: object


@dataclass(frozen=True)
class Anno:
    expr: object
    type: object


# ---------------------------------------------------------------------------
# Printing
# ---------------------------------------------------------------------------

# Precedence levels: 0 lambda/let/if (extend to the right), 1 comparison,
# 2 additive, 3 multiplicative, 4 application, 5 atom.
_LEVEL = {"==": 1, "<": 1, "+": 2, "-": 2, "*": 3, "//": 3, "%": 3}


def show(e, level: int = 0) -> str:
    """Source text for e, parenthesized only where the grammar needs it."""
    match e:
        case Lit(n):
            return str(n)
        case BoolLit(b):
            return "True" if b else "False"
        case Var(name):
            return name
        case Anno(inner, t):
            return f"({show(inner)} : {show_type(t)})"
        case Lam(param, body):
            s, own = f"/{param} -> {show(body)}", 0
        case If(c, a, b):
            s, own = f"if {show(c)} then {show(a)} else {show(b)}", 0
        case Let(name, t, value, body):
            ann = "" if t is None else f" : {show_type(t)}"
            s, own = f"let {name}{ann} = {show(value)} in\n{show(body)}", 0
        case LetRec(name, t, value, body):
            s, own = f"let rec {name} : {show_type(t)} =\n  {show(value)}\nin {show(body)}", 0
        case Bin(op, lhs, rhs):
            own = _LEVEL[op]
            # Comparisons don't associate; the others are left-associative.
            left = own + 1 if own == 1 else own
            s = f"{show(lhs, left)} {op} {show(rhs, own + 1)}"
        case App(fn, arg):
            s, own = f"{show(fn, 4)} {show(arg, 5)}", 4
        case _:
            raise TypeError(e)
    return f"({s})" if level > own else s


# ---------------------------------------------------------------------------
# Generating
# ---------------------------------------------------------------------------

_NAMES = "abcdfghkmnpqrstuvwxyz"


@dataclass
class Budget:
    """Limits shared by the whole program."""

    nodes: int
    recs: int = 2  # let rec loops left to place


@dataclass(frozen=True)
class Scope:
    vars: tuple  # ((name, type), ...), innermost last
    depth: int = 0

    def bind(self, name: str, t) -> "Scope":
        return replace(self, vars=self.vars + ((name, t),))

    def deeper(self) -> "Scope":
        return replace(self, depth=self.depth + 1)

    def visible(self):
        """The variables not shadowed, with their types."""
        seen, out = set(), []
        for name, t in reversed(self.vars):
            if name not in seen:
                seen.add(name)
                out.append((name, t))
        return out


MAX_DEPTH = 6


class Gen:
    def __init__(self, rng: Rng, budget: Budget):
        self.rng = rng
        self.budget = budget
        self.counter = 0

    # -- helpers ------------------------------------------------------------

    def name(self, scope: Scope) -> str:
        # Mostly fresh names, sometimes one already in scope, to shadow it.
        visible = [n for n, _ in scope.visible()]
        if visible and self.rng.chance(0.12):
            return self.rng.choice(visible)
        self.counter += 1
        return self.rng.choice(_NAMES) + (str(self.counter) if self.rng.chance(0.5) else "")

    def fresh(self) -> str:
        """A name nothing else in the program uses."""
        self.counter += 1
        return self.rng.choice(_NAMES) + str(self.counter)

    def small_type(self, depth: int = 0):
        r = self.rng.below(10)
        if depth < 1 and r < 2:
            return Arrow(self.small_type(depth + 1), self.small_type(depth + 1))
        return INT if r < 7 else BOOL

    def literal(self) -> Lit:
        r = self.rng.below(100)
        if r < 60:
            return Lit(self.rng.below(10))
        if r < 95:
            return Lit(self.rng.below(1000))
        # Past 2^53, where floats stop being exact, and past 2^64.
        digits = self.rng.choice([16, 17, 19, 20, 25, 40])
        return Lit(10 ** (digits - 1) + self.rng.below(9 * 10 ** (digits - 1)))

    def vars_of(self, scope: Scope, t):
        return [n for n, vt in scope.visible() if vt == t]

    def callers(self, scope: Scope, t):
        """Variables whose type is a1 -> ... -> an -> t, with the ai."""
        out = []
        for n, vt in scope.visible():
            params = []
            while isinstance(vt, Arrow):
                params.append(vt.param)
                vt = vt.result
                if vt == t:
                    out.append((n, list(params)))
        return out

    # -- the generator --------------------------------------------------------

    def gen(self, t, scope: Scope):
        """A well-typed term of type t in scope."""
        self.budget.nodes -= 1
        leaf = scope.depth >= MAX_DEPTH or self.budget.nodes <= 0
        options = self.productions(t, scope, leaf)
        return self.rng.weighted(options)()

    def productions(self, t, scope: Scope, leaf: bool):
        g, s = self.gen, scope.deeper()
        opts = []
        vars_t = self.vars_of(scope, t)
        if vars_t:
            opts.append((30 if leaf else 12, lambda: Var(self.rng.choice(vars_t))))
        if t == INT:
            opts.append((25 if leaf else 6, self.literal))
        elif t == BOOL:
            opts.append((25 if leaf else 4, lambda: BoolLit(self.rng.chance(0.5))))
        elif isinstance(t, Arrow):
            opts.append((25 if leaf else 14, lambda: self.lam(t, s)))
        if leaf:
            return opts
        if t == INT:
            for op, w in (("+", 8), ("-", 6), ("*", 6), ("//", 3), ("%", 3)):
                opts.append((w, lambda op=op: Bin(op, g(INT, s), self.divisor(s) if op in ("//", "%") else g(INT, s))))
        if t == BOOL:
            opts.append((10, lambda: Bin(self.rng.choice(["<", "=="]), g(INT, s), g(INT, s))))
        opts.append((6, lambda: If(g(BOOL, s), g(t, s), g(t, s))))
        opts.append((8, lambda: self.let(t, s)))
        opts.append((6, lambda: self.apply_lambda(t, s)))
        callers = self.callers(scope, t)
        if callers:
            opts.append((14, lambda: self.call(self.rng.choice(callers), s)))
        opts.append((1, lambda: Anno(g(t, s), t)))
        if self.budget.recs > 0 and t in (INT, BOOL):
            opts.append((4, lambda: self.rec(t, s)))
        return opts

    def divisor(self, scope: Scope):
        # Mostly nonzero literals; sometimes an expression that may be 0,
        # which is where RuntimeErrors come from.
        r = self.rng.below(10)
        if r < 6:
            n = 1 + self.rng.below(12)
            return Lit(n) if self.rng.chance(0.7) else Bin("-", Lit(0), Lit(n))
        return self.gen(INT, scope)

    def lam(self, t: Arrow, scope: Scope):
        x = self.name(scope)
        body = self.gen(t.result, scope.bind(x, t.param))
        return Lam(x, body)

    def let(self, t, scope: Scope):
        x = self.name(scope)
        vt = self.small_type()
        value = self.gen(vt, scope)
        annotate = self.rng.chance(0.12)
        return Let(x, vt if annotate else None, value, self.gen(t, scope.bind(x, vt)))

    def apply_lambda(self, t, scope: Scope):
        """(/x -> body) arg, or a function-valued expression applied."""
        at = self.small_type()
        fn = self.gen(Arrow(at, t), scope)
        return App(fn, self.gen(at, scope))

    def call(self, caller, scope: Scope):
        name, params = caller
        e = Var(name)
        for p in params:
            e = App(e, self.gen(p, scope))
        return e

    def rec(self, t, scope: Scope):
        """let rec f : Int -> t = /n -> if n < 1 then BASE else STEP in BODY

        STEP is built around `r`, the result of the one recursive call
        f (n - 1), and uses it once, so f runs in linear time and its
        result grows by a bounded amount per step. BODY calls f only on
        arguments reduced mod a small bound.
        """
        self.budget.recs -= 1
        # Fresh, so that neither can capture a variable that STEP or BASE
        # mean to refer to.
        f, n = self.fresh(), self.fresh()
        inner = scope.bind(n, INT)  # f deliberately not in scope here
        base = self.gen(t, inner)
        r = Var("__r")
        other = self.gen(t, inner)
        if t == INT:
            step = self.rng.weighted([
                (3, lambda: Bin("+", r, other)), (2, lambda: Bin("-", other, r)),
                (2, lambda: Bin("*", r, other if self.rng.chance(0.5) else Var(n))),
                (2, lambda: If(self.gen(BOOL, inner), r, other)),
            ])()
        else:
            step = self.rng.weighted([
                (2, lambda: If(self.gen(BOOL, inner), r, other)),
                (2, lambda: If(r, other, self.gen(BOOL, inner))),
            ])()
        call = App(Var(f), Bin("-", Var(n), Lit(1)))
        step = _replace_var(step, "__r", call)
        lam = Lam(n, If(Bin("<", Var(n), Lit(1)), base, step))
        ft = Arrow(INT, t)
        bound = 5 + self.rng.below(40)
        # BODY may only call f through `f (e % bound)`: give it a helper
        # variable of type Int -> t that is that, by binding a lambda.
        g, m = self.fresh(), self.fresh()
        safe = Lam(m, App(Var(f), Bin("%", Var(m), Lit(bound))))
        body = self.gen(t, scope.bind(g, ft))
        return LetRec(f, ft, lam, Let(g, None, safe, body))


def _replace_var(e, name: str, replacement):
    match e:
        case Var(n) if n == name:
            return replacement
        case Lam(p, b):
            return Lam(p, _replace_var(b, name, replacement))
        case App(f, a):
            return App(_replace_var(f, name, replacement), _replace_var(a, name, replacement))
        case Bin(op, l, r):
            return Bin(op, _replace_var(l, name, replacement), _replace_var(r, name, replacement))
        case If(c, a, b):
            return If(*(_replace_var(x, name, replacement) for x in (c, a, b)))
        case Let(n, t, v, b):
            return Let(n, t, _replace_var(v, name, replacement), _replace_var(b, name, replacement))
        case LetRec(n, t, v, b):
            return LetRec(n, t, _replace_var(v, name, replacement), _replace_var(b, name, replacement))
        case Anno(x, t):
            return Anno(_replace_var(x, name, replacement), t)
    return e


# ---------------------------------------------------------------------------
# Mutating
# ---------------------------------------------------------------------------


_NODES = (Lit, BoolLit, Var, Lam, App, Bin, If, Let, LetRec, Anno)


def _subterms(e, path=()):
    """Every (path, subterm), preorder. A path is a tuple of field names."""
    yield path, e
    for field in ("fn", "arg", "lhs", "rhs", "cond", "then", "other", "value", "body", "expr"):
        child = getattr(e, field, None)
        # Lit.value is a Python int, not a subterm.
        if isinstance(child, _NODES):
            yield from _subterms(child, path + (field,))


def _get(e, path):
    for f in path:
        e = getattr(e, f)
    return e


def _set(e, path, new):
    if not path:
        return new
    return replace(e, **{path[0]: _set(getattr(e, path[0]), path[1:], new)})


def mutate(e, rng: Rng):
    """_mutate_once until the term actually changes (some picks, such as
    replacing True with True, don't)."""
    for _ in range(50):
        m = _mutate_once(e, rng)
        if m != e:
            return m
    raise AssertionError("no mutation changed the term")


def _mutate_once(e, rng: Rng):
    """Break e in one place, in a way that usually makes it ill-typed:

    - a literal of the wrong type in place of an Int or Bool literal
    - an annotation changed to a different type
    - an argument replaced by a function, or a function by a literal
    - a variable replaced by an unbound one
    - a branch of an `if` swapped for a term of another type
    - an extra argument applied to a non-function
    """
    subs = list(_subterms(e))
    # f (n - 1) inside a let rec is what makes the loop terminate; changing
    # its argument could give a well-typed program that never stops.
    rec_names = {x.name for _, x in subs if isinstance(x, LetRec)}
    rec_calls = {p for p, x in subs if isinstance(x, App) and isinstance(x.fn, Var)
                 and x.fn.name in rec_names and isinstance(x.arg, Bin)}
    kinds = []
    lits = [p for p, x in subs if isinstance(x, (Lit, BoolLit))]
    annos = [p for p, x in subs if isinstance(x, (Anno, Let, LetRec)) and getattr(x, "type", None) is not None]
    apps = [p for p, x in subs if isinstance(x, App) and p not in rec_calls]
    vars_ = [p for p, x in subs if isinstance(x, Var)]
    ifs = [p for p, x in subs if isinstance(x, If)]
    if lits:
        kinds += [(5, "literal")]
    if annos:
        kinds += [(3, "annotation")]
    if apps:
        kinds += [(3, "argument"), (1, "function")]
    if vars_:
        kinds += [(2, "unbound")]
    if ifs:
        kinds += [(2, "branch")]
    kinds += [(2, "extra_arg")]
    kind = rng.weighted(kinds)
    if kind == "literal":
        p = rng.choice(lits)
        old = _get(e, p)
        new = BoolLit(rng.chance(0.5)) if isinstance(old, Lit) else Lit(rng.below(10))
        return _set(e, p, new)
    if kind == "annotation":
        p = rng.choice(annos)
        old = _get(e, p)
        t = old.type
        new_t = _other_type(t, rng)
        return _set(e, p, replace(old, type=new_t))
    if kind == "argument":
        p = rng.choice(apps)
        old = _get(e, p)
        new_arg = rng.choice([BoolLit(True), Lit(7), Lam("z", Var("z")), Lam("z", Lit(1))])
        return _set(e, p, replace(old, arg=new_arg))
    if kind == "function":
        p = rng.choice(apps)
        old = _get(e, p)
        return _set(e, p, replace(old, fn=rng.choice([Lit(3), BoolLit(False)])))
    if kind == "unbound":
        p = rng.choice(vars_)
        return _set(e, p, Var("undefined_" + str(rng.below(100))))
    if kind == "branch":
        p = rng.choice(ifs)
        old = _get(e, p)
        new = rng.choice([BoolLit(True), Lit(0), Lam("z", Var("z"))])
        return _set(e, p, replace(old, **{rng.choice(["then", "other"]): new}))
    # extra_arg: apply some subterm to one more argument.
    p, x = rng.choice(subs)
    return _set(e, p, App(x, Lit(rng.below(10))))


def _other_type(t, rng: Rng):
    candidates = [INT, BOOL, Arrow(INT, INT), Arrow(INT, BOOL), Arrow(BOOL, INT), Arrow(INT, Arrow(INT, INT))]
    candidates = [c for c in candidates if c != t]
    return rng.choice(candidates)


# ---------------------------------------------------------------------------
# Programs
# ---------------------------------------------------------------------------


def _target_type(rng: Rng):
    # Mostly Int: Int results have the widest spread of values, so no
    # single printed answer is common (a constant stub must fail).
    return rng.weighted([
        (88, INT), (9, BOOL), (1, Arrow(INT, INT)), (1, Arrow(BOOL, BOOL)),
        (1, Arrow(INT, Arrow(INT, INT))),
    ])


def term(seed: int):
    rng = Rng(seed)
    t = _target_type(rng)
    size = 8 + rng.below(40)
    return Gen(rng, Budget(nodes=size)).gen(t, Scope(())), t, rng


def program(seed: int) -> str:
    e, _, _ = term(seed)
    return show(e) + "\n"


def mutant(seed: int) -> str:
    e, _, rng = term(seed)
    return show(mutate(e, rng)) + "\n"


def tier(kind: str, seed: int) -> int:
    """The highest SPEC tier a generated program exercises: 4 if it has an
    integer literal past 2^53, else 3 if it is a mutant (whose point is the
    typechecker) or has an annotation outside `let rec`, else 2 if it has
    a `let rec`, else 1."""
    e, _, rng = term(seed)
    if kind == "mutant":
        e = mutate(e, rng)
    nodes = [x for _, x in _subterms(e)]
    if any(isinstance(x, Lit) and abs(x.value) >= 2**53 for x in nodes):
        return 4
    if kind == "mutant" or any(isinstance(x, Anno) or (isinstance(x, Let) and x.type) for x in nodes):
        return 3
    if any(isinstance(x, LetRec) for x in nodes):
        return 2
    return 1


SEEDS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "seeds.txt")
TYPECHECK_SEEDS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "typecheck_seeds.txt")


def seed_list(path: str = SEEDS) -> list[tuple[str, int]]:
    """[(kind, seed), ...] with kind "program" or "mutant"."""
    out = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                kind, seed = line.split()
                out.append((kind, int(seed)))
    return out


if __name__ == "__main__":
    seed = int(sys.argv[1])
    print(mutant(seed) if "--mutant" in sys.argv else program(seed), end="")
