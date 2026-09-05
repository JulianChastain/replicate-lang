// Expressions and written types.

export type Ty = { t: "int" } | { t: "bool" } | { t: "fun"; param: Ty; result: Ty };

export const INT: Ty = { t: "int" };
export const BOOL: Ty = { t: "bool" };

export type BinOp = "+" | "-" | "*" | "//" | "%" | "==" | "<";

export type Expr =
  | { e: "int"; value: bigint }
  | { e: "bool"; value: boolean }
  | { e: "var"; name: string }
  | { e: "lam"; param: string; body: Expr }
  | { e: "app"; fn: Expr; arg: Expr }
  | { e: "bin"; op: BinOp; lhs: Expr; rhs: Expr }
  | { e: "if"; cond: Expr; then: Expr; else: Expr }
  | { e: "anno"; expr: Expr; type: Ty }
  | { e: "let"; name: string; type: Ty | null; value: Expr; body: Expr }
  | { e: "letrec"; name: string; type: Ty; value: Expr & { e: "lam" }; body: Expr };
