import { forceCollide, forceLink, forceManyBody, forceSimulation, forceX, forceY, type SimulationNodeDatum } from "d3-force";

/* The force layout for big drawings, off the main thread (research 85, P21: keep the layout off the paint path).
 * Same settings as graphLayout.ts; posts positions every few steps so the picture settles while the page stays live. */

interface WNode extends SimulationNodeDatum { id: string; r: number }
interface Job { nodes: WNode[]; links: { source: string; target: string }[]; charge: number; gap: number; pad: number; pull: number; decay: number; alphaMin: number; maxTicks: number }

self.onmessage = (ev: MessageEvent<Job>) => {
  const j = ev.data;
  const sim = forceSimulation<WNode>(j.nodes)
    .velocityDecay(j.decay)
    .alphaMin(j.alphaMin)
    .force("charge", forceManyBody<WNode>().strength(j.charge).theta(1.1))
    .force("x", forceX<WNode>(0).strength(j.pull))
    .force("y", forceY<WNode>(0).strength(j.pull))
    .force("collide", forceCollide<WNode>().radius((n) => n.r + j.pad))
    .force("link", forceLink<WNode, { source: string | WNode; target: string | WNode }>(j.links.map((l) => ({ ...l })))
      .id((n) => n.id)
      .distance((l) => (l.source as WNode).r + (l.target as WNode).r + j.gap))
    .stop();
  const send = (done: boolean) => {
    const xy = new Float64Array(j.nodes.length * 2);
    j.nodes.forEach((n, i) => { xy[2 * i] = n.x ?? 0; xy[2 * i + 1] = n.y ?? 0; });
    (self as unknown as Worker).postMessage({ xy, done }, [xy.buffer]);
  };
  let last = performance.now();
  for (let k = 0; k < j.maxTicks && sim.alpha() > j.alphaMin; k++) {
    sim.tick();
    if (performance.now() - last > 120) { send(false); last = performance.now(); }
  }
  send(true);
};
