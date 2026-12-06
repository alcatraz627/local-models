# Slice 0 probe result, 2026-12-07, opencode 2.2.5

Script: `/private/tmp/claude-501/s/026713688491/scratchpad/bridge-probe.py` (stand-in model, private server, no cost).

| Question | Answer | Evidence |
|---|---|---|
| Do inline `OPENCODE_CONFIG_CONTENT` instructions add to or replace the config file's list? | Add. Both files reached the system prompt | `system_has_A_config_file: true`, `system_has_B_inline: true` |
| Does a shell call set to `ask` reach the HTTP permission API? | Yes: `permission.asked`, action `shell`, `resources: ["rm victim.txt"]`, `metadata: null` | probe report |
| Can a real gcc PreToolUse hook gate it, fed Claude-hook JSON? | Yes. `safe-delete.sh` answered `{"decision":"block",...}` with exit 0; reject reply HTTP 204; the file survived; the model's tool result carried the hook's reason | `victim_still_exists: true`, `tool_result_model_saw` |

What the bridge must handle, learned here:
- Hooks block two ways: exit 2 with stderr, or exit 0 with JSON `decision: block` (safe-delete uses the second). Parse both.
- Hook text carries ANSI colour and emoji; strip SGR before passing the reason to the model.
- The command comes from `resources[0]`, not `metadata`.

Still unproven: a TUI attached to the same server (who answers first), and opencode 2.3.x.
