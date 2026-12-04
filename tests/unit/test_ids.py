import pytest

from ytintel.domain.ids import InvalidReference, parse_channel_ref, parse_video_ref

VID = "abcdefghijk"  # 11 chars
CH = "UC" + "x" * 22  # channel IDs are UC + 22 chars


@pytest.mark.req("FR-1.1")
@pytest.mark.parametrize(
    "text",
    [
        VID,
        f"https://www.youtube.com/watch?v={VID}",
        f"https://www.youtube.com/watch?v={VID}&t=42s",  # extra params (AC-2)
        f"https://m.youtube.com/watch?v={VID}",
        f"https://youtu.be/{VID}",
        f"https://youtu.be/{VID}?si=abc&t=10",
        f"https://www.youtube.com/shorts/{VID}",
        f"  {VID}  ",  # whitespace
        f"youtube.com/watch?v={VID}",  # no scheme (#129)
        f"www.youtube.com/watch?v={VID}&t=42s",
        f"YouTube.com/watch?v={VID}",  # host case
        f"youtu.be/{VID}?si=abc",
        f"https://www.youtube.com/live/{VID}",  # live link (#129)
        f"https://www.youtube.com/live/{VID}?feature=share",
        f"m.youtube.com/live/{VID}",
        f"music.youtube.com/watch?v={VID}",
    ],
)
def test_fr_1_1_ac1_all_forms_give_same_id(text):
    assert parse_video_ref(text) == VID


@pytest.mark.req("FR-1.6", "SEC-2")
@pytest.mark.parametrize(
    "text",
    [
        "abc",
        "",
        "abcdefghij",
        "abcdefghijkl",  # empty, 10 and 12 chars
        "javascript:alert(1)",
        f"https://evil.com/watch?v={VID}",  # wrong host
        f"https://youtube.com.evil.com/watch?v={VID}",  # lookalike host
        "https://www.youtube.com/watch",  # no v=
        f"https://www.youtube.com/watch?v={VID}xx",  # ID too long,
        "http://[::1",
        "https://[www.youtube.com/watch",
        f"youtube.com.evil.com/watch?v={VID}",  # lookalike host without a scheme
        f"evil.com/youtu.be/{VID}",
        f"ftp://youtube.com/watch?v={VID}",
        "youtube.com/live",  # live link with no ID
        f"youtube.com/playlist?list={VID}",
    ],
)
def test_fr_1_6_ac1_bad_video_refs_rejected(text):
    with pytest.raises(InvalidReference):
        parse_video_ref(text)


@pytest.mark.req("FR-2.1")
@pytest.mark.parametrize(
    "text, kind, value",
    [
        (CH, "id", CH),
        (f"https://www.youtube.com/channel/{CH}", "id", CH),
        (f"https://www.youtube.com/channel/{CH}/videos", "id", CH),  # trailing path (AC-2)
        ("@fixturehandle", "handle", "fixturehandle"),
        ("https://www.youtube.com/@fixturehandle", "handle", "fixturehandle"),
        ("https://www.youtube.com/@fixturehandle/videos", "handle", "fixturehandle"),
        ("https://www.youtube.com/user/fixtureuser", "username", "fixtureuser"),
        ("youtube.com/@fixturehandle", "handle", "fixturehandle"),  # no scheme (#129)
        (f"www.youtube.com/channel/{CH}", "id", CH),
        ("m.youtube.com/@fixturehandle/videos", "handle", "fixturehandle"),
        ("@モバイル研究", "handle", "モバイル研究"),  # non-Latin handles (#129)
        ("@คอมพิวเตอร์", "handle", "คอมพิวเตอร์"),  # Thai: has combining marks
        ("@हिन्दीशिक्षा", "handle", "हिन्दीशिक्षा"),  # Devanagari: has combining marks
        ("@Müller.lernt", "handle", "Müller.lernt"),
        ("@Mu\u0308ller.lernt", "handle", "Müller.lernt"),  # decomposed ü is normalised
        ("https://www.youtube.com/@%E3%83%A2%E3%83%90%E3%82%A4%E3%83%AB", "handle", "モバイル"),
    ],
)
def test_fr_2_1_channel_forms(text, kind, value):
    ref = parse_channel_ref(text)
    assert (ref.kind, ref.value) == (kind, value)


@pytest.mark.req("FR-2.6", "SEC-2")
@pytest.mark.parametrize(
    "text",
    [
        "???",
        "",
        "@",
        "@ab",  # handle is 3-30 chars
        "https://www.youtube.com/c/somename",  # /c/ can't be resolved by the API
        "UC123",  # too short
        f"https://evil.com/channel/{CH}",
        "http://[::1/@x",
        "youtube.com.evil.com/@fixturehandle",  # lookalike host without a scheme
        "evil.com/@fixturehandle",
        "@モ",  # too short, counted in characters
        "@" + "あ" * 31,  # too long, counted in characters
        "@" + "a" * 31,
        "@has space",
        "@fixture\u200bhandle",  # zero-width space
        "@fixture\u202ehandle",  # right-to-left override
        "@fixture\x00handle",
        "@fixture/handle",
        "@fixture%00handle",
        "https://www.youtube.com/@fixture%00handle",
        "@fixture😀handle",  # emoji is a symbol, not a letter
    ],
)
def test_fr_2_6_bad_channel_refs_rejected(text):
    with pytest.raises(InvalidReference):
        parse_channel_ref(text)


@pytest.mark.req("FR-2.1", "SEC-2")
def test_a_handle_of_30_characters_is_accepted_and_one_more_is_not():
    assert parse_channel_ref("@" + "あ" * 30).value == "あ" * 30
    with pytest.raises(InvalidReference):
        parse_channel_ref("@" + "あ" * 31)
