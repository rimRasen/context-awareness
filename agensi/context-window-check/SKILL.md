---
name: context-window-check
description: Measures how full your own context window is and says what to do about it. In Claude Code it gives real token counts, not a guess. Run it BEFORE you start any long job (a migration, a refactor, going through many files, a plan with many steps), before you read the first file, and again when a session has run long. Also use it when the user asks how much context is left, whether to compact or start a new session, or whether a task still fits. Not for small, quick tasks.
summary: Checks how full your AI agent's context window really is, and what to do before it runs out.
version: 1.0.1
tags: context-window, tokens, claude-code, handoff, compaction
keywords: context left, context usage, token count, auto-compact, long session, hand-off note
use_cases: Check how much context is left; Decide whether a big task fits in this session; Write a hand-off note before compacting or starting a new session
---

# Context window check

An agent's context window holds everything it can currently see: instructions, messages, files read, tool output. When it
fills up, older parts are summarised or dropped, and details get lost. You can't feel how full it is, so measure it.

## 1. Measure

**In Claude Code:** run `scripts/context_usage.py` with Python 3.8 or newer. If this skill was loaded without files on
disk, write the script unchanged to a temporary file, run it and remove it.

```
python context_usage.py
```

Use `python3` where `python` isn't found. The script takes a few seconds and prints something like this:

```
Context: about 204,000 tokens used, 56% of the way to auto-compaction at about 367,000 (163,000 tokens left).
Window: 400,000 tokens, 51% used.
Level: FILLING: read selectively; write decisions down as they are made.
```

- It reads token counts from the session's own transcript, the auto-compact window from Claude Code's settings, and the
  window size from the `/context` command, run in a second, temporary process. If the setting is automatic and this
  session was never compacted, it also looks up at how many tokens other recent sessions on this computer were. No
  message text is printed, and the script itself sends nothing anywhere.
- Repeat every `Note:` line that it prints to the user: it says what is uncertain.
- If the user has told you the window size, or `/context` showed it, add `--window 400000` (with that number).
- If a note says that the limit is uncertain and the answer depends on it, ask the user to type `/context`, then run the
  script again with the size it shows. To settle it for good, the user can set a fixed limit with, for example,
  `/autocompact 400k`. That changes when their sessions are compacted, so mention it, but don't push it.
- In a subagent it measures the main session, not the subagent. Say so.

**If the script can't run or can't measure:** ask the user to type `/context` and tell you the figure. You can't run that
command yourself.

**In any other agent** (Cursor, Codex, ChatGPT, Claude in the browser and so on): there is no measurement. Use the
figure that the app shows the user, if it shows one. Otherwise give a rough estimate and call it that: about 4
characters of English text or 3 of code per token, counting the files and output you have read in this conversation.
Never state an estimate as a measurement.

## 2. Tell the user

One or two sentences: the figure, how far away compaction is, and whether it matters for what comes next. For example:
"I've used about 204,000 tokens and have 163,000 left before auto-compaction. The refactor should fit."

If you checked on your own before a task, and the level is ROOMY, don't report it. Just start.

## 3. Before long work, check that it fits

Estimate what the task will add:

- Files to read: their total size in bytes divided by 4. Count files that you will read twice, twice.
- Edits, test runs and fixes: usually more than the reading. Double the figure.

Compare that with the distance to auto-compaction (or to the window's end). This is a rough guide, so treat a close call
as "doesn't fit". If it doesn't fit, use the next step before you start, not halfway through.

## 4. Act on the level

The level is measured on the way to auto-compaction, or to the end of the window where there is no auto-compaction.

| Level | Used | What to do |
| --- | --- | --- |
| ROOMY | under 50% | Carry on. |
| FILLING | 50 to 74% | Search first and read only the parts you need. Keep command output short. Write decisions and their reasons into the project's notes as you make them. |
| TIGHT | 75 to 89% | Fill in `templates/handoff.md` now. Before a new long task, suggest compacting, or a new session if the task doesn't need this conversation. |
| NEARLY FULL | 90% and up | Finish the step at hand, save the hand-off, and tell the user. Start nothing new before compacting. |

**Don't stop early.** A high level is no reason to cut a task short, skip tests or give a thinner answer. In Claude Code,
work goes on by itself after auto-compaction. The aim is that nothing important exists only in the conversation by then.

**Compact or start fresh?** Ask whether the next task needs this conversation.

- It does: suggest compacting. Give the user a line to paste that names what must survive, for example
  `/compact Keep the decisions and reasons, the failing test in auth_test.py, and the next steps.`
- It doesn't: suggest a new session, with the hand-off as its first message if anything carries over.

Only the user can do either, so say what to type and why.

## 5. Write the hand-off

Use `templates/handoff.md`. Put it where the project keeps its notes. If there is no such place, show it in the chat and
ask before you create a file. Write it for someone who has seen nothing of this conversation: exact file names, commands
and error messages, and the reason behind each decision. Leave out passwords, keys and tokens.

## Where it works

| Agent | Measuring | Advice and hand-off |
| --- | --- | --- |
| Claude Code (terminal, and the Code tab in the Claude desktop app) | Real token counts, by script | Yes |
| Other agents that can run commands | Estimate only | Yes |
| Chat apps without commands | Estimate only | Yes, shown in the chat |

Tested with Claude Code 2.1.358 on Windows. The script needs Python 3.8+ and permission to run a command.

## Limits

- It measures when it is used. It doesn't watch in the background or warn on its own.
- The tokens used are Claude Code's own count. The limit is just as reliable when the auto-compact window is set to a
  number. When it is on automatic, Claude Code can report a larger window than this session has. The script then goes by
  earlier compactions, or prints a `Note:` that the limit may be too high.
- It can't see a window size that was set with a launch option such as `--autocompact`. Pass that size with `--window`.
- The figure is as of the last request, so a very large file read a moment ago may not be counted yet.
- It saves no tokens by itself. Loading it uses about 4,000, script included.
- The transcript format and `/context` belong to Claude Code and can change. The script then says that it can't measure.
