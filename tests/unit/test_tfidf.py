import math

import pytest

from ytintel.domain.tfidf import build_idf, cosine, vectorize

DOCS = [
    ["linear", "algebra", "matrix", "matrix"],
    ["linear", "algebra", "vector"],
    ["python", "tutorial", "loop"],
    ["matrix", "vector", "python"],
]


@pytest.mark.req("FR-1.3")
def test_idf_is_smoothed():
    idf = build_idf(DOCS)
    assert idf["python"] == pytest.approx(math.log(5 / 3) + 1)   # df = 2
    assert idf["loop"] == pytest.approx(math.log(5 / 2) + 1)     # df = 1


@pytest.mark.req("FR-1.3")
def test_identical_documents_score_one():
    idf = build_idf(DOCS)
    v = vectorize(DOCS[0], idf)
    assert cosine(v, v) == pytest.approx(1.0)


@pytest.mark.req("FR-1.3")
def test_disjoint_documents_score_zero():
    idf = build_idf(DOCS)
    assert cosine(vectorize(DOCS[0], idf), vectorize(DOCS[2], idf)) == 0.0


@pytest.mark.req("FR-1.3")
def test_empty_document_is_zero_never_nan():
    idf = build_idf(DOCS)
    empty = vectorize([], idf)
    assert empty == {}
    assert cosine(empty, vectorize(DOCS[0], idf)) == 0.0
    assert cosine(empty, empty) == 0.0
    assert vectorize(["unknown"], idf) == {}


@pytest.mark.req("FR-1.3")
def test_scores_stay_between_zero_and_one():
    idf = build_idf(DOCS)
    vecs = [vectorize(d, idf) for d in DOCS]
    for a in vecs:
        for b in vecs:
            assert 0.0 <= cosine(a, b) <= 1.0


@pytest.mark.req("FR-1.3")
def test_matches_scikit_learn_oracle():
    """Our cosine matrix equals scikit-learn's TfidfVectorizer within 1e-9."""
    sklearn_text = pytest.importorskip("sklearn.feature_extraction.text")
    vectorizer = sklearn_text.TfidfVectorizer(
        analyzer=lambda doc: doc, smooth_idf=True, sublinear_tf=False, norm="l2"
    )
    matrix = vectorizer.fit_transform(DOCS)
    expected = (matrix @ matrix.T).toarray()

    idf = build_idf(DOCS)
    vecs = [vectorize(d, idf) for d in DOCS]
    for i, a in enumerate(vecs):
        for j, b in enumerate(vecs):
            assert cosine(a, b) == pytest.approx(expected[i][j], abs=1e-9)