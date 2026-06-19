import os
from dataclasses import dataclass


@dataclass(frozen=True)
class LoadedDoc:
    text: str
    source: str
    title: str


def _extract_title(text: str, fallback: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return fallback


def load_documents(directory: str) -> list[LoadedDoc]:
    docs: list[LoadedDoc] = []
    for name in sorted(os.listdir(directory)):
        if not name.endswith(".md"):
            continue
        path = os.path.join(directory, name)
        try:
            with open(path, "r", encoding="utf-8") as f:
                text = f.read()
        except (OSError, UnicodeDecodeError):
            # skip unreadable files instead of crashing the batch
            continue
        docs.append(LoadedDoc(text=text, source=name,
                              title=_extract_title(text, name)))
    return docs
