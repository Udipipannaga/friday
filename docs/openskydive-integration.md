# openSkydive connection for FRIDAY

FRIDAY uses [ThinkFlowLab/openSkydive](https://github.com/ThinkFlowLab/openSkydive) as an optional Windows desktop companion. The upstream project is Apache-2.0 licensed and independent of FRIDAY and OpenAI. The MCP interface reviewed here was at commit [`a4738ad1bc01ba22d5305ee55565b77ed58a9e69`](https://github.com/ThinkFlowLab/openSkydive/tree/a4738ad1bc01ba22d5305ee55565b77ed58a9e69). No upstream code or assets are copied into FRIDAY.

## Implemented boundary

The local FRIDAY API can launch the installed `openSkydive.exe --mcp --tools drive` on the **same Windows PC**. It completes an MCP stdio handshake and can read `task_status`. For an inspection it starts a task, calls openSkydive's fixed `observe` tool, and finishes the task. FRIDAY returns only bounded text from that observation to its authenticated owner. It discards image blocks, does not store the observation, and does not pass FRIDAY service keys into the child process. The FRIDAY bridge does not expose openSkydive's Python-code `act` tool or the `run_task` handoff tool.

The connector is off by default (`FRIDAY_DESKTOP_ENABLED=false`). It is restricted to Windows, the installed `%LOCALAPPDATA%\openSkydive\openskydive.exe`, and an owner session. On the hosted Linux VPS it remains off. A web page on the VPS cannot reach the laptop's loopback MCP socket; this is not a remote desktop connection.

## Local setup and check

1. Install openSkydive on the Windows PC from its [official repository](https://github.com/ThinkFlowLab/openSkydive). Start it and turn on **Settings → Privacy and safety → Let other agents use openSkydive (MCP)**.
2. In the local FRIDAY `backend/.env`, set `FRIDAY_DESKTOP_ENABLED=true`, then restart `Start-Friday.ps1`. This setting is for the local Windows instance, not the VPS.
3. Sign in as the FRIDAY owner, open **Desktop**, and press **Refresh connection**. **Read desktop** returns accessibility text for the active desktop or a named app. Inspect the screen for private information first.

The test suite exercised a real MCP JSON-RPC stdio exchange against a fixture server and checked that `act` is rejected before sending, image data is excluded, non-owner access is denied, and hosted/non-Windows observation is blocked. **No installed openSkydive app or real Windows desktop observation has been tested.** The fixture does not prove the upstream release's runtime behavior.

## Remaining for voice-operated FRIDAY

openSkydive has its own voice interface, but that voice path is **not** FRIDAY's web voice interface. FRIDAY still needs a paired Windows device identity, an outbound connection from the PC to the VPS, an exact per-step approval and audit protocol, and a model/vision path through the model configured in FRIDAY Settings. The current bridge is read-only and cannot click or type. Upstream itself describes its risky-step detector as best effort and notes that its Python execution has the app's rights; FRIDAY must not treat that detector as the only approval boundary. See the upstream [MCP documentation](https://github.com/ThinkFlowLab/openSkydive/blob/a4738ad1bc01ba22d5305ee55565b77ed58a9e69/docs/mcp.md).

