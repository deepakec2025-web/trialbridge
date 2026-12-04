from app.services.text_cleaning_service import clean_eligibility_text


def test_cleans_escaped_greater_than_operator():
    assert clean_eligibility_text(r"Age \> 18") == "Age > 18"


def test_cleans_escaped_less_than_operator():
    assert clean_eligibility_text(r"Hemoglobin \< 12") == "Hemoglobin < 12"


def test_cleans_escaped_equals_operator():
    assert clean_eligibility_text(r"Score \= 4") == "Score = 4"


def test_preserves_normal_comparison_operators():
    text = "Age >= 18 and score < 5"
    assert clean_eligibility_text(text) == text


def test_preserves_empty_eligibility_text():
    assert clean_eligibility_text("") == ""
    assert clean_eligibility_text(None) is None


def test_preserves_unrelated_backslashes():
    assert clean_eligibility_text(r"Path C:\trial\criteria") == r"Path C:\trial\criteria"


def test_preserves_multi_line_text():
    text = "Inclusion Criteria:\n\n* Age \\>= 18\n\nExclusion Criteria:\n* Pregnant"
    assert clean_eligibility_text(text) == (
        "Inclusion Criteria:\n\n* Age >= 18\n\nExclusion Criteria:\n* Pregnant"
    )
