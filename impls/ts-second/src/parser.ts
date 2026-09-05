// SPEC.md section 3, by recursive descent: one function per rule.
import type { BinOp, Expr, Ty } from "./ast.ts";
import { BOOL, INT } from "./ast.ts";
import { ParseError } from "./errors.ts";
import type { Token } from "./lexer.ts";

export function parse(tokens: Token[]): Expr {
  let pos = 0;
  const peek = (): Token => tokens[pos];
  const isSym = (s: string): boolean => {
    const t = tokens[pos];
    return t.kind === "sym" && t.sym === s;
  };
  const isKw = (k: string): boolean => {
    const t = tokens[pos];
    return t.kind === "kw" && t.name === k;
  };
  const expectSym = (s: string): void => {
    if (!isSym(s)) throw new ParseError(`expected ${s}`);
    pos++;
  };
  const expectKw = (k: string): void => {
    if (!isKw(k)) throw new ParseError(`expected ${k}`);
    pos++;
  };
  const expectIdent = (): string => {
    const t = peek();
    if (t.kind !== "ident") throw new ParseError("expected an identifier");
    pos++;
    return t.name;
  };

  function type(): Ty {
    const param = typeAtom();
    if (isSym("->")) {
      pos++;
      return { t: "fun", param, result: type() };
    }
    return param;
  }

  function typeAtom(): Ty {
    const t = peek();
    if (t.kind === "upper" && t.name === "Int") {
      pos++;
      return INT;
    }
    if (t.kind === "upper" && t.name === "Bool") {
      pos++;
      return BOOL;
    }
    if (isSym("(")) {
      pos++;
      const inner = type();
      expectSym(")");
      return inner;
    }
    throw new ParseError("expected a type");
  }

  function expr(): Expr {
    if (isSym("/")) {
      pos++;
      const param = expectIdent();
      expectSym("->");
      return { e: "lam", param, body: expr() };
    }
    if (isKw("let")) {
      pos++;
      if (isKw("rec")) {
        pos++;
        const name = expectIdent();
        expectSym(":");
        const ty = type();
        expectSym("=");
        const value = expr();
        if (value.e !== "lam") throw new ParseError("let rec must bind a lambda");
        expectKw("in");
        return { e: "letrec", name, type: ty, value, body: expr() };
      }
      const name = expectIdent();
      let ty: Ty | null = null;
      if (isSym(":")) {
        pos++;
        ty = type();
      }
      expectSym("=");
      const value = expr();
      expectKw("in");
      return { e: "let", name, type: ty, value, body: expr() };
    }
    if (isKw("if")) {
      pos++;
      const cond = expr();
      expectKw("then");
      const then = expr();
      expectKw("else");
      return { e: "if", cond, then, else: expr() };
    }
    return cmp();
  }

  function cmp(): Expr {
    const lhs = add();
    if (isSym("==") || isSym("<")) {
      const op = (peek() as { sym: string }).sym as BinOp;
      pos++;
      const rhs = add();
      if (isSym("==") || isSym("<")) throw new ParseError("comparisons don't associate");
      return { e: "bin", op, lhs, rhs };
    }
    return lhs;
  }

  function add(): Expr {
    let lhs = mul();
    while (isSym("+") || isSym("-")) {
      const op = (peek() as { sym: string }).sym as BinOp;
      pos++;
      lhs = { e: "bin", op, lhs, rhs: mul() };
    }
    return lhs;
  }

  function mul(): Expr {
    let lhs = app();
    while (isSym("*") || isSym("//") || isSym("%")) {
      const op = (peek() as { sym: string }).sym as BinOp;
      pos++;
      lhs = { e: "bin", op, lhs, rhs: app() };
    }
    return lhs;
  }

  function startsAtom(): boolean {
    const t = peek();
    return (
      t.kind === "int" ||
      t.kind === "ident" ||
      (t.kind === "upper" && (t.name === "True" || t.name === "False")) ||
      isSym("(")
    );
  }

  function app(): Expr {
    let fn = atom();
    while (startsAtom()) fn = { e: "app", fn, arg: atom() };
    return fn;
  }

  function atom(): Expr {
    const t = peek();
    if (t.kind === "int") {
      pos++;
      return { e: "int", value: t.value };
    }
    if (t.kind === "ident") {
      pos++;
      return { e: "var", name: t.name };
    }
    if (t.kind === "upper" && (t.name === "True" || t.name === "False")) {
      pos++;
      return { e: "bool", value: t.name === "True" };
    }
    if (isSym("(")) {
      pos++;
      const inner = expr();
      if (isSym(":")) {
        pos++;
        const ty = type();
        expectSym(")");
        return { e: "anno", expr: inner, type: ty };
      }
      expectSym(")");
      return inner;
    }
    throw new ParseError("expected an expression");
  }

  const program = expr();
  if (peek().kind !== "eof") throw new ParseError("unexpected input after the program");
  return program;
}
