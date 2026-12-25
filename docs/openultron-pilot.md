# OpenUltron Pilot (local Windows preview)

FRIDAY invokes the actual pinned Apache-2.0 OpenUltron `ultron.server.pilot_mode.parse()` in an isolated packaged Python subprocess, using the full source submodule (commit 16dd16280151e7a6ce630aeac504bff9eb73a06f; upstream LICENSE and NOTICE retained). It does not import the upstream brain or call its autonomous runner. This is deliberately narrower than OpenUltron's live Pilot.

Use one to five lines of its command language:
```
open Calculator
open Notepad
type "Hello from FRIDAY"
open VS Code
```
The result is a three-step preview. The Notepad text is saved to a unique scratch note, not typed into the foreground application. No model, cloud call, arbitrary code, browser, real screen inspection, keyboard injection, pointer movement, hidden microphone, or biometric data. Confirming the plan in the owner-only local Windows interface dispatches the approved app launches in order. Confirmation token is one-use, owner-bound, and expires in 60 seconds. Cancel discards it. Failure stops later steps and does not roll back completed steps or imply that the app actually appeared or output was verified.

Upstream supports arbitrary screen-driven actions but those are deliberately not enabled. Full upstream installation requires Python 3.11–3.13; only the actual parser component is verified on FRIDAY's Python 3.14.11. No upstream downloads required. The test suite uses the real parser on synthetic commands with a mocked native executor so no personal screen or app state is accessed.
