// SPEC.md section 2.
import { ParseError } from "./errors.ts";

export type Token =
  | { kind: "int"; value: bigint }
  | { kind: "ident"; name: string }
  | { kind: "upper"; name: "True" | "False" | "Int" | "Bool" }
  | { kind: "kw"; name: "let" | "rec" | "in" | "if" | "then" | "else" }
  | { kind: "sym"; sym: string }
  | { kind: "eof" };

const KEYWORDS = new Set(["let", "rec", "in", "if", "then", "else"]);
const RESERVED = new Set(["match", "with", "type", "forall"]);
const UPPER = new Set(["True", "False", "Int", "Bool"]);

function isDigit(c: string): boolean {
  return c >= "0" && c <= "9";
}
function isLower(c: string): boolean {
  return (c >= "a" && c <= "z") || c === "_";
}
function isUpper(c: string): boolean {
  return c >= "A" && c <= "Z";
}
function isIdentChar(c: string): boolean {
  return isLower(c) || isUpper(c) || isDigit(c);
}
const WHITESPACE = new Set([" ", "\t", "\n", "\r", "\f", "\v"]);

export function lex(src: string): Token[] {
  for (let i = 0; i < src.length; i++) {
    if (src.charCodeAt(i) > 127) throw new ParseError("non-ASCII character");
  }
  const out: Token[] = [];
  let i = 0;
  while (i < src.length) {
    const c = src[i];
    if (WHITESPACE.has(c)) {
      i++;
    } else if (c === "-" && src[i + 1] === "-") {
      while (i < src.length && src[i] !== "\n") i++;
    } else if (isDigit(c)) {
      let j = i;
      while (j < src.length && isDigit(src[j])) j++;
      out.push({ kind: "int", value: BigInt(src.slice(i, j)) });
      i = j;
    } else if (isLower(c) || isUpper(c)) {
      let j = i;
      while (j < src.length && isIdentChar(src[j])) j++;
      const word = src.slice(i, j);
      i = j;
      if (isUpper(c)) {
        if (!UPPER.has(word)) throw new ParseError(`unknown name ${word}`);
        out.push({ kind: "upper", name: word as "True" | "False" | "Int" | "Bool" });
      } else if (word === "_") {
        throw new ParseError("_ is not an identifier");
      } else if (RESERVED.has(word)) {
        throw new ParseError(`${word} is reserved`);
      } else if (KEYWORDS.has(word)) {
        out.push({ kind: "kw", name: word as "let" });
      } else {
        out.push({ kind: "ident", name: word });
      }
    } else {
      const two = src.slice(i, i + 2);
      if (two === "->" || two === "//" || two === "==") {
        out.push({ kind: "sym", sym: two });
        i += 2;
      } else if ("()/+-*%<=:".includes(c)) {
        out.push({ kind: "sym", sym: c });
        i++;
      } else {
        throw new ParseError(`unexpected character ${JSON.stringify(c)}`);
      }
    }
  }
  out.push({ kind: "eof" });
  return out;
}
