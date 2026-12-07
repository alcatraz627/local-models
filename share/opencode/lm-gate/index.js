// The owner's Claude Code safety hooks and the project's check, run inside the opencode server.
//
// Before each shell, edit, write or read call it asks lib/hookbridge.py, which runs the
// allowlisted PreToolUse hooks the way Claude Code would; a refusal reaches the model as the
// tool's error. A hook that wants the owner shows opencode's prompt, or refuses under `run`.
// When a check command is given, it runs each time the main session finishes a turn, and a
// failure goes back to the model as its next message, up to a round cap. Both sit inside the
// server on purpose: the client answers permission asks itself, and the turn end is exact here.
import { execFile, spawn } from "node:child_process";
import { appendFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const BRIDGE = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../../lib/hookbridge.py");
const GATED = new Set(["shell", "bash", "write", "edit", "read"]);
const HOOK_TIMEOUT_MS = 120000;
// Declared in config.sh with the other lm settings; lm opencode sets them from its flags.
const HEADLESS = process.env.LM_GATE_HEADLESS === "1";
const CHECK = process.env.LM_GATE_CHECK || "";
const ROUNDS = Number(process.env.LM_GATE_ROUNDS || 3);
const CHECK_SECS = Number(process.env.LM_GATE_CHECK_SECS || 300);
const LOG = process.env.LM_GATE_LOG || "";

function decide(tool, input, cwd) {
  return new Promise((resolve) => {
    execFile("python3", [BRIDGE, "check", tool, JSON.stringify(input ?? {})],
      { cwd, timeout: HOOK_TIMEOUT_MS, maxBuffer: 1 << 20 },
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

// The check gets a plain environment, not the server's (which holds provider keys), and its own
// process group, so a deadline stops everything it started.
function runCheck(cwd) {
  return new Promise((resolve) => {
    const env = { PATH: process.env.PATH, HOME: process.env.HOME, USER: process.env.USER,
                  LANG: process.env.LANG || "en_US.UTF-8", TMPDIR: process.env.TMPDIR, TERM: "dumb" };
    const t0 = Date.now();
    const p = spawn("bash", ["-c", CHECK], { cwd, env, detached: true, stdio: ["ignore", "pipe", "pipe"] });
    let out = "";
    const take = (b) => { out = (out + b.toString()).slice(-4000); };
    p.stdout.on("data", take);
    p.stderr.on("data", take);
    let late = false;
    const timer = setTimeout(() => { late = true; try { process.kill(-p.pid, "SIGKILL"); } catch {} }, CHECK_SECS * 1000);
    const done = (code) => {
      clearTimeout(timer);
      const tail = late ? `${out.trim().slice(-1200)}\n[stopped at the ${CHECK_SECS}s limit]` : out.trim().slice(-1200);
      resolve({ ok: !late && code === 0, exit: late ? null : code, secs: (Date.now() - t0) / 1000, tail });
    };
    p.on("error", () => done(127));
    p.on("close", done);
  });
}

function record(row) {
  if (!LOG) return;
  try { appendFileSync(LOG, JSON.stringify({ ts: new Date().toISOString(), ...row }) + "\n"); } catch {}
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

    if (!CHECK) return;
    const rounds = new Map();
    await ctx.session.hook("experimental.idle", async (ev) => {
      // Its own shell or sub-agent still running wakes the session again when it ends.
      if (ev.background.some((b) => b.sessionID === ev.sessionID)) return;
      const info = await ctx.session.get({ sessionID: ev.sessionID }).catch(() => null);
      if (info?.parentID) return;   // a sub-agent's turn is part of its parent's
      const n = rounds.get(ev.sessionID) || 0;
      const r = await runCheck(cwd);
      record({ session: ev.sessionID, round: n + 1, ok: r.ok, exit: r.exit, secs: r.secs, tail: r.tail });
      if (r.ok) { rounds.delete(ev.sessionID); return; }
      if (n + 1 >= ROUNDS) return;   // out of rounds: the failure stands in the log
      rounds.set(ev.sessionID, n + 1);
      await ctx.session.synthetic({
        sessionID: ev.sessionID, resume: true, description: "project check",
        text: `The project check \`${CHECK}\` failed (round ${n + 1} of ${ROUNDS}). Its output:\n\n` +
              "```\n" + r.tail + "\n```\n\nFix the cause, then finish your turn; the check runs again.",
      });
    });
  },
};
