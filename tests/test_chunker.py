from rag.chunker import Chunker


def test_short_text_is_single_chunk():
    chunks = Chunker(chunk_size=100, overlap=20).split(
        text="short text", source="a.md", title="A")
    assert len(chunks) == 1
    assert chunks[0].id == "a.md::0"
    assert chunks[0].text == "short text"


def test_long_text_splits_with_overlap():
    text = "x" * 250
    chunks = Chunker(chunk_size=100, overlap=20).split(
        text=text, source="a.md", title="A")
    # step = 100 - 20 = 80 -> windows start at 0, 80, 160, 240
    assert [c.chunk_index for c in chunks] == [0, 1, 2, 3]
    assert chunks[0].text == "x" * 100
    assert len(chunks[-1].text) == 10  # remaining chars at offset 240


def test_ids_are_stable_and_unique():
    chunks = Chunker(chunk_size=50, overlap=10).split(
        text="y" * 120, source="b.md", title="B")
    ids = [c.id for c in chunks]
    assert ids == sorted(set(ids), key=ids.index)  # no duplicates, in order
    assert all(c.id.startswith("b.md::") for c in chunks)


def test_overlap_must_be_less_than_size():
    import pytest
    with pytest.raises(ValueError):
        Chunker(chunk_size=50, overlap=50)
