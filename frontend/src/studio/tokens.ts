import type { Schemas } from "../api/client";

export type TokenMap = Record<string, Schemas["TokenValue"]>;

const TOKEN = /\{([a-z_]+(?:\.\d+)?)\}/g;

export interface Filled {
  text: string;
  used: string[];
  unknown: string[];
}

/** Replace `{token}`s with resolved values. Unknown tokens are left visible and reported. */
export function fillTokens(text: string, tokens: TokenMap): Filled {
  const used: string[] = [];
  const unknown: string[] = [];
  const out = text.replace(TOKEN, (whole, name: string) => {
    const t = tokens[name];
    if (!t) {
      unknown.push(name);
      return whole;
    }
    used.push(name);
    return t.value;
  });
  return { text: out, used, unknown };
}

export interface LintIssue {
  level: "block" | "warn";
  message: string;
}

/**
 * Check owner text: unknown tokens block export (they would print as `{name}`); digits
 * typed outside a token are flagged, because they are not linked to a measurement.
 */
export function lintText(field: string, text: string, tokens: TokenMap): LintIssue[] {
  const issues: LintIssue[] = [];
  for (const name of fillTokens(text, tokens).unknown)
    issues.push({ level: "block", message: `${field}: {${name}} is not a value of this scene` });
  const typed = text.replace(TOKEN, "").match(/\d+(?:[.,]\d+)?\s*%?/g);
  if (typed)
    issues.push({
      level: "warn",
      message: `${field}: ${typed.map((d) => `“${d.trim()}”`).join(", ")} typed by hand, not linked to a measurement; insert a value instead if it is one`,
    });
  return issues;
}
