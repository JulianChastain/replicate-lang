// minicore run FILE (SPEC.md section 1).
//
// The parser and typechecker recurse on the program's nesting, which
// SPEC.md allows to be 1,000 levels deep, so the work runs on a worker
// thread with a large stack. The evaluator doesn't recurse at all.
import { readFileSync } from "node:fs";
import { Worker, isMainThread, parentPort, workerData } from "node:worker_threads";
import { ParseError, RuntimeError_, TypeError_ } from "./errors.ts";
import { show, evaluate } from "./evaluate.ts";
import { lex } from "./lexer.ts";
import { parse } from "./parser.ts";
import { typecheck } from "./typecheck.ts";

function run(src: string): string {
  let program;
  try {
    program = parse(lex(src));
  } catch (err) {
    if (err instanceof ParseError) return `ParseError: ${err.message}`;
    throw err;
  }
  try {
    typecheck(program);
  } catch (err) {
    if (err instanceof TypeError_) return `TypeError: ${err.message}`;
    throw err;
  }
  try {
    return show(evaluate(program));
  } catch (err) {
    if (err instanceof RuntimeError_) return `RuntimeError: ${err.message}`;
    throw err;
  }
}

if (isMainThread) {
  const [command, file] = process.argv.slice(2);
  if (command !== "run" || file === undefined) {
    process.stderr.write("usage: minicore run FILE\n");
    process.exit(2);
  }
  const src = readFileSync(file, "utf8");
  const worker = new Worker(new URL(import.meta.url), {
    workerData: src,
    resourceLimits: { stackSizeMb: 256, maxOldGenerationSizeMb: 1800 },
  });
  worker.on("message", (line: string) => {
    process.stdout.write(line + "\n");
    process.exitCode = /^(ParseError|TypeError|RuntimeError)/.test(line) ? 1 : 0;
  });
  worker.on("error", (err) => {
    process.stderr.write(`internal error: ${err.stack ?? err}\n`);
    process.exitCode = 70;
  });
} else {
  parentPort!.postMessage(run(workerData as string));
}
