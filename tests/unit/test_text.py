import pytest

from ytintel.domain.text import description_tokens, keywords, tag_tokens, tokenize


@pytest.mark.req("FR-1.7")
def test_urls_emails_hashtags_stripped():
    assert tokenize("learn python https://example.com/page?x=1 #math") == ["learn", "python"]
    assert tokenize("contact bob@example.com python") == ["contact", "python"]


@pytest.mark.req("FR-1.7")
def test_stopwords_and_boilerplate_dropped():
    assert tokenize("Subscribe to the channel") == []
    assert tokenize("Don\u2019t panic") == ["panic"]


@pytest.mark.req("FR-1.7")
def test_nfkc_and_lowercase():
    assert tokenize("\uff2c\uff29\uff2e\uff25\uff21\uff32 Algebra") == ["linear", "algebra"]


@pytest.mark.req("FR-1.7")
def test_numbers_short_tokens_and_years():
    assert tokenize("python 2024 123 1850 a x") == ["python", "2024"]
    assert tokenize("python3") == ["python3"]


@pytest.mark.req("FR-1.7")
def test_empty_text():
    assert tokenize("") == []


@pytest.mark.req("FR-1.7")
def test_description_limited_to_1000_chars():
    desc = ("filler " * 200) + "needle"
    tokens = description_tokens(desc)
    assert "filler" in tokens and "needle" not in tokens


@pytest.mark.req("FR-1.7")
def test_tag_bigrams():
    assert tag_tokens(["linear algebra", "python"]) == [
        "linear",
        "algebra",
        "linear_algebra",
        "python",
    ]
    assert tag_tokens([]) == []


@pytest.mark.req("FR-1.3")
def test_keywords_ranked_with_alphabetical_ties():
    idf = {"alpha": 1.0, "beta": 1.0, "zeta": 1.0}
    assert keywords(["zeta", "alpha", "alpha", "beta"], idf, 2) == ["alpha", "beta"]
    assert keywords(["alpha"], idf, 0) == []
