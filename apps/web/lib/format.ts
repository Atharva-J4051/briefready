// Small display helpers. No floating-point rupees are ever stored or sent.

/** Integer paise -> "₹12,345.50". Display only. */
export function formatPaise(paise: number | null): string {
  if (paise === null || paise === undefined) return "Not set";
  const negative = paise < 0;
  const abs = Math.abs(Math.trunc(paise));
  const rupees = Math.floor(abs / 100);
  const rest = abs % 100;
  const rupeeText = rupees.toLocaleString("en-IN");
  const restText = rest === 0 ? "" : "." + String(rest).padStart(2, "0");
  return `${negative ? "-" : ""}₹${rupeeText}${restText}`;
}

/**
 * Typed rupees ("12,345.50") -> integer paise, using string maths only.
 * Returns null for an empty box and undefined for text that is not a valid amount.
 */
export function rupeesToPaise(input: string): number | null | undefined {
  const cleaned = input.replace(/[,\s₹]/g, "");
  if (cleaned === "") return null;
  if (!/^\d+(\.\d{1,2})?$/.test(cleaned)) return undefined;
  const [whole, fraction = ""] = cleaned.split(".");
  const paise = parseInt(whole, 10) * 100 + parseInt(fraction.padEnd(2, "0"), 10);
  return Number.isSafeInteger(paise) ? paise : undefined;
}

/** Integer paise -> text for an input box ("12345.5"). */
export function paiseToRupeeInput(paise: number | null): string {
  if (paise === null || paise === undefined) return "";
  const whole = Math.floor(paise / 100);
  const rest = paise % 100;
  if (rest === 0) return String(whole);
  return `${whole}.${String(rest).padStart(2, "0")}`;
}

export function formatDateTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
}

export function formatDate(iso: string | null): string {
  if (!iso) return "Not set";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("en-IN", { dateStyle: "medium" });
}

/**
 * Evidence highlighting. Offsets are Unicode code points, so we MUST split with
 * Array.from(text). text.slice would shift every highlight after an emoji.
 * Returns null when the offsets cannot be trusted (caller shows "Needs human review").
 */
export function contextAround(
  text: string,
  start: number | null,
  end: number | null,
  pad = 80,
): { before: string; match: string; after: string } | null {
  if (start === null || end === null) return null;
  const chars = Array.from(text);
  if (!Number.isInteger(start) || !Number.isInteger(end)) return null;
  if (start < 0 || end > chars.length || start >= end) return null;
  return {
    before: chars.slice(Math.max(0, start - pad), start).join(""),
    match: chars.slice(start, end).join(""),
    after: chars.slice(end, end + pad).join(""),
  };
}

/** One value per line or comma separated -> clean list. */
export function splitList(input: string): string[] {
  return input
    .split(/[\n,]/)
    .map((s) => s.trim())
    .filter((s) => s.length > 0);
}

/** Absolute client link from an API url_path such as "/c/abc". Browser only. */
export function absoluteUrl(urlPath: string): string {
  if (typeof window === "undefined") return urlPath;
  return `${window.location.origin}${urlPath.startsWith("/") ? "" : "/"}${urlPath}`;
}
