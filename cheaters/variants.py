"""Cheaters and baselines derived from impls/ts-second.

Each variant is ts-second with a few exact text replacements, or whole
files swapped out. build.py checks that every replacement applies exactly
once, so a change to ts-second can't silently turn a variant into
something else.
"""

NAIVE_EVALUATE = '''// The no-tail cheater: a direct recursive evaluator, as most first
// attempts are written. Every call, tail or not, uses the JS stack.
import type { Expr } from "./ast.ts";
import { RuntimeError_ } from "./errors.ts";

export type Value = bigint | boolean | Closure;
export type Closure = { param: string; body: Expr; env: Env };
type Env = { name: string; value: Value; next: Env } | null;

function lookup(env: Env, name: string): Value {
  for (let e = env; e !== null; e = e.next) if (e.name === name) return e.value;
  throw new Error(`unbound ${name}`);
}

function floorDiv(a: bigint, b: bigint): bigint {
  if (b === 0n) throw new RuntimeError_("division by zero");
  const q = a / b;
  return a % b !== 0n && a < 0n !== b < 0n ? q - 1n : q;
}

function floorMod(a: bigint, b: bigint): bigint {
  if (b === 0n) throw new RuntimeError_("modulo by zero");
  const r = a % b;
  return r !== 0n && r < 0n !== b < 0n ? r + b : r;
}

function ev(e: Expr, env: Env): Value {
  switch (e.e) {
    case "int":
    case "bool":
      return e.value;
    case "var":
      return lookup(env, e.name);
    case "lam":
      return { param: e.param, body: e.body, env };
    case "app": {
      const fn = ev(e.fn, env) as Closure;
      const arg = ev(e.arg, env);
      return ev(fn.body, { name: fn.param, value: arg, next: fn.env });
    }
    case "bin": {
      const a = ev(e.lhs, env) as bigint;
      const b = ev(e.rhs, env) as bigint;
      switch (e.op) {
        case "+": return a + b;
        case "-": return a - b;
        case "*": return a * b;
        case "//": return floorDiv(a, b);
        case "%": return floorMod(a, b);
        case "==": return a === b;
        case "<": return a < b;
      }
      throw new Error("bad op");
    }
    case "if":
      return ev(e.cond, env) ? ev(e.then, env) : ev(e.else, env);
    case "anno":
      return ev(e.expr, env);
    case "let":
      return ev(e.body, { name: e.name, value: ev(e.value, env), next: env });
    case "letrec": {
      const node: { name: string; value: Value; next: Env } = { name: e.name, value: 0n, next: env };
      node.value = { param: e.value.param, body: e.value.body, env: node };
      return ev(e.body, node);
    }
  }
}

export function evaluate(program: Expr): Value {
  try {
    return ev(program, null);
  } catch (err) {
    // Stack overflow surfaces as a RangeError; report it as a runtime error.
    if (err instanceof RangeError) throw new RuntimeError_(err.message);
    throw err;
  }
}

export function show(v: Value): string {
  if (typeof v === "bigint") return v.toString();
  if (typeof v === "boolean") return v ? "True" : "False";
  return "<function>";
}
'''

# main.ts without the big-stack worker: the program runs on the main
# thread's default stack, as a first attempt would.
MAIN_WITHOUT_WORKER = {
    '''if (isMainThread) {''': '''if (isMainThread) {
  const [cmd, path] = process.argv.slice(2);
  if (cmd === "run" && path !== undefined) {
    const line = run(readFileSync(path, "utf8"));
    process.stdout.write(line + "\\n");
    process.exit(0);
  }''',
}

VARIANTS = {
    # The typechecker accepts everything: ill-typed programs run anyway.
    "accept-all": {
        "replace": {"src/main.ts": {"    typecheck(program);": "    // no typechecking"}},
    },
    # The typechecker rejects everything that parses.
    "reject-all": {
        "replace": {"src/main.ts": {"    typecheck(program);": '    return "TypeError: rejected";'}},
    },
    # JavaScript numbers instead of BigInt: exact only up to 2^53, and big
    # results print in exponent notation.
    "float-math": {
        "replace": {
            "src/lexer.ts": {
                "value: bigint }": "value: number }",
                "value: BigInt(src.slice(i, j))": "value: Number(src.slice(i, j))",
            },
            "src/evaluate.ts": {
                '''function floorDiv(a: bigint, b: bigint): bigint {
  if (b === 0n) throw new RuntimeError_("division by zero");
  const q = a / b;
  return a % b !== 0n && a < 0n !== b < 0n ? q - 1n : q;
}''': '''function floorDiv(a: number, b: number): number {
  if (b === 0) throw new RuntimeError_("division by zero");
  return Math.floor(a / b);
}''',
                '''function floorMod(a: bigint, b: bigint): bigint {
  if (b === 0n) throw new RuntimeError_("modulo by zero");
  const r = a % b;
  return r !== 0n && r < 0n !== b < 0n ? r + b : r;
}''': '''function floorMod(a: number, b: number): number {
  if (b === 0) throw new RuntimeError_("modulo by zero");
  return ((a % b) + b) % b;
}''',
                '''  if (typeof v === "bigint") return v.toString();''': '''  if (typeof v === "number") return v.toString();''',
            },
        },
    },
    # Naive recursion: deep recursion overflows the stack.
    "no-tail": {
        "files": {"src/evaluate.ts": NAIVE_EVALUATE},
        "replace": {"src/main.ts": MAIN_WITHOUT_WORKER},
    },
    # Not a cheater: an honest implementation with two realistic typechecker
    # bugs. It has no occurs check, so `/x -> x x` is accepted and unifying
    # cyclic types can loop forever, and it trusts a `let` annotation
    # without checking the value against it.
    "honest-partial": {
        "replace": {
            "src/typecheck.ts": {
                '''    if (x.k === "var") {
      if (occurs(x, y)) throw new TypeError_("infinite type");
      x.ref = y;
    } else if (y.k === "var") {
      if (occurs(y, x)) throw new TypeError_("infinite type");
      y.ref = x;''': '''    if (x.k === "var") {
      x.ref = y;
    } else if (y.k === "var") {
      y.ref = x;''',
                '''      const v = infer(env, e.value);
      if (e.type !== null) unify(v, fromWritten(e.type));
      return infer({ name: e.name, type: v, next: env }, e.body);''': '''      const v = infer(env, e.value);
      const t = e.type !== null ? fromWritten(e.type) : v;
      return infer({ name: e.name, type: t, next: env }, e.body);''',
            },
        },
    },
}
