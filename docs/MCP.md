# Investigate Norvale from any MCP client

Two MCP servers, both read-only. Tracelink's reads the office store, as the app does; Relate's reads a Relate file. `.mcp.json` in this folder lists both, so Claude Code picks them
up when started here (run it with this repo's Python environment active).

| Server | Start | What a client gets |
|---|---|---|
| `relate` (Relate's own) | `relate serve --mcp stdio --database data/demo.rl --read-only` | `read_cypher`, `get_schema` on the graph. Needs the relate CLI. |
| `tracelink` (this repo) | `python tracelink/mcp.py --store data/demo.rl` | The case work, Python only (`pip install -r requirements.txt`). |

Tracelink's tools read the office store: Neo4j over Bolt in read transactions when it runs and holds the demo
world, else `data/demo.rl` opened read-only (`--office off` keeps it on the file). Either way the store refuses every
write; `initialize` and `schema` say which store answers.

| Tool | Answers |
|---|---|
| `worklist` | This month's cases, ranked by the money behind them, with firm names and slot or queue |
| `case` | One case: each check that fired, why, what to ask, what to rule out, its record ids and its Cypher |
| `taxpayer`, `money`, `record` | A firm's register details, its payments by counterparty, any record with its neighbours |
| `dealings` | Every firm a director, clearing agent, address, party abroad or account ties to, how, the records behind each tie, and each firm's worklist case |
| `find_name` | A firm, person or foreign party by name as the register, customs or a bank wrote it, with the records that tie each spelling to it |
| `checks` | The nine checks, or one check's Cypher file and the parameters it runs with |
| `connection_path` | The shortest chain of records between two firms (Relate `shortestPath`, register rows and payments only) |
| `cypher`, `schema` | Your own read-only Cypher; labels, link types, the window and the money floor |
| `verify_refs` | Which of the ids an answer cites are records in the graph, with a card for each |

The prompt `investigate_case` asks for a brief on one case with every claim cited and checked.

Claude Code, from this folder: `claude mcp add tracelink -- python tracelink/mcp.py --store data/demo.rl`.
Claude Desktop (`claude_desktop_config.json`), Cursor and others take the same command with absolute paths:

```json
{
  "mcpServers": {
    "tracelink": {
      "command": "/path/to/tracelink/.venv/bin/python",
      "args": ["/path/to/tracelink/tracelink/mcp.py", "--store", "/path/to/tracelink/data/demo.rl"]
    },
    "relate": {
      "command": "relate",
      "args": ["serve", "--mcp", "stdio", "--database", "/path/to/tracelink/data/demo.rl", "--read-only"]
    }
  }
}
```

Asked "Brief me on case NV-T-047+NV-T-048 with record ids for each claim, verified with verify_refs, and show how the
two firms connect", a client called `worklist`, `case`, `record`, `connection_path` and `verify_refs`. It answered that
Rosa Lima (NV-P-047) directs both Elm Minerals and Zephyr Pharma (`company-register:NV-T-047:NV-P-047`,
`company-register:NV-T-048:NV-P-047`), that the two paid each other 278,721.75 XTS in six payments marked "Goods
supplied" (PAY-00077 to PAY-00082), and that neither declares the other. It gave a nominee director and a declared
group as lawful explanations to rule out. Every id it cited was a record.
