from rag.loader import load_documents


def test_loads_markdown_files(tmp_path):
    (tmp_path / "a.md").write_text("# Title A\n\nbody a", encoding="utf-8")
    (tmp_path / "b.md").write_text("no heading here", encoding="utf-8")
    docs = sorted(load_documents(str(tmp_path)), key=lambda d: d.source)
    assert len(docs) == 2
    assert docs[0].source == "a.md"
    assert docs[0].title == "Title A"
    assert docs[1].title == "b.md"  # falls back to filename


def test_ignores_non_markdown(tmp_path):
    (tmp_path / "a.md").write_text("# A\nx", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("ignore me", encoding="utf-8")
    docs = load_documents(str(tmp_path))
    assert [d.source for d in docs] == ["a.md"]


def test_skips_unreadable_file_without_crashing(tmp_path):
    (tmp_path / "good.md").write_text("# Good\nok", encoding="utf-8")
    # a directory named like a markdown file should be skipped, not crash
    (tmp_path / "weird.md").mkdir()
    docs = load_documents(str(tmp_path))
    assert [d.source for d in docs] == ["good.md"]
