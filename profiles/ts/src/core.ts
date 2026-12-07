export interface Summary {
  readonly project: string;
  readonly status: "ok" | "error";
  readonly count: number;
  readonly total: number;
}

export function parseValues(raw: string): number[] {
  const trimmed = raw.trim();
  if (trimmed.length === 0) {
    throw new Error("values must be non-empty");
  }
  const values: number[] = [];
  for (const part of trimmed.split(",")) {
    const token = part.trim();
    if (!/^\d+$/.test(token)) {
      throw new Error(`invalid non-negative integer: ${token}`);
    }
    const parsed = Number.parseInt(token, 10);
    if (!Number.isSafeInteger(parsed)) {
      throw new Error(`integer out of safe range: ${token}`);
    }
    values.push(parsed);
  }
  return values;
}

export function summarize(project: string, values: readonly number[]): Summary {
  if (values.length === 0) {
    throw new Error("values must be non-empty");
  }
  let total = 0;
  for (const v of values) {
    if (!Number.isInteger(v) || v < 0) {
      throw new Error(`negative or non-integer value not allowed: ${v}`);
    }
    total += v;
  }
  return {
    project,
    status: "ok",
    count: values.length,
    total,
  };
}
