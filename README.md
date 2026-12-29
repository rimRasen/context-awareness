# context-awareness

A Claude Code mod that tells **Claude**, not you, how full its own context window is.

Claude Code shows you the context figures, but Claude itself doesn't see them unless it asks. This mod adds one short
line to its context when the window passes 30, 50, 65, 75, 85, 90 or 95 percent of the way to auto-compaction:

> Your context window as of the last request, newest input not counted: 204,000 of 400,000 tokens used (51%).
> Auto-compaction at 368,000 (92%), 164,000 tokens away.

From 85 percent on, the line ends with:

> Work continues automatically after it, so carry on as planned; decisions and next steps written in the project's own
> notes survive it in full.

With auto-compaction off, the line says so, and from 85 percent on it ends with "Good moment to have decisions and next
steps written in the project's own notes." That is all the text the mod ever adds. It never tells Claude to stop.

## Try it

Once a session is past the first step (30 percent), ask for example:

- "How much of your context window is left before auto-compaction?"
- "Quote the newest line you were given about your context window."
- "Going by what you know about your context window, would you read these five files whole or in parts?"

## Install

At the prompt of a terminal session (answer `y` to add the marketplace, then pick a scope):

```
/plugin install context-awareness --marketplace rimRasen/context-awareness
```

From a shell:

```
claude plugin install context-awareness --marketplace rimRasen/context-awareness
```

In the desktop app: click + next to the prompt box, then Plugins, Add marketplace with `rimRasen/context-awareness`,
then Add plugin.

Turn it off with `claude plugin disable context-awareness@context-awareness`.

### As a skills folder

`python scripts/build_skill_zip.py` builds `dist/context-awareness-skill-<version>.zip`: the mod plus a `SKILL.md` that
tells Claude how to explain, check and remove it. Unzip it into `~/.claude/skills/context-awareness/` and start a new
session. Delete the folder to uninstall. No settings file is touched. Use this or the plugin install, not both. It only
works where the folder stays on disk, so not on marketplaces that load a skill's text into the chat.

### Without the mod: a skill that checks on demand

`agensi/context-window-check/` is a separate skill for places that can't install a mod. It has no hooks: Claude runs a
small Python script when you ask about context, or before long work, and gets advice on compacting and handing off. It
doesn't warn by itself, which is what the mod is for. `python agensi/build_zip.py` checks the marketplace's packaging
rules and builds the zip; `python -m unittest discover -s agensi/tests` runs its tests.

## How it behaves

- **When:** after a tool result, so it also works inside long turns, or beside your next prompt. One line per step, never
  one per tool call. Lines are only added at the end, so earlier context stays as it was.
- **Figures:** Claude Code's own measurement (`$.session.usage`), including the real window size and compaction point.
  The full measurement runs again only after the count has moved by 1 percent of the window.
- **Start over:** the steps are reset by a compaction, `/clear`, a resume, or a clear drop in use.
- **Subagents** get no line, since the figures are the main conversation's.
- **On failure** nothing is added, and the tool result or prompt goes on as it was. A measurement that takes longer than
  one second is skipped.
- **Privacy:** no network calls, no files written, nothing logged. The mod reads token counts, the model's name and the
  session's id, all inside Claude Code. It doesn't read your messages, files or tool results, and collects nothing.

## Does it improve results?

Not measurably, in the one kind of task tested. The same job was run with the mod on and off: read long logs one by one,
collect facts, write them all down at the end, with at least one compaction on the way. A script scored the answers.

| Job | Pairs of runs | Correct, on / off | Notes saved before compaction, on / off | Mean cost | Mean time |
|---|---|---|---|---|---|
| Haiku 5.5, 96 facts | 12 | 100% / 100% | 12 of 12 / 0 of 12 | +8% | +20% |
| Haiku 5.5, 600 facts | 8 | 100% / 100% | 8 of 8 / 0 of 8 | +2% (may be chance) | +8% (may be chance) |
| Opus 5.6, 96 facts | 3 | 100% / 100% | 1 of 3 / 0 of 3 | +2% (may be chance) | +9% (may be chance) |

- What changed is what Claude knows and does. Asked for its window size and compaction point, Haiku was right in 6 of 6
  runs with the mod and in 0 of 6 without it. It also saved notes before compaction, which it never did otherwise.
- The compaction summary kept every fact by itself, so those notes were not needed here.
- Not tested: long work that rests on decisions and their reasons, which a summary may keep less well.

## Limits

- The figure doesn't include the tool result or prompt it arrives with. After a very large read, the window is fuller
  than the line says.
- With auto-compaction off, the steps count towards the whole window. That wording is covered by unit tests only.
- Tested on Claude Code 2.1.354 on Windows. Other versions and systems are untested.

## Change it

The steps are `STEPS` in `hooks/report.ts`, the wording is `lineFor` in the same file. Check a change with
`claude plugin validate .` and `claude plugin test .`.

## Help

Questions and bugs: https://github.com/rimRasen/context-awareness/issues

MIT license.
