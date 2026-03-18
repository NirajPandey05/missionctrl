# Copilot Adapter

The `agents/` directory at the repo root contains the native `.agent.md` files for GitHub Copilot. This adapter directory exists for symmetry — copy the files from `../../agents/` directly.

## Setup

1. Copy all `*.agent.md` files from `../../agents/` into your project root (or a subfolder Copilot can find)
2. Install the CLI: `cd ../../cli && pip install -e .`
3. Invoke with: `@Houston Execute the flight plan at plan.md`

## CLI Integration

Add to your project's `.vscode/settings.json`:
```json
{
  "github.copilot.chat.codeGeneration.instructions": [
    { "text": "The missionctrl CLI is available. Use it for all state transitions and logging." }
  ]
}
```
