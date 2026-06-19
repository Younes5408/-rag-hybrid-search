from rag.models import Chunk


class Chunker:
    def __init__(self, chunk_size: int, overlap: int):
        if overlap >= chunk_size:
            raise ValueError("overlap must be smaller than chunk_size")
        self.chunk_size = chunk_size
        self.overlap = overlap

    def split(self, text: str, source: str, title: str) -> list[Chunk]:
        text = text.strip()
        if not text:
            return []
        step = self.chunk_size - self.overlap
        chunks: list[Chunk] = []
        index = 0
        start = 0
        while start < len(text):
            window = text[start:start + self.chunk_size]
            chunks.append(Chunk(
                id=f"{source}::{index}",
                text=window,
                source=source,
                title=title,
                chunk_index=index,
            ))
            index += 1
            start += step
        return chunks
