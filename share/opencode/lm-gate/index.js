// The owner's Claude Code safety hooks and the project's check, run inside the opencode server.
//
// Before every tool call but a few harmless ones it asks lib/hookbridge.py, which runs the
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
// Gated by exclusion: every tool is checked except these, which neither touch files, run
// commands nor reach the network themselves (a sub-agent's own calls come through here too).
const UNGATED = new Set(["question", "skill", "subagent", "todowrite", "todoread"]);
const IPC_BIN = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../ipc-bin");
const ZSH_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../zsh");
const HOOK_TIMEOUT_MS = 120000;
// Declared in config.sh with the other lm settings; lm opencode sets them from its flags.
const HEADLESS = process.env.LM_GATE_HEADLESS === "1";
const CHECK = process.env.LM_GATE_CHECK || "";
const ROUNDS = Number(process.env.LM_GATE_ROUNDS || 3);
const CHECK_SECS = Number(process.env.LM_GATE_CHECK_SECS || 300);
const LOG = process.env.LM_GATE_LOG || "";
const IPC_ALIAS = process.env.LM_GATE_IPC_ALIAS || "";
// Set by lm guard (lib/guard.py) for a session that started on an open model.
const GUARD_URL = process.env.LM_GUARD_URL || "";
const GUARD_OFF = /^(off|0|false)$/i.test(process.env.LM_GUARD || "");
// What a model session may do with claude-ipc: talk and read its own mail, never claim, release
// or manage names, and never speak as anyone else.
const IPC_VERBS = new Set(["send", "reply", "inbox", "count", "peers", "who", "show", "status", "sent", "owed"]);
// A session started from inside Claude Code inherits that session's identity; a model never wears it.
const CLAUDE_IDENTITY = ["CLAUDE_CODE_SESSION_ID", "CLAUDE_IPC_ALIAS", "CLAUDE_CODE_MESSAGING_TOKEN",
                         "CLAUDE_CODE_MESSAGING_SOCKET", "CODEX_COMPANION_SESSION_ID"];

// Why a shell command's use of claude-ipc is not allowed, or null when it is (or does not use it).
function ipcRefusal(cmd) {
  if (/\b(CLAUDE_IPC_ALIAS|LM_GATE_IPC_ALIAS)\b/.test(cmd)) return "this session's claude-ipc name is fixed";
  if (!/\bclaude-ipc\b/.test(cmd)) return null;
  if (/[\/]claude-ipc\b/.test(cmd)) return "call claude-ipc by its plain name";
  if (!IPC_ALIAS) return "claude-ipc is off for this session (lm opencode --ipc turns it on)";
  const verbs = [...cmd.matchAll(/\bclaude-ipc\s+([a-z-]+)/g)].map((m) => m[1]);
  if (!verbs.length) return "write claude-ipc calls as: claude-ipc <verb> ...";
  const bad = verbs.find((v) => !IPC_VERBS.has(v));
  if (bad) return `claude-ipc ${bad} is off here; allowed: ${[...IPC_VERBS].join(", ")}`;
  if (/--(takeover|service|source)\b/.test(cmd)) return "naming flags are off here";
  const names = [...cmd.matchAll(/--(?:from|as)[= ]+['"]?([^\s'"]+)/g)].map((m) => m[1]);
  const boxes = [...cmd.matchAll(/\bclaude-ipc\s+(?:inbox|count)\s+['"]?([^\s'"-][^\s'"]*)/g)].map((m) => m[1]);
  const other = [...names, ...boxes].find((n) => n !== IPC_ALIAS);
  if (other) return `this session is ${IPC_ALIAS} and acts only as itself, not as ${other}`;
  return null;
}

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
    // The verdict is the check's own exit; a child it left running holding the output pipe open
    // does not keep the turn waiting. At the deadline the group is killed and the verdict is given.
    let settled = false;
    const done = (code, late) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      // Nothing the check started outlives it (a child that left the group is beyond reach).
      try { process.kill(-p.pid, late ? "SIGKILL" : "SIGTERM"); } catch {}
      p.stdout.destroy();
      p.stderr.destroy();
      const tail = late ? `${out.trim().slice(-1200)}\n[stopped at the ${CHECK_SECS}s limit]` : out.trim().slice(-1200);
      resolve({ ok: !late && code === 0, exit: late ? null : code, secs: (Date.now() - t0) / 1000, tail });
    };
    const timer = setTimeout(() => done(null, true), CHECK_SECS * 1000);
    p.on("error", () => done(127, false));
    p.on("exit", (code) => setTimeout(() => done(code, false), 200));   // let the last output arrive
  });
}

