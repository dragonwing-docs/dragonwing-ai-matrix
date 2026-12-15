# QVSCE tools

QVSCE is Qualcomm's VS Code extension. It includes an MCP server whose tools act on your
board, SDKs and models directly. Download **Qualcomm IDE Developer Edition** from the
[Qualcomm Software Center](https://softwarecenter.qualcomm.com/catalog/item/qualcomm_ide_developer_edition). No login is needed.

## Why it saves tokens

A skill is instructions: the agent reads them, often pulls in references, then runs commands one
turn at a time. A QVSCE tool does the same job in one call, and the procedure stays in the
extension instead of in the agent's context.

| Task | With skills | With QVSCE |
|---|---|---|
| Flash an image | `qcom-flash-qdl`: ~2,700 tokens of instructions + references, then QDL step by step | `flash_device_software` |
| Build and deploy an app | `qimsdk-deploy`: ~27,000 tokens of instructions | `build_project`, `deploy_project`, `run_project` |
| Identify the board | `qcom-device-info`: ~3,000 tokens of instructions | `list_devices`, `get_active_device` |

Skill sizes come from `python3 tools/bench.py context`. QVSCE's tool definitions have a cost of
their own, which depends on whether your agent loads them up front or on demand.

Skills still cover what QVSCE has no tools for: Yocto builds, kernel work, LAVA and upstream
review. Use the hub's skills for those and QVSCE for device work.

## Set up

1. Install the extension and open VS Code. Windows users: install it inside WSL.
2. Check the sidebar shows **MCP Server: Running (port 3100)**.
3. Add the server to your agent, for example
   `python3 skills/dragonwing-mcp-install/scripts/mcp-install.py --server qualcomm-ide --client claude`
   (`--client` also takes `codex`, `cursor`, `omp`, `vscode` or `project`).

Flash, build and deploy tools need a Linux host or VS Code connected to WSL. Overlay and CamX tools
work on Qualcomm Linux boards only. Full tool list:
[Integrated MCP Server](https://dragonwingdocs.qualcomm.com/Tools/QVSCE/ai/mcp-server).
