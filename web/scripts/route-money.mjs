// Follow the money (4zz), for tests/test_routes.py: bundles web/src/routeMoney.ts with esbuild and applies each view in
// the JSON on stdin ({res, views: [{tie, way, inOrder}]}) to the routes answer; prints the routes kept as JSON.
import { build } from "esbuild";
import { fileURLToPath } from "node:url";
import { readFileSync } from "node:fs";

const src = fileURLToPath(new URL("../src/", import.meta.url));
const input = JSON.parse(readFileSync(0, "utf8"));
const r = await build({ stdin: { contents: `import { routeList, datesRun } from "./routeMoney"; globalThis.__m = { routeList, datesRun };`,
  resolveDir: src, loader: "ts" }, bundle: true, write: false, format: "esm", platform: "neutral", logLevel: "silent" });
await import(`data:text/javascript;base64,${Buffer.from(r.outputFiles[0].text).toString("base64")}`);
const { routeList, datesRun } = globalThis.__m;
const out = { views: input.views.map((v) => routeList(input.res, v)),
  dates: (input.dates ?? []).map(([firsts, way]) => datesRun(firsts.map((d) => ({ kind: "payments", payments: [{ date: d }] })), way)) };
process.stdout.write(JSON.stringify(out));
