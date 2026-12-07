// The owner's Claude Code safety hooks, run inside the opencode server before a model's tool call.
//
// Before each shell, edit, write or read call it asks lib/hookbridge.py, which runs the
// allowlisted PreToolUse hooks the way Claude Code would; a refusal reaches the model as the
// tool's error. A hook that wants the owner shows opencode's prompt, or refuses under `run`.
// Inside the server on purpose: the client answers permission asks itself, so an outside
// watcher loses the race. A check that cannot run refuses the call.
import { execFile } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const BRIDGE = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../../lib/hookbridge.py");
const GATED = new Set(["shell", "bash", "write", "edit", "read"]);
const CHECK_TIMEOUT_MS = 120000;
// Declared in config.sh with the other lm settings; lm opencode sets it for `run`.
const HEADLESS = process.env.LM_GATE_HEADLESS === "1";

function decide(tool, input, cwd) {
  return new Promise((resolve) => {
    execFile("python3", [BRIDGE, "check", tool, JSON.stringify(input ?? {})],
      { cwd, timeout: CHECK_TIMEOUT_MS, maxBuffer: 1 << 20 },
      (err, stdout, stderr) => {
        if (err) {
          const why = String(stderr || err.message).trim().split("\n").pop().slice(0, 200);
          return resolve({ decision: "deny", reason: `safety check failed: ${why}` });
        }
        try {
          resolve(JSON.parse(stdout));
        } catch {
          resolve({ decision: "deny", reason: "safety check gave no answer" });
        }
      });
  });
}

function target(input) {
  return String(input?.command ?? input?.filePath ?? input?.path ?? "");
}

export default {
  id: "lm-gate",
  setup: async (ctx) => {
    const cwd = ctx.location?.directory || process.cwd();
    await ctx.tool.hook("execute.before", async (ev) => {
      if (!GATED.has(ev.tool)) return;
      const v = await decide(ev.tool, ev.input, cwd);
      if (v.decision === "allow") return;
      if (v.decision === "ask" && !HEADLESS) {
        // Resolves when the person approves; rejects with the reason when they refuse.
        await ctx.permission.assert({
          sessionID: ev.sessionID, agent: ev.agent, action: "owner-hook",
          resources: [target(ev.input)], metadata: { reason: v.reason },
          source: { type: "tool", messageID: ev.messageID, id: ev.id },
        });
        return;
      }
      const why = v.decision === "ask" ? `${v.reason} [owner approval required; headless run]` : v.reason;
      throw new Error(`Refused by the owner's safety hook: ${why}`);
    });
  },
};
