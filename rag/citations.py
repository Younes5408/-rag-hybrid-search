import re
from rag.models import RetrievedChunk

_MARKER = re.compile(r"\[(\d+)\]")


def extract_cited_sources(answer: str, context: list[RetrievedChunk]) -> list[str]:
    sources: list[str] = []
    seen: set[str] = set()
    for match in _MARKER.finditer(answer):
        pos = int(match.group(1))
        if 1 <= pos <= len(context):
            src = context[pos - 1].chunk.source
            if src not in seen:
                seen.add(src)
                sources.append(src)
    return sources
