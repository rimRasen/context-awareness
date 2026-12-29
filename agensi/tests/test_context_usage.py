"""Run: python -m unittest discover -s agensi/tests"""
import contextlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "context-window-check/scripts/context_usage.py"
spec = importlib.util.spec_from_file_location("context_usage", SCRIPT)
cu = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cu)

CONTEXT = """## Context Usage

**Model:** claude-opus-5-6
**Tokens:** 187.8k / 400k (47%)

| Category | Tokens | Percentage |
|----------|--------|------------|
| Messages | 135.4k | 13.5% |
| Autocompact buffer | 33k | 8.3% |
"""


def reply(total, **extra):
    usage = {"input_tokens": 2, "cache_read_input_tokens": total - 102, "cache_creation_input_tokens": 60,
             "output_tokens": 40}
    return {"type": "assistant", "message": {"usage": usage, "content": "PRIVATE words"}, **extra}


def compaction(trigger, before, after):
    return {"type": "system", "subtype": "compact_boundary",
            "compactMetadata": {"trigger": trigger, "preTokens": before, "postTokens": after}}


class ContextUsage(unittest.TestCase):
    def run_script(self, entries, answer=(0, 400_000, 33_000), args=("--session", "abc-1"), tail="",
                   others=(), settings=None, variable=None):
        with tempfile.TemporaryDirectory() as home:
            folder = Path(home, "projects", "C--work")
            folder.mkdir(parents=True)
            text = "".join(json.dumps(entry) + "\n" for entry in entries) + tail
            Path(folder, "abc-1.jsonl").write_text(text, "utf-8")
            Path(home, "settings.json").write_text(json.dumps(settings or {}), "utf-8")
            if others:
                Path(folder, "other.jsonl").write_text("".join(json.dumps(e) + "\n" for e in others), "utf-8")
            out = io.StringIO()
            env = {"CLAUDE_CONFIG_DIR": home, "CLAUDE_CODE_AUTO_COMPACT_WINDOW": variable or ""}
            with mock.patch.dict(os.environ, env), \
                    mock.patch.object(cu, "ask_claude_code", return_value=answer), \
                    mock.patch("sys.argv", ["context_usage.py", *args]), contextlib.redirect_stdout(out):
                code = cu.main()
        return code, out.getvalue()

    def test_newest_request_counts_all_parts(self):
        code, out = self.run_script([reply(50_000), reply(204_000)])
        self.assertEqual(code, 0)
        self.assertIn("about 204,000 tokens used, 56% of the way to auto-compaction at about 367,000 (163,000", out)
        self.assertIn("Window: 400,000 tokens, 51% used.", out)
        self.assertIn("Level: FILLING", out)

    def test_prints_no_message_text(self):
        self.assertNotIn("PRIVATE", self.run_script([reply(50_000)])[1])

    def test_subagents_and_empty_counts_are_skipped(self):
        zero = {"type": "assistant", "message": {"usage": {"input_tokens": 0, "output_tokens": 0}}}
        out = self.run_script([reply(100_000), reply(9_000, isSidechain=True), zero])[1]
        self.assertIn("about 100,000 tokens", out)

    def test_after_compaction_the_old_count_is_dropped(self):
        out = self.run_script([reply(366_000), compaction("auto", 367_800, 49_500)])[1]
        self.assertIn("about 49,500 tokens", out)
        self.assertNotIn("Note:", out)

    def test_half_written_last_line(self):
        self.assertIn("about 100,000 tokens", self.run_script([reply(100_000)], tail='{"type":"assistant","usage"')[1])

    def test_too_large_window_is_corrected_by_the_last_compaction(self):
        entries = [compaction("auto", 367_800, 49_500), reply(350_000)]
        out = self.run_script(entries, answer=(0, 1_000_000, 33_000))[1]
        self.assertIn("at about 367,800 (17,800 tokens left)", out)
        self.assertIn("Level: NEARLY FULL", out)
        self.assertIn("this session was compacted at 367,800", out)

    def test_manual_compaction_says_nothing_about_the_limit(self):
        out = self.run_script([compaction("manual", 90_000, 10_000), reply(20_000)])[1]
        self.assertNotIn("was compacted at", out)

    def test_without_window_there_is_no_percentage(self):
        code, out = self.run_script([reply(100_000)], answer=None)
        self.assertEqual(code, 0)
        self.assertIn("Window size unknown", out)
        self.assertNotIn("%", out)

    def test_given_window(self):
        out = self.run_script([reply(100_000)], answer=None, args=("--session", "abc-1", "--window", "200000"))[1]
        self.assertIn("50% of the way to the end of the window at about 200,000", out)

    def test_impossible_window_is_ignored(self):
        out = self.run_script([reply(300_000)], answer=(0, 200_000, 33_000))[1]
        self.assertIn("can't be right", out)
        self.assertNotIn("%", out)

    def test_levels(self):
        for used, level in ((183_000, "ROOMY"), (183_500, "FILLING"), (276_000, "TIGHT"), (331_000, "NEARLY FULL")):
            self.assertIn(f"Level: {level}:", cu.report(used, 400_000, 367_000, []))

    def test_unknown_session_and_paths(self):
        for session in ("nope", "../abc-1", "*"):
            code, out = self.run_script([reply(100_000)], args=("--session", session))
            self.assertEqual(code, 1)
            self.assertIn("Can't measure", out)

    def test_guessed_session_is_marked(self):
        with mock.patch.dict(os.environ), mock.patch("os.getcwd", return_value="C:/work"):
            os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
            out = self.run_script([reply(100_000)], args=())[1]
        self.assertIn("about 100,000 tokens", out)
        self.assertIn("it may be another one", out)

    def test_reads_the_context_command(self):
        self.assertEqual(cu.parse_context(CONTEXT), (187_800, 400_000, 33_000))
        self.assertEqual(cu.parse_context("Tokens: 41.6k / 1m (4%)"), (41_600, 1_000_000, None))
        self.assertIsNone(cu.parse_context("It looks like you meant to run /context"))

    def test_other_sessions_stand_in_for_the_first_compaction(self):
        other = [{**reply(1), "message": {**reply(90_000)["message"], "model": "m"}}, compaction("auto", 160_000, 9_000)]
        for model, expected in (("m", "at about 160,000"), ("other", "at about 967,000")):
            mine = {**reply(100_000), "message": {**reply(100_000)["message"], "model": model}}
            out = self.run_script([mine], answer=(0, 1_000_000, 33_000), others=other)[1]
            self.assertIn(expected, out)

    # A limit set to a number is trusted; on automatic, a second process may report a larger window than the session has.
    OLD = [compaction("auto", 160_000, 9_000), {**reply(90_000), "message": {**reply(90_000)["message"], "model": "m"}}]

    def mine(self, model="m"):
        return {**reply(100_000), "message": {**reply(100_000)["message"], "model": model}}

    def test_fixed_limit_beats_older_compactions(self):
        for settings in ({"modelSettings": {"m": {"autoCompactWindow": 1_000_000}}}, {"autoCompactWindow": 1_000_000}):
            out = self.run_script([self.mine()], answer=(0, 1_000_000, 33_000), others=self.OLD, settings=settings)[1]
            self.assertIn("at about 967,000", out)
            self.assertNotIn("Note:", out)

    def test_automatic_for_the_model_beats_the_general_number(self):
        settings = {"autoCompactWindow": 1_000_000, "modelSettings": {"m": {"autoCompactWindow": "auto"}}}
        out = self.run_script([self.mine()], answer=(0, 1_000_000, 33_000), others=self.OLD, settings=settings)[1]
        self.assertIn("at about 160,000", out)

    def test_number_for_another_model_does_not_count(self):
        settings = {"modelSettings": {"m-5": {"autoCompactWindow": 1_000_000}}}
        out = self.run_script([self.mine("m-5-6")], answer=(0, 1_000_000, 33_000), settings=settings)[1]
        self.assertIn("Note: the window size is on automatic", out)
        out = self.run_script([self.mine("m-5-20261001")], answer=(0, 1_000_000, 33_000), settings=settings)[1]
        self.assertNotIn("Note:", out)

    def test_variable_beats_the_settings(self):
        out = self.run_script([self.mine()], answer=(0, 1_000_000, 33_000), variable="300k",
                              settings={"autoCompactWindow": 1_000_000})[1]
        self.assertIn("at about 267,000", out)
        self.assertIn("Window: 300,000 tokens", out)

    def test_model_can_be_smaller_than_the_fixed_limit(self):
        out = self.run_script([self.mine()], answer=(0, 200_000, 33_000), settings={"autoCompactWindow": 1_000_000})[1]
        self.assertIn("at about 167,000", out)

    def test_fixed_limit_with_an_earlier_compaction_in_this_session(self):
        out = self.run_script([compaction("auto", 160_000, 9_000), self.mine()], answer=(0, 1_000_000, 33_000),
                              settings={"autoCompactWindow": 1_000_000})[1]
        self.assertIn("at about 967,000", out)
        self.assertIn("Note: this session was compacted at 160,000", out)

    def test_automatic_without_evidence_warns(self):
        out = self.run_script([self.mine()], answer=(0, 1_000_000, 33_000))[1]
        self.assertIn("Note: the window size is on automatic", out)
        self.assertNotIn("Note:", self.run_script([self.mine()], answer=(0, 200_000, 33_000))[1])
        agrees = [compaction("auto", 960_000, 9_000), self.OLD[1]]
        self.assertNotIn("Note:", self.run_script([self.mine()], answer=(0, 1_000_000, 33_000), others=agrees)[1])

    def test_given_window_keeps_the_reserve(self):
        out = self.run_script([self.mine()], answer=(0, 1_000_000, 33_000), others=self.OLD,
                              args=("--session", "abc-1", "--window", "400000"))[1]
        self.assertIn("at about 367,000", out)
        self.assertNotIn("Note:", out)

    def test_broken_settings_are_ignored(self):
        for settings in ([], {"modelSettings": 5, "autoCompactWindow": {}}, {"autoCompactWindow": "lots"}):
            self.assertIn("about 100,000 tokens", self.run_script([self.mine()], settings=settings)[1])

    def test_command_never_goes_through_a_shell(self):
        done = mock.Mock(stdout=CONTEXT.encode())
        with mock.patch.object(cu.shutil, "which", return_value="claude"), mock.patch.dict(os.environ), \
                mock.patch.object(cu.subprocess, "run", return_value=done) as run:
            os.environ.pop("CLAUDE_CODE_EXECPATH", None)
            self.assertEqual(cu.ask_claude_code("abc-1")[1], 400_000)
        self.assertIsInstance(run.call_args.args[0], list)
        self.assertNotIn("shell", run.call_args.kwargs)
        for flag in ("--no-session-persistence", "--fork-session"):
            self.assertIn(flag, run.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
