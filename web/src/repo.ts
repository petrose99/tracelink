/** The public repository the footer and the check explanations link to. Set VITE_REPO_URL when building for
 * publishing (no trailing slash); while it is empty, the links show the file's path in the repository instead. */
export const REPO_URL: string = (import.meta.env.VITE_REPO_URL ?? "").replace(/\/+$/, "");

/** A file in the repository: its URL on the default branch, or null while REPO_URL is not set. */
export function repoFile(path: string): string | null {
  return REPO_URL ? `${REPO_URL}/blob/main/${path}` : null;
}
