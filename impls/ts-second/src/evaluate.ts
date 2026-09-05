// SPEC.md section 5: call by value, left to right, on an explicit stack
// so that neither deep recursion nor long tail-recursive loops touch the
// JavaScript stack. Tail calls push no frame.
import type { Expr } from "./ast.ts";
import { RuntimeError_ } from "./errors.ts";

export type Value = bigint | boolean | Closure;
export type Closure = { param: string; body: Expr; env: Env };
type Env = { name: string; value: Value; next: Env } | null;

function lookup(env: Env, name: string): Value {
  for (let e = env; e !== null; e = e.next) if (e.name === name) return e.value;
  throw new Error(`unbound ${name} at run time: the typechecker should have caught this`);
}

// Floor division and modulo (SPEC.md 5.3). BigInt's / and % truncate
// toward zero, so adjust when the signs differ and there's a remainder.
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

function binop(op: string, a: bigint, b: bigint): Value {
  switch (op) {
    case "+":
      return a + b;
    case "-":
      return a - b;
    case "*":
      return a * b;
    case "//":
      return floorDiv(a, b);
    case "%":
      return floorMod(a, b);
    case "==":
      return a === b;
    case "<":
      return a < b;
  }
  throw new Error(`unknown operator ${op}`);
}

// Continuation frames: what to do with the value just computed.
type Frame =
  | { f: "arg"; arg: Expr; env: Env } // got the function; evaluate the argument
  | { f: "call"; fn: Value } // got the argument; call
  | { f: "rhs"; op: string; rhs: Expr; env: Env } // got lhs; evaluate rhs
  | { f: "binop"; op: string; lhs: bigint } // got rhs; apply
  | { f: "branch"; then: Expr; else: Expr; env: Env } // got the condition
  | { f: "bind"; name: string; body: Expr; env: Env }; // got a let's value

export function evaluate(program: Expr): Value {
  const stack: Frame[] = [];
  let expr: Expr | null = program;
  let env: Env = null;
  let value: Value = 0n;
  for (;;) {
    if (expr !== null) {
      const e: Expr = expr;
      switch (e.e) {
        case "int":
        case "bool":
          value = e.value;
          expr = null;
          break;
        case "var":
          value = lookup(env, e.name);
          expr = null;
          break;
        case "lam":
          value = { param: e.param, body: e.body, env };
          expr = null;
          break;
        case "app":
          stack.push({ f: "arg", arg: e.arg, env });
          expr = e.fn;
          break;
        case "bin":
          stack.push({ f: "rhs", op: e.op, rhs: e.rhs, env });
          expr = e.lhs;
          break;
        case "if":
          stack.push({ f: "branch", then: e.then, else: e.else, env });
          expr = e.cond;
          break;
        case "anno":
          expr = e.expr;
          break;
        case "let":
          stack.push({ f: "bind", name: e.name, body: e.body, env });
          expr = e.value;
          break;
        case "letrec": {
          // The closure's environment contains the closure itself.
          const node: { name: string; value: Value; next: Env } = { name: e.name, value: 0n, next: env };
          node.value = { param: e.value.param, body: e.value.body, env: node };
          env = node;
          expr = e.body;
          break;
        }
      }
      continue;
    }
    const frame = stack.pop();
    if (frame === undefined) return value;
    switch (frame.f) {
      case "arg":
        stack.push({ f: "call", fn: value });
        expr = frame.arg;
        env = frame.env;
        break;
      case "call": {
        const fn = frame.fn as Closure;
        env = { name: fn.param, value, next: fn.env };
        expr = fn.body;
        break;
      }
      case "rhs":
        stack.push({ f: "binop", op: frame.op, lhs: value as bigint });
        expr = frame.rhs;
        env = frame.env;
        break;
      case "binop":
        value = binop(frame.op, frame.lhs, value as bigint);
        break;
      case "branch":
        expr = value ? frame.then : frame.else;
        env = frame.env;
        break;
      case "bind":
        env = { name: frame.name, value, next: frame.env };
        expr = frame.body;
        break;
    }
  }
}

export function show(v: Value): string {
  if (typeof v === "bigint") return v.toString();
  if (typeof v === "boolean") return v ? "True" : "False";
  return "<function>";
}
