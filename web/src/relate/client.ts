/**
 * The static site's link to Relate in the browser (worker.ts). On the local server this file is never used: the page
 * asks server.py. `isStaticSite` is set by the meta tag tracelink/site.py writes into index.html.
 */
import { TIMEOUT_S } from "./explorer";

export const isStaticSite = typeof document !== "undefined" && !!document.querySelector('meta[name="tracelink-site"]');

type Reply = { status: number; body: Record<string, unknown> };
let worker: Worker | null = null;
let seq = 0;
const waiting = new Map<number, (r: Reply) => void>();
let booted: Promise<Reply> | null = null;

function start(): Worker {
  if (worker) return worker;
  const w = new Worker(new URL("./worker.ts", import.meta.url), { type: "module" });
  w.onmessage = (ev: MessageEvent<Reply & { id: number }>) => {
    const done = waiting.get(ev.data.id);
    waiting.delete(ev.data.id);
    done?.({ status: ev.data.status, body: ev.data.body });
  };
  w.onerror = () => restart({ status: 503, body: { error: "Relate could not start in this browser." } });
  worker = w;
  return w;
}

/** Drop the worker (a query ran too long, or it failed); every waiting call gets `why`, the next call starts afresh. */
function restart(why: Reply) {
  worker?.terminate();
  worker = null;
  booted = null;
  for (const done of waiting.values()) done(why);
  waiting.clear();
}

function post(op: string, args: unknown[]): Promise<Reply> {
  const w = start();
  const id = ++seq;
  return new Promise((resolve) => {
    waiting.set(id, resolve);
    w.postMessage({ id, op, args, base: new URL("data/", document.baseURI).href });
  });
}

/** The first call loads Relate and the graph and runs the nine checks; it answers with the in-browser health. */
export function relateHealth(): Promise<Reply> {
  if (!booted) {
    booted = post("health", []);
    booted.then((r) => { ready = r.status === 200; if (!ready) booted = null; });
  }
  return booted;
}
let ready = false;
/** Relate has loaded in the browser and answered (the header then reads "Relate in your browser"). */
export const relateReady = () => ready;

/** One question to Relate in the browser. The Cypher box gets TIMEOUT_S once Relate is ready, then the worker is
 * stopped and started again (Relate in WebAssembly has no statement timeout of its own). */
export async function relateCall(op: string, args: unknown[]): Promise<Reply> {
  const h = await relateHealth();
  if (h.status !== 200) return h;
  if (op !== "cypher") return post(op, args);
  let timer = 0;
  const late = new Promise<Reply>((resolve) => {
    timer = window.setTimeout(() => {
      const r = { status: 504, body: { error: `Stopped after ${TIMEOUT_S} s: try adding LIMIT or a WHERE.`, refused: "timeout" } };
      restart(r);
      resolve(r);
    }, TIMEOUT_S * 1000);
  });
  try {
    return await Promise.race([post(op, args), late]);
  } finally {
    window.clearTimeout(timer);
  }
}
