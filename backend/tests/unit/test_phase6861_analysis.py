from evaluation.future_agi.phase6861_analysis import critical_match, distance, normalize


def test_unicode_and_numbers():
    assert normalize("Length: twelve metres!") == normalize("length १२ metres")
    assert normalize("one point five") == normalize("१.५")
    assert normalize("ଲମ୍ବ ବାର") == normalize("ଲମ୍ବ 12")
    assert normalize("लंबाई बारह।") == normalize("लंबाई १२")
    assert distance(normalize("Synthetic length बारह"), normalize("synthetic length 12")) == 0


def test_critical_false_positives():
    assert critical_match("length 12 metres", 12)
    for text in ("112 metres", "12.5 metres", "12 or 13 metres", "not 12 metres",
                 "12 and 13 metres", "twelve hundred", "-12 metres", "no measurement"):
        assert not critical_match(text, 12)
    assert critical_match("12", None) is None
