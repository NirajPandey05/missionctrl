# Platform Adapters

MissionCtrl agent files adapted for each AI coding platform. The core agent logic is identical; only the format and integration conventions differ.

## Which Adapter for Which Platform

| Platform | Directory | Agent Format | Notes |
|----------|-----------|--------------|-------|
| GitHub Copilot | `copilot/` | `.agent.md` with YAML frontmatter | Native format |
| Claude Code | `claude-code/` | CLAUDE.md project instructions + agents/ | Uses Claude Code conventions |
| Cursor | `cursor/` | `.cursor/rules` + agents/ | No YAML frontmatter |
| Generic | `generic/` | Plain markdown, no platform syntax | Any LLM tool |

## Usage

### GitHub Copilot
Copy files from `copilot/` into your project root. No setup needed — Copilot picks up `.agent.md` files automatically.

### Claude Code
Copy `claude-code/CLAUDE.md` content into your project's `CLAUDE.md`. Copy agents from `claude-code/agents/` into your project's agent directory or reference them directly.

### Cursor
Copy the `cursor/.cursor/` directory into your project root. Cursor picks up rules files automatically.

### Generic
Use files from `generic/` as system prompts or paste into your AI tool's instruction field. Each file is self-contained.

## Keeping Adapters in Sync

The canonical agent source is `agents/`. When updating agents:
1. Update the source in `agents/`
2. Update the relevant adapter(s) to match
3. Platform-specific syntax changes are acceptable; logic must stay identical
