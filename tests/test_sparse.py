import zlib
from rag.sparse import to_sparse


def test_empty_text_is_empty_sparse():
    assert to_sparse("") == {}
    assert to_sparse("   ") == {}


def test_term_frequencies_counted_by_hashed_id():
    sv = to_sparse("password password reset")
    pw = zlib.crc32(b"password")   # tokenizer stems 'password' -> 'password'
    assert sv[pw] == 2.0
    assert len(sv) == 2            # 'password' and 'reset'


def test_stemming_merges_morphological_variants():
    # tokenize() stems, so 'passwords' and 'password' share an id
    a = to_sparse("password")
    b = to_sparse("passwords")
    assert set(a.keys()) == set(b.keys())
