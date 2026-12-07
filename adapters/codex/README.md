# Opt-in Codex memory supply

The `agent-recall-kit-supply` command handles Codex `UserPromptSubmit` events. It
queries an existing local Agent Recall Kit service and returns bounded evidence
as `hookSpecificOutput.additionalContext`. It does not install hooks, edit a host
configuration, start a service, or modify source memories.

Start with the usual `agent-recall-kit init --demo`, `build`, and `serve` workflow.
Copy `supply.example.json` to your own data directory and edit:

- `brain_config`: your existing `agent-recall-kit.json` path, relative to this file.
- `runtime_root`: a separate directory for hashed event/state records.
- `allowed_roots`: the absolute project directories where supply may run.
- `service_url`: the local HTTP service address, matching your service port.

Objects and focus words come from the memory service's `profile_file`. An optional
`shared-objects.json` beside the brain configuration can override the adapter's
object catalog; use the `objects` list with `id`, `pattern`, `focus`, and optional
regex `flags` (`i`). No author-specific objects or source library are included.

Run the command directly with a synthetic event before connecting a host:

```text
agent-recall-kit-supply --config /absolute/path/to/supply.json
```

It reads one JSON event from stdin. On Windows, a simple `.cmd` wrapper is useful
when the installed executable or configuration path contains spaces:

```bat
@echo off
"C:\path\to\venv\Scripts\agent-recall-kit-supply.exe" --config "C:\path\to\data\supply.json"
```

Register that wrapper as a command hook in your own Codex configuration:

```json
{
  "hooks": {
    "UserPromptSubmit": [{
      "hooks": [{
        "type": "command",
        "command": "C:\\path\\to\\memory-supply.cmd",
        "timeout": 2
      }]
    }]
  }
}
```

Review and trust the hook through Codex's supported host controls. Definitions
from different hook sources can accumulate; inspect existing hooks to avoid
installing two memory suppliers. Hook loading and trust are host/version
dependent; see the [Codex hooks documentation](https://learn.chatgpt.com/docs/hooks).

Supply performs at most one automatic query per `(session_id, turn_id)`, keeps a
short-lived focus, honors explicit opt-out, and skips standalone acknowledgements.
Query timeout, unavailable service and unexpected errors fail open. Quoted logs
alone do not trigger a historical lookup. Hand-written MCP queries remain
available for follow-up reading.

Rendering prioritizes readable evidence within `max_chars`. It preserves conflict
indications and marks budget exhaustion. Changed source versions are reported
without injecting stale source text; recovery requires a fresh query after an
authorized refresh or a separate check of the current source.

Adapter diagnostics distinguish `rendered` and `emitted`; `host_ack` remains
`unknown` without an actual host acknowledgement. To validate delivery, put a
fresh random non-sensitive fact in a temporary library, ask for it from a new
host conversation without including its value, and confirm that the model uses
it without a tool call. Also test explicit opt-out. Do not count a health check
or emitted log line alone as proof of model use.

The portable adapter has synthetic tests in this release. Windows Codex host
round trips were also checked with the local integration before packaging;
other hosts, OSes, and arbitrary profile configurations require their own checks.
