from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import tempfile


class ResearchError(ValueError):
    pass


def canonical(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def contained(root: Path, relative: str) -> Path:
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
        raise ResearchError("Input must be a nonempty relative path")
    root = root.resolve()
    p = (root / relative).resolve()
    if p == root or root not in p.parents or not p.is_file():
        raise ResearchError("Input is missing or escapes the project directory")
    if p.stat().st_size > 8_000_000:
        raise ResearchError("Input exceeds the 8 MB limit")
    return p


def atomic_write(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.is_symlink():
        raise ResearchError("Refusing symlink output")
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".write-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def reject_symlink_path(path: Path):
    """Reject links in a path before reading evidence or creating new outputs."""
    path = Path(path).absolute()
    if any(part.is_symlink() for part in (path, *path.parents)):
        raise ResearchError("Symlink paths are not accepted")


def write_new_file(path: Path, content: str | bytes):
    """Publish a complete file atomically, without replacing any existing file."""
    path = Path(path)
    reject_symlink_path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".write-")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content.encode("utf-8") if isinstance(content, str) else content)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(tmp, path)
        except FileExistsError as exc:
            raise ResearchError("Use a new output file") from exc
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


PATTERNS = {
    "key": re.compile(r"sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[A-Z0-9]{16}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "email": re.compile(r"(?<![\w.-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "home": re.compile(r"/Users/[^/\s\"']+|C:\\Users\\[^\\\s\"']+"),
    "phone": re.compile(r"(?<![\w.])1[3-9]\d{9}(?![\w.])"),
}


def redact(text: str) -> str:
    for kind, regex in PATTERNS.items():
        text = regex.sub(f"[REDACTED_{kind.upper()}]", text)
    return text


def private_directory(path: Path):
    if path.is_symlink():
        raise ResearchError("Refusing symlink run directory")
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path, 0o700)
