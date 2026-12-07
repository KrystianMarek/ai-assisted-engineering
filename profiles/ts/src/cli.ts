import { parseValues, summarize } from "./core.js";

export function runCli(args: readonly string[]): string {
  let rawValues: string | undefined;
  for (let i = 0; i < args.length; i += 1) {
    const arg = args[i];
    if (arg === "--values") {
      const next = args[i + 1];
      if (next === undefined) {
        throw new Error("--values requires an argument");
      }
      rawValues = next;
      i += 1;
    } else {
      throw new Error(`unknown argument: ${arg ?? ""}`);
    }
  }
  if (rawValues === undefined) {
    throw new Error("--values is required");
  }
  const values = parseValues(rawValues);
  return JSON.stringify(summarize("{{PROJECT_NAME}}", values));
}

if (import.meta.url === `file://${process.argv[1] ?? ""}`) {
  try {
    process.stdout.write(`${runCli(process.argv.slice(2))}\n`);
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    process.stderr.write(`error: ${message}\n`);
    process.exit(2);
  }
}
