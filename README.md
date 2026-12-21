# context-awareness

A Claude Code mod that tells **Claude**, not you, how full its own context window is.

Claude Code shows you the context figures, but Claude itself doesn't see them unless it asks. This mod adds one short
line to its context when the window passes 30, 50, 65, 75, 85, 90 or 95 percent of the way to auto-compaction:

> Your context window as of the last request, newest input not counted: 204,000 of 400,000 tokens used (51%).
> Auto-compaction at 368,000 (92%), 164,000 tokens away.

From 85 percent on, the line also says that work continues automatically after compaction, and that decisions and next
steps written in the project's own notes survive it in full. It never tells Claude to stop or to hurry.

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

## How it behaves

- **When:** after a tool result, so it also works inside long turns, or beside your next prompt. One line per step, never
  one per tool call. Lines are only added at the end, so earlier context stays as it was.
- **Figures:** Claude Code's own measurement (`$.session.usage`), including the real window size and compaction point.
  The full measurement runs again only after the count has moved by 1 percent of the window.
- **Start over:** the steps are reset by a compaction, `/clear`, a resume, or a clear drop in use.
- **Subagents** get no line, since the figures are the main conversation's.
- **On failure** nothing is added, and the tool result or prompt goes on as it was. A measurement that takes longer than
  one second is skipped.
- **Privacy:** no network calls, no files written, nothing logged.

## Limits

- The figure doesn't include the tool result or prompt it arrives with. After a very large read, the window is fuller
  than the line says.
- With auto-compaction off, the steps count towards the whole window. That wording is covered by unit tests only.
- Tested on Claude Code 2.1.354 on Windows. Other versions and systems are untested.

## Change it

The steps are `STEPS` in `hooks/report.ts`, the wording is `lineFor` in the same file. Check a change with
`claude plugin validate .` and `claude plugin test .`.

MIT license.
