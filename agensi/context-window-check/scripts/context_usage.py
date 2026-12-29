"""Prints how full the current Claude Code session's context window is.

Usage: python context_usage.py [--session ID] [--window TOKENS]

Needs Python 3.8+ and nothing else. Its sources are all on this computer:
1. The session's transcript, which records the token counts of every request, and where the session was compacted.
2. Claude Code's own /context command, run in a second, temporary Claude Code process, for the size of the window. It
   takes no model turn, runs none of the user's hooks and saves no session.
3. If this session was never compacted: where other sessions of the last two weeks with the same model were.
Only token counts, model names and dates are used. No message text is printed, stored or sent.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

LEVELS = [
    (50, "ROOMY", "carry on"),
    (75, "FILLING", "read selectively; write decisions down as they are made"),
    (90, "TIGHT", "save a hand-off now; compact before starting anything long"),
    (None, "NEARLY FULL", "finish the step at hand and save a hand-off; don't start anything new before compacting"),
]


def projects_folder():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"


def find_transcript(session):
    """Returns (path, whether it was a guess)."""
    projects = projects_folder()
    if session:
        if not re.fullmatch(r"[A-Za-z0-9-]+", session):
            return None, False
        return next(iter(projects.glob(f"*/{session}.jsonl")), None), False
    # Claude Code names a project's folder after its path, with every other character turned into a dash.
    folder = projects / re.sub(r"[^A-Za-z0-9]", "-", os.getcwd())
    return max(folder.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, default=None), True


def read_transcript(path):
    """Returns (tokens in use, where this session last compacted by itself, model)."""
    used = compacted_at = model = None
    with open(path, encoding="utf-8", errors="replace") as lines:
        for line in lines:
            if '"usage"' not in line and "compact_boundary" not in line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:  # the last line may still be being written
                continue
            if not isinstance(entry, dict) or entry.get("isSidechain"):  # a subagent has its own window
                continue
            if entry.get("subtype") == "compact_boundary":
                info = entry.get("compactMetadata") or {}
                # Counts from before a compaction no longer apply.
                used = info.get("postTokens")
                if info.get("trigger") == "auto":
                    compacted_at = info.get("preTokens")
                continue
            message = entry.get("message")
            usage = message.get("usage") if isinstance(message, dict) else None
            if entry.get("type") != "assistant" or not isinstance(usage, dict):
                continue
            total = sum(usage.get(key) or 0 for key in (
                "input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens"))
            if total:  # messages that Claude Code writes itself count zero
                used, model = total, message.get("model")
    return used, compacted_at, model


def compaction_elsewhere(model, now):
    """Where the newest other session with this model compacted by itself, or None."""
    recent = [p for p in projects_folder().glob("*/*.jsonl") if now - p.stat().st_mtime < 14 * 86_400]
    for path in sorted(recent, key=lambda p: p.stat().st_mtime, reverse=True)[:40]:
        if b"compact_boundary" not in path.read_bytes():
            continue
        _, compacted_at, used_model = read_transcript(path)
        if compacted_at and used_model == model:
            return compacted_at
    return None


def tokens(text):
    number, unit = re.fullmatch(r"([\d.,]+)\s*([km]?)", text.strip().lower()).groups()
    return round(float(number.replace(",", "")) * {"": 1, "k": 1_000, "m": 1_000_000}[unit])


def parse_context(text):
    """Returns (used, window, tokens kept free for auto-compaction or None), or None if this isn't /context output."""
    size = re.search(r"Tokens:\W*([\d.,]+\s*[km]?)\s*/\s*([\d.,]+\s*[km]?)", text, re.I)
    if not size:
        return None
    buffer = re.search(r"Auto-?compact buffer\s*\|\s*([\d.,]+\s*[km]?)", text, re.I)
    return tokens(size.group(1)), tokens(size.group(2)), tokens(buffer.group(1)) if buffer else None


def ask_claude_code(session):
    claude = os.environ.get("CLAUDE_CODE_EXECPATH")
    if not claude or not os.path.isfile(claude):
        claude = shutil.which("claude")
    if not claude:
        return None
    command = [claude, "-p", "/context", "--resume", session, "--fork-session", "--no-session-persistence",
               "--strict-mcp-config", "--settings", '{"disableAllHooks":true}']

    try:
        done = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=40)
    except (OSError, subprocess.SubprocessError):
        return None
    return parse_context(done.stdout.decode("utf-8", "replace"))


def report(used, window, compacts_at, notes):
    limit = compacts_at or window
    if not limit:
        lines = [f"Context: about {used:,} tokens used. Window size unknown, so no percentage.",
                 "For a percentage, run this again with --window and the size that the user's /context shows."]
    else:
        share, left = used / limit, max(0, limit - used)
        end = "auto-compaction at" if compacts_at else "the end of the window at"
        lines = [f"Context: about {used:,} tokens used, {share:.0%} of the way to {end} about {limit:,}"
                 f" ({left:,} tokens left)."]
        if window and compacts_at:
            lines.append(f"Window: {window:,} tokens, {used / window:.0%} used.")
        name, advice = next((n, a) for top, n, a in LEVELS if top is None or 100 * share < top)
        lines.append(f"Level: {name}: {advice}.")
    return "\n".join(lines + [f"Note: {note}" for note in notes])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--session", default=os.environ.get("CLAUDE_CODE_SESSION_ID"))
    parser.add_argument("--window", type=int, help="window size in tokens, if known")
    args = parser.parse_args()

    path, guessed = find_transcript(args.session)
    if not path:
        print("Can't measure: no Claude Code session found here. Ask the user to run /context, or estimate.")
        return 1
    used, compacted_at, model = read_transcript(path)
    answer = None if args.window else ask_claude_code(path.stem)
    if not used and answer:
        used = answer[0]
    if not used:
        print("Can't measure: this session has no token counts yet. Ask the user to run /context.")
        return 1

    window = args.window or (answer[1] if answer else None)
    compacts_at = answer[1] - answer[2] if answer and answer[2] else None
    notes = []
    if guessed:
        notes.append("session id unknown, so this is the newest session in this folder; it may be another one.")
    if window and used > window:
        notes.append(f"the reported window of {window:,} can't be right, so it is ignored.")
        window = compacts_at = None
    # With an automatic window size, the second process can report a larger window than the one this session has. Where
    # compaction really happened is better evidence.
    where = "this session"
    if not compacted_at:
        compacted_at, where = compaction_elsewhere(model, time.time()), "a recent session with the same model"
    expected = compacts_at or window
    if compacted_at and used < compacted_at and (not expected or compacted_at < expected * 0.9):
        if window:
            notes.append(f"Claude Code reports a window of {window:,} tokens, but {where} was compacted at "
                         f"{compacted_at:,}, so that is used here. The user's /context shows which is right.")
        else:
            notes.append(f"the window size is unknown; {where} was compacted at {compacted_at:,}, so that is used here.")
        window, compacts_at = None, compacted_at
    print(report(used, window, compacts_at, notes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
