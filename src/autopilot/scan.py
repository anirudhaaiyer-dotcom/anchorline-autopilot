"""Secret and address scan for anything public: tracked files, data/ and the built site."""
import os
import re
import subprocess
from pathlib import Path

from .logs import KEY_SHAPES, SECRET_ENVS

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PUBLIC_OK_EMAIL_HOSTS = ("example.com", "example.test", "users.noreply.github.com")
NEWS_CACHE = "items.jsonl"   # third-party news text, kept in the Actions cache and never committed or published


def scan(roots: list[str], tracked: bool = True) -> list[str]:
    secrets = [v for k in SECRET_ENVS if len(v := os.environ.get(k, "")) >= 6]
    files: list[Path] = []
    if tracked:
        files += [Path(f) for f in subprocess.run(["git", "ls-files"], capture_output=True, text=True).stdout.split()]
    public: set[Path] = set()
    for r in roots:
        got = [p for p in Path(r).rglob("*") if p.is_file()] if Path(r).exists() else []
        files += got
        public.update(got)
    hits = []
    for f in files:
        if not f.is_file() or f.suffix in (".png", ".ico", ".lock") or f.parts[0] in (".venv", ".git"):
            continue
        t = f.read_text(errors="ignore")
        if any(s in t for s in secrets):
            hits.append(f"{f}: secret value")
        if KEY_SHAPES.search(t) and "tests" not in f.parts:
            hits.append(f"{f}: key-shaped string")
        if f in public and f.name != NEWS_CACHE and any(not m.endswith(PUBLIC_OK_EMAIL_HOSTS) for m in EMAIL.findall(t)):
            hits.append(f"{f}: email address")
    return hits
