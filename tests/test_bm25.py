from app.bm25 import score_documents, tokenize


def test_bm25_ranks_more_relevant_document_first():
    scores = score_documents(
        "blue bicycle",
        ["The bicycle is blue.", "A blue car is parked outside.", "Completely unrelated."],
    )
    assert scores[0] > scores[1] > scores[2]


def test_tokenizer_supports_chinese_without_external_segmenter():
    tokens = tokenize("我喜欢蓝色自行车")
    assert "蓝色" in tokens
    assert "自行" in tokens
    assert "车" in tokens
