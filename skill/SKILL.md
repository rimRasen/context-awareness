---
name: context-awareness
description: Explains and manages the context-awareness mod, which tells Claude how full its own context window is. Use when asked how much context is left, whether the mod works, or how to install, change, turn off or remove it.
license: MIT
---

# context-awareness

This folder is a skill and a Claude Code mod in one. The mod (`hooks/`) does the work: when the context window passes 30,
50, 65, 75, 85, 90 or 95 percent of the way to auto-compaction, it adds one line to your context, like this:

> Your context window as of the last request, newest input not counted: 204,000 of 400,000 tokens used (51%).
> Auto-compaction at 368,000 (92%), 164,000 tokens away.

## What it needs

- Claude Code with support for mods (tested with 2.1.354 and 2.1.358 on Windows). Other agents can read this file, but
  the mod does nothing there.
- The whole folder at `~/.claude/skills/context-awareness/`, including the hidden `.claude-plugin` folder. This file
  alone doesn't measure anything.
- No settings change, no other program, no network access. It loads in sessions started after the folder is in place.

## When asked how much context is left

Quote the newest such line, and say that it doesn't count the input it came with. If there is none, the window is either
below 30 percent or the mod isn't loaded: say so and don't guess a number. The user can run `/context`.

## When asked whether it works

Run `claude plugin list`. It should show `context-awareness@skills-dir` as loaded. If it doesn't, check that
`.claude-plugin/plugin.json` and `hooks/hooks.json` exist in the folder, and that the session was started afterwards.

## Turn off, remove, change

- Off and on: `claude plugin disable context-awareness@skills-dir`, and `enable`.
- Remove: delete the folder `~/.claude/skills/context-awareness`, only when the user asks for it.
- Steps and wording: `STEPS` and `lineFor` in `hooks/report.ts`.
- If it was also installed as a plugin from a marketplace, keep only one of the two, or lines can appear twice.
