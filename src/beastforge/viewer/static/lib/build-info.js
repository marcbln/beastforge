/**
 * Deployment metadata written by the Pages workflow as `build.json`.
 *
 * The static export is deliberately byte-deterministic, so commit identity and
 * build time are produced next to the bundle after the export. A local server
 * or a hand-run export has no `build.json`; readers return `null` and the
 * footer stays hidden.
 */

const SHORT_COMMIT_LENGTH = 7;

/** Fetch deployment metadata, or `null` when it is missing or unreadable. */
export async function fetchBuildInfo(url = "build.json") {
  try {
    const response = await fetch(url, { cache: "no-store" });
    if (!response.ok) return null;
    const payload = await response.json();
    return payload && typeof payload === "object" ? payload : null;
  } catch {
    return null;
  }
}

/** Format an ISO timestamp as a compact UTC string, or `""` when unusable. */
export function formatBuiltAt(value) {
  if (typeof value !== "string" || value === "") return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const pad = (number) => String(number).padStart(2, "0");
  return (
    `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())}` +
    ` ${pad(date.getUTCHours())}:${pad(date.getUTCMinutes())} UTC`
  );
}

/** Return the display commit id, or `""` when the metadata has none. */
export function commitLabel(info) {
  if (typeof info.commit === "string" && info.commit !== "") {
    return info.commit.slice(0, SHORT_COMMIT_LENGTH);
  }
  if (typeof info.shortCommit === "string" && info.shortCommit !== "") {
    return info.shortCommit;
  }
  return "";
}
