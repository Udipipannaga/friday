# Freefall engine / FRIDAY desktop integration

FRIDAY pins the complete MIT-licensed upstream Freefall source tree as a Git
submodule at `third_party/freefall`, release v0.3.1
(`88520b21c6afdb85ad616d3486ca6cf988a40eeb`). This preserves full upstream
history/reference and attribution instead of pretending FRIDAY wrote it.
In a development checkout, `git submodule update --init third_party/freefall`
fetches that exact revision; the upstream license remains in the submodule
and the adapted-code license is in docs/third-party/Freefall-LICENSE.txt.
No runtime, model, MSI or large data is automatically downloaded by FRIDAY.

## FRIDAY's own Windows features

- Exact owner-confirmed commands: open Notepad, Calculator, Google, YouTube,
  VS Code; create a new scratch note; create Python hello world, calculator,
  addition, factorial or fibonacci; save literal single-line Python code.
- Google/YouTube use fixed HTTPS destinations in the normal default browser;
  no general URL/shell execution. VS Code launches only from its known local
  installation locations. Code is syntax-checked, written to a unique file
  (never overwrites), opened in VS Code or Notepad, and never executed by FRIDAY.
  Built-in examples are templates, not model-generated programs.
- Guide mode parses one to five commands without making system changes,
  followed by a separate preview/one-use owner confirmation for each step.
  Cancel revokes the preview token on the server.
- Scratch notes now open a new unique file rather than injecting keystrokes.
  On Windows 11, Notepad may restore a prior document, so foreground process
  checking by itself is not a sufficient document-level safety guarantee.
- No continuous capture, unrestricted clicks, arbitrary tool execution,
  password entry, sends, deletes, purchases, or shell. Same local-only gate
  and media/voice opt-in controls as before.

## Full Freefall engine: integration boundary

The pinned upstream source contains a planner, action executor, local
WebSocket brain, MCP, voice, screen observation, guide/drive/background modes,
provider adapters and cancellation. It is NOT automatically installed,
configured, executed, or granted device access simply because the source
is pinned. The upstream Windows runtime is itself a preview. A future
FRIDAY adapter can use its official local authenticated MCP (stdio or
127.0.0.1:8766/mcp) only after an installed client/brain and explicit
per-session operator consent; first verify dry-run without actual actions
or cloud calls. Review upstream screen/audio disclosures, provider costs,
password handling and emergency-stop behavior before enabling real control.
No model training is needed to implement these software workflows.

| Feature | FRIDAY state |
|---|---|
| Exact app/website commands and scratch code | Implemented; fixture tests and targeted Windows validation required |
| Guide/one-step confirmation/cancel | Implemented; no autonomous execution |
| Local dictation/Ollama | Optional, requires separate runtime/model installed on this PC |
| Upstream Freefall full engine | Entire release pinned; not installed or connected |
| General screen-grounded model planning, cursor/keyboard control | Planned; requires safe scope, visible consent, cancellation and actual Windows tests |
| Realtime streaming, background mode, pointer overlays | Planned; no live capture or uploads |
| Model-generated code | Existing FRIDAY chat requires an actual configured model; scratch templates are deterministic |
