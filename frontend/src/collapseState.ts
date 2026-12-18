/** Lists longer than this start collapsed; shorter ones start open. */
export const COLLAPSE_THRESHOLD = 6

/** Initial open state: what was remembered, else the explicit default, else by item count. */
export function initialOpen(stored: boolean | null, defaultOpen?: boolean, count?: number): boolean {
  return stored ?? defaultOpen ?? (count === undefined || count <= COLLAPSE_THRESHOLD)
}