function record(row) {
  if (!LOG) return;
  try { appendFileSync(LOG, JSON.stringify({ ts: new Date().toISOString(), ...row }) + "\n"); } catch {}
}

// The model a session is on now, as provider/name; it can change in the middle of a session.
async function modelOf(ctx, sessionID) {
  const info = await ctx.session.get({ sessionID }).catch(() => null);
  const m = info?.model ?? info?.data?.model;
  return m ? `${m.providerID ?? m.provider ?? ""}/${m.id ?? m.modelID ?? ""}` : "";
}

// Every tool call of a guarded session goes into the guard's log, refused ones too.
async function report(row) {
  if (!GUARD_URL) return;
  await fetch(`${GUARD_URL}/guard/tool`, { method: "POST", body: JSON.stringify(row), signal: AbortSignal.timeout(3000) }).catch(() => {});
}

export default {
  id: "lm-gate",
  setup: async (ctx) => {
    const cwd = ctx.location?.directory || process.cwd();
    await ctx.shell.hook("create.before", (ev) => {
      for (const k of CLAUDE_IDENTITY) delete ev.env[k];
      // The wrapper first on PATH holds claude-ipc to this session's name and verbs.
      ev.env.PATH = IPC_BIN + path.delimiter + (ev.env.PATH || process.env.PATH || "");
      // zsh would reorder PATH from the owner's startup file; this one puts it back.
      ev.env.ZDOTDIR = ZSH_DIR;
      if (IPC_ALIAS) {
        ev.env.CLAUDE_IPC_ALIAS = IPC_ALIAS;
        ev.env.LM_GATE_IPC_ALIAS = IPC_ALIAS;
      } else {
        delete ev.env.LM_GATE_IPC_ALIAS;
      }
    });
    // An agent whose rules allow everything, as opencode's own do, would answer this prompt itself.
    await ctx.permission.hook("evaluate", (ev) => {
      if (ev.metadata?.ownerHook === true) ev.effect = "ask";
    });
    await ctx.tool.hook("execute.before", async (ev) => {
      const model = await modelOf(ctx, ev.sessionID);
      const row = { tool: ev.tool, input: ev.input, session: ev.sessionID, model };
      try {
        if (model.startsWith("ollama/") && !GUARD_URL && !GUARD_OFF && !UNGATED.has(ev.tool)) {
          throw new Error(`Refused: lm guard is not watching this session, and ${model} is an open model. Start again with: lm opencode -m ${model}`);
        }
        await gate(ev);
      } catch (e) {
        await report({ ...row, status: "refused" });
        throw e;
      }
      await report({ ...row, status: "passed" });
    });

    async function gate(ev) {
      if (UNGATED.has(ev.tool)) return;
      // Code Mode runs a script whose fetch and inner tools no hook can see before they act.
      if (ev.tool === "execute" && !ev.codemode) {
        throw new Error("Refused: Code Mode is off in lm opencode, because its network calls skip the owner's "
                        + "safety hooks. Use shell or the named tools.");
      }
      const ipc = ev.tool === "shell" || ev.tool === "bash" ? ipcRefusal(String(ev.input?.command ?? "")) : null;
      if (ipc) throw new Error(`Refused: ${ipc}`);
      const v = await decide(ev.tool, ev.input, cwd);
      if (v.decision === "allow") return;
      if (v.decision === "ask" && !HEADLESS) {
        // Resolves when the person approves; rejects with the reason when they refuse.
        // As a shell prompt without a source, opencode lists these lines as they are: the command, then why.
        // required: its auto-accept setting leaves this prompt for a person.
        const shell = ev.tool === "shell" || ev.tool === "bash";
        await ctx.permission.assert({
          sessionID: ev.sessionID, agent: ev.agent, action: shell ? "shell" : "owner-hook",
          resources: [target(ev.input), v.reason], metadata: { reason: v.reason, required: true, ownerHook: true },
          ...(shell ? {} : { source: { type: "tool", messageID: ev.messageID, id: ev.id } }),
        });
        return;
      }
      const why = v.decision === "ask" ? `${v.reason} [owner approval required; headless run]` : v.reason;
      throw new Error(`Refused by the owner's safety hook: ${why}`);
    }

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
      if (n + 1 >= ROUNDS) { rounds.delete(ev.sessionID); return; }   // out of rounds; the next turn starts fresh
      rounds.set(ev.sessionID, n + 1);
      await ctx.session.synthetic({
        sessionID: ev.sessionID, resume: true, description: "project check",
        text: `The project check \`${CHECK}\` failed (round ${n + 1} of ${ROUNDS}). Its output:\n\n` +
              "```\n" + r.tail + "\n```\n\nFix the cause, then finish your turn; the check runs again.",
      });
    });
  },
};
