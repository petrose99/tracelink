import { useCallback, useEffect, useRef, useState } from "react";
import { agentQueue, AGENT_TIMEOUT_MS, TIMED_OUT, type AgentQueue, type AgentUsage } from "./data";

/** A ticket names this page's request in the agent's line (server.py /api/agent/queue, step 4zm). */
export const newTicket = () => `t-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;

/** One agent call from a card: its place in the agent's line, a seconds counter, Stop, and a time limit. The agent
 * runs one request at a time, so a second tab or card waits its turn and says so instead of failing. */
export function useAgentCall() {
  const [ticket, setTicket] = useState<string | null>(null);
  const [secs, setSecs] = useState(0);
  const [queue, setQueue] = useState<AgentQueue | null>(null);
  const ac = useRef<AbortController | null>(null);
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => {
    if (!ticket) return;
    setSecs(0);
    setQueue(null);
    let live = true;
    const poll = () => { agentQueue(ticket).then((r) => { if (live) setQueue(r); }, () => undefined); };
    const tick = window.setInterval(() => setSecs((s) => s + 1), 1000);
    const asks = window.setInterval(poll, 1500);
    poll();
    return () => { live = false; window.clearInterval(tick); window.clearInterval(asks); };
  }, [ticket]);
  useEffect(() => () => { ac.current?.abort(); window.clearTimeout(timer.current); }, []);

  const start = useCallback(() => {
    ac.current?.abort();
    window.clearTimeout(timer.current);
    const c = new AbortController();
    ac.current = c;
    const t = newTicket();
    setTicket(t);
    timer.current = window.setTimeout(() => c.abort(TIMED_OUT), AGENT_TIMEOUT_MS);
    return { ticket: t, signal: c.signal };
  }, []);
  const done = useCallback(() => { window.clearTimeout(timer.current); setTicket(null); }, []);
  const stop = useCallback(() => { ac.current?.abort(); window.clearTimeout(timer.current); setTicket(null); }, []);
  return { busy: ticket !== null, secs, queue, start, done, stop };
}
export type AgentCall = ReturnType<typeof useAgentCall>;

/** "The agent is reading the graph… 12 s", or, while other runs are ahead of this one, what it waits for. */
export function AgentWait({ call, doing }: { call: AgentCall; doing: string }) {
  if (!call.busy) return null;
  const q = call.queue;
  const ahead = q?.ahead ?? 0;
  return (
    <span role="status" className="small">
      {ahead > 0
        ? <>Waiting for the agent ({ahead} ahead{q?.running && !q.running.mine ? <>: {q.running.what} on {q.running.ref}</> : null})… {call.secs}{"\u00a0"}s</>
        : <>{doing} {call.secs}{"\u00a0"}s</>}
    </span>
  );
}

/** An error from an agent call, with a Retry that runs the same call again. */
export function AgentError({ message, onRetry, busy }: { message: string; onRetry: () => void; busy: boolean }) {
  return (
    <p className="small row" role="alert">
      <span>{message}</span>
      <button type="button" className="btn ghost" onClick={onRetry} disabled={busy}>Retry</button>
    </p>
  );
}

/** "2 model calls · 3,410 tokens in, 620 out · 7.9 s waiting for the model": what one run cost. */
export function usageWords(u?: AgentUsage | null): string | null {
  if (!u || !u.calls) return null;
  const n = (x: number) => x.toLocaleString("en-US");
  const tok = u.tokensIn || u.tokensOut ? ` · ${n(u.tokensIn)} tokens in, ${n(u.tokensOut)} out` : "";
  const failed = u.failed ? ` (${u.failed} not answered)` : "";
  return `${u.calls} model call${u.calls === 1 ? "" : "s"}${failed}${tok} · ${u.modelSeconds} s waiting for the model`;
}
