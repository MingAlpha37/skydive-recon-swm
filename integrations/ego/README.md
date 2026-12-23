# ego-browser as the browser-only execution lane

Status: **live-verified on 2026-12-23 while DSH CUA was still reporting `sessionLocked:true`.**

This is NOT a native DSH CUA GUI run and does not clear the DSH CUA live-UI blocker. It is an alternative agent-managed browser lane for web surfaces such as our synthetic mock ERP.

## Why this works when native CUA does not

- DSH CUA's Windows provider (`@deepseek-ai/dsh-cua-windows`) is a native window/accessibility/input helper bound to the current interactive Windows desktop session. On our host it reported `sessionLocked:true`, `accessibility:false`, `screenRecording:false`, so the rules and the bridge refused UI actions.
- `ego-browser` (ego lite `0.6.5.39`, Chromium `158.0.8127.89`, embedded Node `v26.13.0`) gives the agent its own **TaskSpace** and page API. A TaskSpace created by the agent has `createdBy:"agent"` and is separate from the user's task spaces. It drove our local mock ERP through DOM/accessibility refs and screenshot capture while the native CUA session remained locked.
- **Do not overstate isolation:** a TaskSpace is an application-level agent workspace/owned browser context, not a VM/OS sandbox proof. We did not verify network isolation, no host-keyboard use, or safety for arbitrary sensitive pages. Use only our own localhost fixtures. The ego script still runs in a restricted Node environment (no inherited shell env vars).

## What was executed (actual run)

1. Started our own `python -m swm_repro.mock_erp --port 8765` fixture (synthetic bill `exp-022`).
2. `createTaskSpace("swm-mock-erp-ego-20261223")`, `p1.goto("http://127.0.0.1:8765/")`, read snapshot.
3. Full-page snapshot identified `combobox [ref=1, select[name=decision]]`, textbox for `reason_codes`, and submit button.
4. Selected `decision="hold"`, filled `reason_codes="MISSING_PO"`, clicked `Submit bill decision`, waited for `#review`, took full-page snapshot and screenshot.
5. Observed reviewer panel:
   - `Passed: True (score 1.0)`
   - `Expected decision: hold; reason_codes: MISSING_PO`
   - matching lesson.
6. `task.finish({ keep: [] })`; final status `[7 "swm-mock-erp-ego-20261223" closed]`; stopped our mock ERP process.

Evidence:

- `evidence/ego_mock_erp_passed.png` — screenshot from the agent-controlled browser.
- `evidence/ego_browser_mock_erp_actual.json` — structured record of this run.
- `integrations/ego/round-0*.mjs` — sanitized scripts used for the four rounds. The screenshot path in round 03 was a temp directory during our run; replace `C:/absolute/path/...` before reusing.

## How to reuse

```powershell
# 1) terminal A: start the fixture
$env:PYTHONPATH="<repo>/src"; python -m swm_repro.mock_erp --port 8765
# 2) run the installed ego-browser skill guide first in your agent environment, then adapt scripts
ego-browser nodejs -e "await import('file:///C:/absolute/path/to/round-01-observe.mjs')"
```

This proves the web-app slice can be tested through an agent-managed browser now. It does **not** exercise native window control (Notepad/Excel/Qt/Odoo desktop, host accessibility trees, OS mouse/keyboard) and cannot be reported as DSH CUA verification.

