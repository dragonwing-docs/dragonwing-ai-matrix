---
name: dragonwing-mcp-install
description: >-
  Install cataloged Dragonwing MCP servers into Claude, Codex, Cursor, VS Code, omp, or project MCP config; use when a user says "add Dragonwing docs MCP"; do NOT use for servers excluded by host OS or target constraints.
metadata:
  version: "0.3"
---

# Install Dragonwing MCP servers

Use `catalog/mcp-servers.json` to install HTTP MCP servers into one client config. Supported clients: Claude Code (`~/.claude.json`), Codex (`~/.codex/config.toml`), Cursor workspace (`.cursor/mcp.json`), omp (`~/.omp/agent/mcp.json`), project (`.mcp.json`), and VS Code workspace (`.vscode/mcp.json`).

Always back up the target to `<file>.bak`, read-modify-write, and refuse to overwrite an existing server id unless explicitly requested. If a server has `notes`, show them to the user before installing. After installing docs MCP, verify the JSON-RPC `initialize` handshake returns `serverInfo.name`.

Script: `scripts/mcp-install.py --server dragonwing-docs --client project --project /path/to/project`, or `--profile base` instead of `--server` to add every server in a profile (servers already configured are skipped). `--profile` takes several profiles, space- or comma-separated (`--profile ubuntu ide`), and adds the servers they share once. Every profile includes `base`, so its documentation servers come with any profile; `--profile all` adds the servers of every profile. VS Code uses its `servers` object; the other JSON clients use `mcpServers`. For the local QVSCE server, first check that VS Code is running with the QVSCE extension and its MCP server enabled on port 3100 (the sidebar shows **MCP Server: Running**).
