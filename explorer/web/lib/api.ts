// Types mirror the bundle written by `medsignal.app.export` (served by explorer/server).

export type DrugEntry = {
  key: string;
  slug: string;
  names: string[];
  epc: string | null;
  reviews: number;
  review_signals: number;
  shared_signals: number;
  stopped_rate: number | null;
  ae_stop_rate: number | null;
};

export type Quote = { text: string; hl: [number, number]; rating: number; date: string };

export type SignalRow = {
  pt: string;
  rev_a: number;
  rev_n_drug: number;
  rev_review_rate: number;
  rev_prr: number;
  rev_prr_lo: number;
  rev_prr_hi: number | null;
  rev_signal_evans: boolean;
  faers_a: number | null;
  faers_prr: number | null;
  faers_prr_lo: number | null;
  faers_prr_hi: number | null;
  faers_signal_evans: boolean | null;
  label_available: boolean;
  on_label: boolean | null;
  review_only: boolean | null;
  quotes: Quote[];
};

export type StopProfile = {
  reviews: number;
  stopped: number;
  stopped_rate: number;
  stopped_lo: number;
  stopped_hi: number;
  ae_stop_rate: number;
  ae_stop_lo: number;
  ae_stop_hi: number;
  [k: string]: number;
};

export type DrugDetail = {
  key: string;
  slug: string;
  names: string[];
  epc: string | null;
  reviews: number;
  mean_rating: number | null;
  effectiveness: Record<string, number>;
  stop: StopProfile;
  top_quit_pts: [string, number][];
  signals: SignalRow[];
  faers_top: { pt: string; a: number; prr: number; prr_lo: number }[];
};

export type ClassEntry = StopProfile & {
  epc: string;
  ingredients: number;
  top_quit_pts: [string, number][];
  drugs: string[];
};

export type Meta = {
  disclaimer: string;
  attribution: string;
  git_sha: string;
  built_utc: string;
  signals: {
    ingredients: number;
    review_signals_evans: number;
    review_signals_also_faers_signal: number;
    review_signals_on_label: number;
    review_signals_with_label_checked: number;
    faers_signals_evans: number;
    case_study: { ingredient: string; rows: Record<string, number | boolean | string | null>[] };
  };
  stop_profiles: {
    reviews: number;
    stopped_or_planned: number;
    reason_shares_of_stops: Record<string, number>;
  };
};

// Same origin in production (the Rust server serves this app); set NEXT_PUBLIC_API_BASE in dev.
const BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";

export async function api<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}/api${path}`);
  if (!res.ok) throw new Error(res.status === 404 ? "not-found" : `HTTP ${res.status}`);
  return (await res.json()) as T;
}

export const REASONS: Record<string, string> = {
  adverse_event: "Side effects",
  lack_of_efficacy: "Didn't work",
  cost_access: "Cost or access",
  convenience: "Inconvenient",
  course_completed: "Finished the course",
  pregnancy_related: "Pregnancy",
  clinician_decision: "Doctor's decision",
  other: "Other",
};

/** "ABDOMINAL PAIN UPPER" -> "Abdominal pain upper" (MedDRA terms are upper-case in FAERS). */
export function ptLabel(pt: string): string {
  const s = pt.toLowerCase().replace(/\^/g, "'");
  return s.charAt(0).toUpperCase() + s.slice(1);
}

export function pct(x: number | null | undefined, digits = 0): string {
  return x == null ? "n/a" : `${(x * 100).toFixed(digits)}%`;
}

export function displayName(d: { key: string; names: string[] }): string {
  return d.key.replace(/(^|\s|\/\s)([a-z])/g, (_, a: string, b: string) => a + b.toUpperCase());
}
