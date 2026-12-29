"""Builds dist/context-awareness-skill-<version>.zip: SKILL.md at the root, with the mod's files beside it.

Unzipped into ~/.claude/skills/context-awareness/ it loads as a skill and as a mod. Same input, same bytes.
"""
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = {
    "SKILL.md": "skill/SKILL.md",
    ".claude-plugin/plugin.json": ".claude-plugin/plugin.json",
    "hooks/hooks.json": "hooks/hooks.json",
    "hooks/register.ts": "hooks/register.ts",
    "hooks/report.ts": "hooks/report.ts",
    "LICENSE": "LICENSE",
}

version = json.loads((ROOT / ".claude-plugin/plugin.json").read_text("utf-8"))["version"]
out = ROOT / "dist" / f"context-awareness-skill-{version}.zip"
out.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for name, source in FILES.items():
        info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o644 << 16
        z.writestr(info, (ROOT / source).read_text("utf-8").replace("\r\n", "\n").encode())
print(out)
