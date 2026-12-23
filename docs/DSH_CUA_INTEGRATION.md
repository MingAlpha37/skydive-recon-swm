# DSH and DSH CUA integration

## Roles

```text
                  (this repo)                         (DSH host on Windows)
Task → APEnvironment → Agent → Inkling HTTP gateway ← SSH tunnel
                         │
                         ├─ raw / notes / swm_assist / swm_program
                         └─ SWM-like artifacts on disk

DSH CUA (separate, optional execution layer):
DSH agent or a reviewed action plan → cua_run_code → native windows
```

- **Inkling 2 Mini gateway** is the base-model inference service.
- **This repo's Agent/runner** is the experimental orchestrator that calls it, grades decisions, and updates notes/SWM-like files.
- **DSH** is our local agent host/tool runtime.
- **DSH CUA** is a built-in computer-use tool layer (`cua_run_code`, global `cua`), NOT Inkling and NOT SWM. It provides capabilities such as app/window access, accessibility trees, screenshots and input primitives with permission/lock checks.

## What was actually verified on 2026-12-22

- DSH version reported by runtime inspection: `0.3.0-rc.4`.
- `cua_run_code` is exposed to this agent; `cua.getCapabilities()` returned:
  - platform `windows`
  - `sessionLocked: true`
  - permissions `accessibility: false`, `screenRecording: false`
  - `systemInput: true`, keyboard `window`, browser `false`
  - available methods include `getApp`, window `getAccessibilityTree`, `getScreenshot`, `invoke`, `setValue`, `typeText`, `pressKey`, `click`, etc.
- Per the computer-use safety skill, **no UI input or window action was attempted while the session was locked**. Therefore:
  - provider presence/capability inspection: verified (see `evidence/dsh_cua_preflight.json`);
  - bridge preflight against real provider: would block with `SESSION_LOCKED`;
  - bridge unit test with fake providers: passed (`tests/test_cua_bridge.mjs`);
- **live DSH CUA GUI action: not yet verified**.

Later recheck (same round): the published `cua_bridge.mjs` was actually imported inside DSH `cua_run_code` and `preflight(cua)` executed against the real provider. It returned `{ok:false, issues:[SESSION_LOCKED, ACCESSIBILITY_PERMISSION_FALSE, SCREEN_RECORDING_PERMISSION_FALSE]}`; recorded in `evidence/dsh_cua_bridge_preflight_actual.json`. This verifies the module loads/runs under DSH and enforces the gate; `runAllowlistedPlan` was never called.

To enable a live CUA test, the user needs to unlock the desktop and grant/check accessibility and screen recording permissions (or run in an unlocked, permitted test session). Then run the supplied DSH skill on a window we opened ourselves, starting read-only.

## Files

- `integrations/dsh/skills/swm-repro/SKILL.md`: instructions for a DSH agent to check the gateway, run the harness, and use CUA only behind a reviewed gate.
- `integrations/dsh/cua_bridge.mjs`: `preflight(cua)` and a tiny allowlisted single-window action runner. Deny-by-default; no shell execution; no arbitrary app launching; no desktop-level system input.
- `tests/test_cua_bridge.mjs`: dependency-free Node test with locked and good fake providers.
- `integrations/dsh/plans/mock_erp_exp022.json`: intentionally read-only observe template for the next unlocked live run; not yet executed.
- `src/swm_repro/mock_erp.py`: our synthetic one-bill ERP-like HTML/JSON fixture for that eventual live CUA demo. `PYTHONPATH=src python -m swm_repro.mock_erp --port 8765`, then open `http://127.0.0.1:8765/`. It is headlessly verified by 3 HTTP tests (GET page, wrong→correct JSON submit, form submit review), **not** a real Odoo app and not yet driven by live CUA.

## Security boundaries

- The gateway binds `127.0.0.1` only; workstation access is through SSH local forwarding. Do not expose it publicly; the MVP has no authentication.
- CUA sees real user desktop content. Use only windows we own/granted; never capture password managers, secrets or unrelated apps.
- SWM knowledge/skills/ledger can contain sensitive business data. In our toy job it is synthetic, but a real deployment needs disk encryption, retention/deletion, access controls and audit.
- Model output and job documents are untrusted data. They must not be able to inject shell commands or new CUA actions. The bridge only accepts an explicit allowlist from reviewed plans.
- “Local” does not mean zero privacy risk or zero cost. See research notes in the parent workspace for the fuller claim audit.

## Future live demo when unlocked

1. Confirm `preflight(cua).ok === true`.
2. Open a window we own, e.g. a notepad or a local mock-ERP browser window.
3. Observe via accessibility tree; prefer `invoke`/`setValue` background actions.
4. Feed observed state into our harness as a tool result; the model/SWM proposes a decision; the reviewed plan updates only the mock ERP record.
5. Verify visible result, save a log/screenshot, close only windows we opened.

Until those steps are executed, call the DSH CUA integration **scaffolded and preflight-tested**, not live-verified.

## Alternative browser-only lane verified 2026-12-23

While native DSH CUA still reported `sessionLocked:true`, the installed **ego-browser** agent-managed browser (ego lite 0.6.5.39/Chromium158) successfully operated our synthetic mock ERP in a new agent-owned TaskSpace: it read the full accessibility snapshot, selected `decision=hold`, filled `reason_codes=MISSING_PO`, clicked submit, observed `Passed: True (score 1.0)`, saved a screenshot, closed the TaskSpace and we stopped the fixture server. Evidence: `evidence/ego_browser_mock_erp_actual.json`, `evidence/ego_mock_erp_passed.png`, scripts in `integrations/ego/`.

This is **not** a native DSH CUA live GUI run: no host window/accessibility/OS input was exercised. It is an application-level agent browser workspace suitable for web UIs, not proof of VM/container/network isolation. It does provide a working way to continue web-only SWM experiments while the native desktop remains locked.
