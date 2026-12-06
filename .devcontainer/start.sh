#!/bin/sh
# Start Tracelink in a dev container or GitHub Codespace (run by devcontainer.json's postAttachCommand): the office
# graph server (Neo4j, in the container's own Docker), the Norvale economy loaded into it once, then the app
# (python -m tracelink.up). If Neo4j cannot start, the app still starts and the demo file plays the office store.
# In a Codespace the page arrives under the forwarded name <codespace>-8000.<domain>; that one name is allowed,
# nothing else. No model key: the agent runs offline from the checks (put LLM_API_KEY in .env to go live).
set -e
cd "$(dirname "$0")/.."
# postAttachCommand runs on every re-attach: leave a server that is already up alone.
if python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=2)" 2>/dev/null; then
  echo "Tracelink is already running on port 8000"; exit 0
fi
if [ -n "$CODESPACE_NAME" ] && [ -n "$GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN" ]; then
  exec python -m tracelink.up --allow-host "$CODESPACE_NAME-8000.$GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN"
fi
exec python -m tracelink.up
