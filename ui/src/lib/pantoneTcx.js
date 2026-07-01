import pantoneIndex from '@/data/pantone-tcx-index.json';

const TCX_CODE_RE = /(\d{2})[-\s]?(\d{4})/;

/**
 * Normalize user Pantone TCX input to canonical code, e.g. "12-1403".
 * Accepts: "12-1403", "12-1403 TCX", "PANTONE 12-1403 TCX", "12 1403".
 */
export function normalizePantoneTcxCode(input) {
  const raw = String(input || '').trim();
  if (!raw) return null;

  const withoutPrefix = raw
    .replace(/^pantone\s*/i, '')
    .replace(/\s*tcx\s*$/i, '')
    .trim();

  const match = withoutPrefix.match(TCX_CODE_RE);
  if (!match) return null;

  return `${match[1]}-${match[2]}`;
}

/**
 * Look up Pantone TCX by code. Returns null if not in index.
 * @returns {{ tcx: string, name: string, hex: string } | null}
 */
export function lookupPantoneTcx(input) {
  const tcx = normalizePantoneTcxCode(input);
  if (!tcx) return null;

  const entry = pantoneIndex[tcx];
  if (!entry) return null;

  return {
    tcx,
    name: entry.n,
    hex: entry.h,
  };
}

export function isPantoneTcxInput(input) {
  return normalizePantoneTcxCode(input) !== null;
}
