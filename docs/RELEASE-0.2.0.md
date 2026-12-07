# Agent Recall Kit 0.2.0

This release improves retrieval and adds an opt-in Codex evidence supplier while
retaining the profile-driven configuration, activation/decay, pinning, feedback,
and backup workflows from 0.1.0. It remains an experimental Windows-tested release.

## Changes

- Conservative same-source evidence merging checks the full competing set before
  display truncation. Only narrowly verified identical conclusions or explicit
  complementary groups can merge. Conflicting claims, conditions, numbers,
  semantic headings and cross-document competitors retain ambiguity.
- Code, indentation, inline literals and quoted text keep significant whitespace
  and punctuation during compatibility checks. Required merged evidence must fit
  `max_items`; unrelated lower-ranked material is not added to a confirmed merge.
- `intent` distinguishes origin, resource location, recalled experience and
  procedures. Incomplete references require context; unrelated old focus cannot
  take over a complete new question. Unsolved method placeholders do not count as
  usable steps, and a generic path does not confirm an unknown project location.
- Query results add `recall` (whether useful clues exist) and `confirmation`
  (whether a single answer is supported). Source changes, conflicts and missing
  evidence remain visible. A partial answer is not treated as no memory.
- Health adds `last_refreshed_at` and `last_refresh_revision`, including fallback
  for older snapshots. Other edits do not impersonate an index refresh.
- `agent-recall-kit-supply` implements an optional Codex `UserPromptSubmit`
  adapter with profile-based objects, user opt-out, per-turn deduplication,
  bounded evidence rendering, stale-source notices and fail-open timeouts.

## Upgrade

Keep a verified 0.1.0 package and back up your data before upgrading. Stop the
service you own, install the 0.2.0 wheel, then restart it with the same explicit
configuration and data directory. This release does not require a destructive
graph migration. Source files remain authoritative; existing activation,
feedback, pinning and reviewed graph decisions are preserved.

```text
python -m pip install --upgrade /path/to/agent_recall_kit-0.2.0-py3-none-any.whl
agent-recall-kit-ctl status --config /path/to/agent-recall-kit.json
```

The response `schema_version` remains `1.0`; the new result fields are additive.
Clients should preserve uncertainty and may ignore fields they do not use.
Codex supply requires explicit configuration and host trust; upgrading a Python
package does not silently enable hooks. See [Codex setup](../adapters/codex/README.md).

## Validation and limits

All 67 tests pass on Windows / Python 3.13. Tests cover existing activation/feedback and workflow behavior, conservative
merge boundaries, protected literals, new intents, context routing, source
freshness, refresh metadata and the portable supply adapter. Release artifacts
are installed into a fresh environment and checked with a synthetic demo library.
No private source library, credentials, runtime state or author configuration is
part of the release.

Prior local Windows Codex checks demonstrated random-fact delivery in new
conversations, explicit opt-out, and a trusted daily hook without a trust bypass.
Those host checks used the local integration; the public adapter's profile
adaptation is covered by the release tests. They do not establish every host,
model or remote client as validated. Linux/macOS and broader host combinations
remain unverified. Retrieval is not a promise of perfect recall or continuous
autonomous activity. See [limits](LIMITS.md).

The v0.1.0 tag and its original release assets remain available for rollback.
