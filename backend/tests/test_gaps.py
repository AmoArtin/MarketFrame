from app.gaps import classify

def test_first():
    assert classify(None, 100) == ("first", None, None)

def test_ok():
    assert classify(100, 101) == ("ok", None, None)

def test_duplicate():
    assert classify(100, 100)[0] == "dup"
    assert classify(100, 90)[0] == "dup"

def test_gap_range():
    assert classify(100, 105) == ("gap", 101, 104)
