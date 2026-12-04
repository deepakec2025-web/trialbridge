import re


_ESCAPED_COMPARISON = re.compile(r"\\(?=[<>=])")


def clean_eligibility_text(text: str | None) -> str | None:
    if text is None or text == "":
        return text
    return _ESCAPED_COMPARISON.sub("", text)
