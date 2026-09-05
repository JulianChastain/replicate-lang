// SPEC.md section 4: is there a type for the program? Inference by
// unification: each unannotated lambda parameter starts as an unknown,
// and unify() solves unknowns as the program constrains them.
import type { Expr, Ty } from "./ast.ts";
import { TypeError_ } from "./errors.ts";

// An unknown is solved by setting `ref`; following refs gives its type.
type T =
  | { k: "int" }
  | { k: "bool" }
  | { k: "fun"; param: T; result: T }
  | { k: "var"; id: number; ref: T | null };

const TINT: T = { k: "int" };
const TBOOL: T = { k: "bool" };

let nextId = 0;
const fresh = (): T => ({ k: "var", id: nextId++, ref: null });

function resolve(t: T): T {
  while (t.k === "var" && t.ref !== null) t = t.ref;
  return t;
}

function fromWritten(ty: Ty): T {
  switch (ty.t) {
    case "int":
      return TINT;
    case "bool":
      return TBOOL;
    case "fun":
      return { k: "fun", param: fromWritten(ty.param), result: fromWritten(ty.result) };
  }
}

function occurs(v: T & { k: "var" }, t: T): boolean {
  const stack = [t];
  while (stack.length) {
    const u = resolve(stack.pop()!);
    if (u === v) return true;
    if (u.k === "fun") stack.push(u.param, u.result);
  }
  return false;
}

function unify(a: T, b: T): void {
  const stack: [T, T][] = [[a, b]];
  while (stack.length) {
    const [x0, y0] = stack.pop()!;
    const x = resolve(x0);
    const y = resolve(y0);
    if (x === y) continue;
    if (x.k === "var") {
      if (occurs(x, y)) throw new TypeError_("infinite type");
      x.ref = y;
    } else if (y.k === "var") {
      if (occurs(y, x)) throw new TypeError_("infinite type");
      y.ref = x;
    } else if (x.k === "fun" && y.k === "fun") {
      stack.push([x.param, y.param], [x.result, y.result]);
    } else if (x.k !== y.k) {
      throw new TypeError_(`${x.k} is not ${y.k}`);
    }
  }
}

// Scopes as linked lists: extending is O(1), lookup finds the innermost.
type Env = { name: string; type: T; next: Env } | null;

function lookup(env: Env, name: string): T {
  for (let e = env; e !== null; e = e.next) if (e.name === name) return e.type;
  throw new TypeError_(`unbound variable ${name}`);
}

function infer(env: Env, e: Expr): T {
  switch (e.e) {
    case "int":
      return TINT;
    case "bool":
      return TBOOL;
    case "var":
      return lookup(env, e.name);
    case "lam": {
      const param = fresh();
      const result = infer({ name: e.param, type: param, next: env }, e.body);
      return { k: "fun", param, result };
    }
    case "app": {
      const fn = infer(env, e.fn);
      const arg = infer(env, e.arg);
      const result = fresh();
      unify(fn, { k: "fun", param: arg, result });
      return result;
    }
    case "bin": {
      unify(infer(env, e.lhs), TINT);
      unify(infer(env, e.rhs), TINT);
      return e.op === "==" || e.op === "<" ? TBOOL : TINT;
    }
    case "if": {
      unify(infer(env, e.cond), TBOOL);
      const a = infer(env, e.then);
      unify(a, infer(env, e.else));
      return a;
    }
    case "anno": {
      const t = fromWritten(e.type);
      unify(infer(env, e.expr), t);
      return t;
    }
    case "let": {
      const v = infer(env, e.value);
      if (e.type !== null) unify(v, fromWritten(e.type));
      return infer({ name: e.name, type: v, next: env }, e.body);
    }
    case "letrec": {
      const t = fromWritten(e.type);
      const inner: Env = { name: e.name, type: t, next: env };
      unify(infer(inner, e.value), t);
      return infer(inner, e.body);
    }
  }
}

export function typecheck(program: Expr): void {
  infer(null, program);
}
