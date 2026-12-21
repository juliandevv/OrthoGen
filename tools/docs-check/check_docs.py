"""Check the project's Markdown docs for broken references. Read-only.

Usage (from the project root):
    python -P tools/docs-check/check_docs.py

Checks:
  link     [text](path) where path doesn't exist
  section  [doc](x.md) -> "Section" where no heading or **bold label** in x.md matches
  readme   a docs/ file or tools/ folder not linked from README.md
           (docs/status.md and docs/assets.md are linked from CLAUDE.md and README.md's intro)

Exit code 1 when anything is found. Ported from the S4Sampler and Monarch_V2 checker.
"""
import os
import re
import sys
from urllib.parse import unquote

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SKIP_DIRS = {"subset_test", "work", "node_modules", "__pycache__"}

LINK = re.compile(r"\[[^\]]*\]\(([^)\s#]+)(#[^)\s]*)?\)")
SECTION = re.compile(r"\[[^\]]*\]\(([^)#\s]+\.md)\)\s*→\s*\"((?:\\\"|[^\"])+?)\"(?=[\s).,;:|]|$)", re.S)
HEADING = re.compile(r"^#{1,6}\s+(.*)$", re.M)
BOLD = re.compile(r"\*\*(.+?)\*\*", re.S)


def norm(s):
    return " ".join(s.replace('\\"', '"').split()).lower()


def md_files():
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith(".")]
        for f in files:
            if f.endswith(".md"):
                yield os.path.join(d, f)


_labels = {}


def labels(path):
    """Headings and bold labels of a doc, normalised."""
    if path not in _labels:
        try:
            t = open(path, encoding="utf-8").read()
        except OSError:
            t = ""
        _labels[path] = [norm(h) for h in HEADING.findall(t)] + [norm(b) for b in BOLD.findall(t)]
    return _labels[path]


def rel(p):
    return os.path.relpath(p, ROOT).replace("\\", "/")


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def check():
    problems = []

    def add(kind, f, text, pos, msg):
        problems.append(f"{rel(f)}:{line_of(text, pos)}: [{kind}] {msg}")

    for f in md_files():
        text = open(f, encoding="utf-8").read()
        base = os.path.dirname(f)

        for m in LINK.finditer(text):
            u = m.group(1)
            if re.match(r"^[a-z]+:", u) or u.startswith("#"):
                continue  # URLs, mailto, in-page anchors
            if not os.path.exists(os.path.normpath(os.path.join(base, unquote(u)))):
                add("link", f, text, m.start(), f"missing target {u}")

        for m in SECTION.finditer(text):
            p = os.path.normpath(os.path.join(base, m.group(1)))
            if not os.path.exists(p):
                continue  # reported as a link
            if not any(norm(m.group(2)) in h for h in labels(p)):
                add("section", f, text, m.start(), f'no heading or bold label "{m.group(2).strip()}" in {m.group(1)}')

    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
    docs = os.path.join(ROOT, "docs")
    for d, _, files in os.walk(docs):
        for name in files:
            r = rel(os.path.join(d, name))
            if r in ("docs/status.md", "docs/assets.md"):
                continue
            if r not in readme:
                problems.append(f"README.md: [readme] {r} isn't linked")
    tools = os.path.join(ROOT, "tools")
    for d in sorted(os.listdir(tools)):
        if os.path.isdir(os.path.join(tools, d)) and not d.startswith((".", "_")) and f"tools/{d}/" not in readme:
            problems.append(f"README.md: [readme] tools/{d}/ isn't listed")

    return problems


def main():
    probs = check()
    for p in probs:
        print(p)
    print(f"{len(probs)} problem(s)", file=sys.stderr)
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())
