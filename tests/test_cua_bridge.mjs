import assert from "node:assert/strict";
import { preflight, BRIDGE_VERSION } from "../integrations/dsh/cua_bridge.mjs";

const lockedFake = {
  async getCapabilities() {
    return { platform: "windows", permissions: { accessibility: false, screenRecording: false }, sessionLocked: true, systemInput: true, methods: [] };
  },
};
const locked = await preflight(lockedFake);
assert.equal(locked.ok, false);
assert.ok(locked.issues.includes("SESSION_LOCKED"));
assert.ok(locked.issues.includes("ACCESSIBILITY_PERMISSION_FALSE"));

const goodFake = {
  async getCapabilities() {
    return { platform: "windows", permissions: { accessibility: true, screenRecording: true }, sessionLocked: false, systemInput: true, methods: [] };
  },
};
const good = await preflight(goodFake);
assert.equal(good.ok, true);
assert.equal(BRIDGE_VERSION, "0.1.0");
console.log("test_cua_bridge OK");

