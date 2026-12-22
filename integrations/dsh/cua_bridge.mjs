/**
 * DSH / DSH CUA integration helper for the SWM-like reproduction project.
 *
 * This module is intentionally small and deny-by-default. It is written for
 * the object exposed as the global `cua` inside DSH's `cua_run_code` tool
 * (DSH 0.3.0-rc.4 as inspected on 2026-12-22).
 *
 * STATUS: preflight/status logic is unit-tested with a fake provider. Live UI
 * actions were NOT executed during the first build because the Windows
 * desktop session reported `sessionLocked: true` (and false accessibility /
 * screenRecording permissions). Do not claim a live CUA run until the session
 * is unlocked and the user has granted those permissions.
 */

export const BRIDGE_VERSION = "0.1.0";

/**
 * Read-only capability preflight. Never sends input.
 * @param {object} cua global `cua` object from DSH cua_run_code
 */
export async function preflight(cua) {
  const caps = await cua.getCapabilities();
  const issues = [];
  if (caps.sessionLocked === true) issues.push("SESSION_LOCKED");
  if (caps.sessionLocked === null || caps.sessionLocked === undefined) issues.push("SESSION_STATE_UNKNOWN");
  if (caps.permissions?.accessibility === false) issues.push("ACCESSIBILITY_PERMISSION_FALSE");
  if (caps.permissions?.screenRecording === false) issues.push("SCREEN_RECORDING_PERMISSION_FALSE");
  return {
    ok: issues.length === 0,
    issues,
    platform: caps.platform,
    sessionLocked: caps.sessionLocked,
    permissions: caps.permissions || null,
    systemInput: caps.systemInput,
    methods: caps.methods || [],
    note: "Preflight only. Even when ok=true, follow DSH computer-use skill rules: least disruptive level, observe before acting, verify after acting.",
  };
}

/**
 * Execute a tiny allowlisted action plan for a *single* already-open window.
 * Only non-destructive observation/navigation primitives are included here.
 * Anything else must be reviewed and added explicitly; model-generated text
 * must never be interpreted as a shell command by this bridge.
 *
 * Plan shape:
 * {
 *   app: "<exact app argument accepted by cua.getApp>",
 *   windowIndex: 0,
 *   actions: [
 *     {op:"observe"},                          // accessibility tree (text)
 *     {op:"screenshot"},                      // stored image handle
 *     {op:"invoke", elementId:"<id>"},         // background invoke if supported
 *     {op:"setValue", elementId:"<id>", value:"..."},
 *     {op:"typeText", elementId:"<id>", text:"..."},
 *     {op:"pressKey", key:"Enter", modifiers:[]}
 *   ]
 * }
 *
 * @param {object} cua
 * @param {object} plan
 */
export async function runAllowlistedPlan(cua, plan) {
  const status = await preflight(cua);
  if (!status.ok) {
    const err = new Error("CUA preflight blocked: " + status.issues.join(","));
    err.code = "CUA_PREFLIGHT_BLOCKED";
    err.preflight = status;
    throw err;
  }
  if (!plan || typeof plan.app !== "string" || !Array.isArray(plan.actions)) {
    throw new TypeError("plan must be {app:string, actions:Array}");
  }
  const allowed = new Set(["observe", "screenshot", "invoke", "setValue", "typeText", "pressKey"]);
  const app = await cua.getApp(plan.app);
  const windows = await app.getWindows();
  const windowIndex = Number.isInteger(plan.windowIndex) ? plan.windowIndex : 0;
  if (!windows || windows.length <= windowIndex) throw new Error("requested windowIndex not available");
  const win = windows[windowIndex];
  const results = [];
  for (const action of plan.actions) {
    if (!action || !allowed.has(action.op)) throw new Error("action not allowlisted: " + String(action?.op));
    if (action.op === "observe") {
      results.push({ op: "observe", value: await win.getAccessibilityTree() });
    } else if (action.op === "screenshot") {
      results.push({ op: "screenshot", value: await win.getScreenshot() });
    } else if (action.op === "invoke") {
      results.push({ op: "invoke", elementId: action.elementId, value: await win.invoke(action.elementId) });
    } else if (action.op === "setValue") {
      results.push({ op: "setValue", elementId: action.elementId, value: await win.setValue(action.elementId, action.value) });
    } else if (action.op === "typeText") {
      results.push({ op: "typeText", elementId: action.elementId, value: await win.typeText(action.elementId, action.text) });
    } else if (action.op === "pressKey") {
      results.push({ op: "pressKey", key: action.key, value: await win.pressKey(action.key, action.modifiers || []) });
    }
    // Re-observe after every state-changing action. Caller should inspect
    // results before deciding whether another action is safe.
    if (["invoke", "setValue", "typeText", "pressKey"].includes(action.op)) {
      results.push({ op: "observe_after", value: await win.getAccessibilityTree() });
    }
  }
  return { ok: true, bridgeVersion: BRIDGE_VERSION, preflight: status, results };
}

