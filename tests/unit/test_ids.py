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
    ],
)
def test_fr_2_6_bad_channel_refs_rejected(text):
    with pytest.raises(InvalidReference):
        parse_channel_ref(text)
