"""Builds dist/context-window-check-<version>.zip for the Agensi marketplace, or stops if a packaging rule is broken.

The rules are from agensi.io/docs: packaging, what-you-can-sell, review-and-approval, and terms 6.3a.
"""
import re
import sys
import zipfile
from pathlib import Path

SKILL = Path(__file__).resolve().parent / "context-window-check"
ALLOWED = ("SKILL.md", "scripts/", "references/", "templates/", "assets/")

files = {p.relative_to(SKILL).as_posix(): p.read_text("utf-8").replace("\r\n", "\n")
         for p in sorted(SKILL.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}
problems = []
for name, text in files.items():
    if not name.startswith(ALLOWED):
        problems.append(f"{name}: only SKILL.md, scripts, references, templates and assets belong here")
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9 ._/-]*", name):
        problems.append(f"{name}: file name not allowed")
    if re.search(r"https?://|github\.com", text):
        problems.append(f"{name}: links to another website")
    if name.startswith("scripts/") and len(text.encode()) > 20_000:
        problems.append(f"{name}: over 20 KB")
    if re.search(r"shell=True|os\.system|\beval\(|\bexec\(|base64|urllib|requests|socket", text):
        problems.append(f"{name}: a pattern that the security scan flags")
head = re.match(r"---\n(.*?)\n---\n", files.get("SKILL.md", ""), re.S)
fields = dict(line.split(": ", 1) for line in head.group(1).splitlines()) if head else {}
for field in ("name", "description", "summary", "version"):
    if not fields.get(field):
        problems.append(f"SKILL.md: no {field} in the frontmatter")
if len(fields.get("description", "")) > 1024 or len(fields.get("summary", "")) > 300:
    problems.append("SKILL.md: description over 1,024 or summary over 300 characters")
for name in files:
    if name != "SKILL.md" and name not in files.get("SKILL.md", ""):
        problems.append(f"{name}: SKILL.md never mentions it")
if problems:
    sys.exit("\n".join(problems))

out = SKILL.parent.parent / "dist" / f"{fields['name']}-{fields['version']}.zip"
out.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(out, "w") as z:
    for name, text in files.items():
        info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))  # same input, same bytes
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o644 << 16
        z.writestr(info, text.encode())
print(out)
