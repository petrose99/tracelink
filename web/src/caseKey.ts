/** A firm or a group case key (member refs joined by +). */
export const CASE_KEY = /^NV-T-\d+(\+NV-T-\d+)*$/;

/** A case key from the hash's query. URLSearchParams reads a bare "+" as a space, so spaces are read back as "+"
 * (#/graph?case=NV-T-043+NV-T-044 as typed or pasted); the app itself writes %2B. */
export const caseQ = (q: URLSearchParams, name: string): string => (q.get(name) ?? "").trim().replace(/ +/g, "+");

/** The Graph page opened on a case: a group key draws every member at once. */
export const graphHref = (key: string, check?: string): string =>
  `#/graph?case=${encodeURIComponent(key)}${check ? `&check=${check}` : ""}`;
