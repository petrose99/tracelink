# Run it: every way in

No model key is needed: without one, the case agent works offline from the checks. The front-end ships built
(`web/dist`), so none of these needs Node.

Started as an office runs it, the office graph server (Neo4j Community, in Docker) holds every record, the worklist
and the Graph page read it, and each case is worked in its own Relate file:

- **Docker:** `docker compose up`, then open http://localhost:8000. The first start downloads Neo4j (about 940 MB)
  and loads the Norvale economy into it; later starts skip the load. `docker compose stop` stops both and keeps the
  data.
- **Python 3.12 and Docker:** `pip install -r requirements.txt && python -m tracelink.up`, then open
  http://127.0.0.1:8000. It runs `docker compose up -d office`, waits for Neo4j to answer, loads the economy if it is
  not there yet, and starts `server.py`. `python -m tracelink.up --stop` stops Neo4j and keeps its data.
- **GitHub Codespaces:** Code → Codespaces → Create codespace. The dev container (`.devcontainer/`) installs the
  Python packages, adds Docker inside the codespace and runs `python -m tracelink.up`; port 8000 opens in the browser.

Without Docker, `python server.py` starts the app alone. It prints "No office server" and the demo file
`data/demo.rl` plays the office store; the header says `Office store: demo file`, and every page still works.
The app image on its own does the same: `docker build -t tracelink . && docker run --rm -p 127.0.0.1:8000:8000
tracelink`. When `tracelink.up` cannot start Neo4j, it says why and starts the app on the demo file.

On its first start with an empty `cases/` folder, the server writes a demo starting state through the case page's
own functions (`tracelink/demo_state.py`, about 5 seconds). NV-T-048 is closed and comes back after an amendment,
NV-T-067 is closed and still holds, and NV-T-044 is open with one change waiting. Each is marked "demo setup".
`--fresh-demo` writes it again; `--no-demo-state` skips it.

The server answers only requests addressed to this machine. The Codespace start script also allows that Codespace's
own forwarded name (`--allow-host`), and the Docker image listens on all addresses inside the container only.

## A live model (optional)

Everything runs offline without a key: the brief and the agent's suggestions then come from the checks.
To use a live model, copy `.env.example` to `.env` and set `LLM_API_KEY`, `LLM_BASE_URL` and `LLM_MODEL`.
It was run on Google AI Studio's OpenAI-compatible endpoint
(`LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/`) with `LLM_MODEL=gemma-4-31b-it`; when Gemma
is busy, Tracelink falls back to `gemini-3.5-flash-lite`. Any OpenAI-compatible endpoint works. `.env` is
git-ignored; never commit a key.
