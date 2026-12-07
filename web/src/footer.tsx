import blind2 from "../../results/blind-2.json";
import { REPO_URL, repoFile } from "./repo";

/** A link into the repository, or the file's path in plain text while the repository URL is not set (sh1 §4.7). */
export function RepoLink({ path, children }: { path: string; children: React.ReactNode }) {
  const href = repoFile(path);
  return href ? <a href={href}>{children}</a> : <span>{children} <span className="mono">({path})</span></span>;
}

/** The footer: what the data is, who decides, the blind result (read from results/blind-2.json, never typed) and the
 * repository's pages on how it was tested, what a flag does not tell you and the third-party notices. */
export function Footer() {
  const s = blind2.summary;
  return (
    <footer>
      <div className="footer-lines">
        <p>Tracelink runs on Relate, on Norvale, a made-up country: every firm, person and amount (XTS) is invented.</p>
        <p>A check raises a question; an officer decides.</p>
        <p>
          Blind test: {s.caught} of {s.schemes} hidden schemes caught, {s.lookalikesFlagged} of {s.lookalikes} lawful lookalikes questioned
          {" · "}<RepoLink path="docs/BLIND-TEST.md">How it was tested</RepoLink>
        </p>
        <p>
          <RepoLink path="docs/LIMITS.md">What a flag does not tell you</RepoLink>
          {" · "}<RepoLink path="web/THIRD-PARTY.md">Third-party notices</RepoLink>
          {REPO_URL ? <>{" · "}<a href={REPO_URL}>Source and README</a></> : null}
        </p>
      </div>
    </footer>
  );
}
