// Group refs shown whole.
/** A group ref as its ids joined by " + ", each id kept on one line (fin1: "NV-T-" no longer breaks from "047"). */
export function GroupIds({ ids }: { ids: string[] }) {
  return <>{ids.map((x, i) => <span key={x}>{i ? " + " : ""}<span className="id-nw">{x}</span></span>)}</>;
}
