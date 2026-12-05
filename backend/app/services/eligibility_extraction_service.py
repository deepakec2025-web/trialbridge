from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Literal, Protocol

from app.services.text_cleaning_service import clean_eligibility_text


CriterionType = Literal["INCLUSION", "EXCLUSION", "UNKNOWN"]
EXTRACTION_METHOD = "DETERMINISTIC_RULES"
EXTRACTION_VERSION = 1

_INCLUSION_HEADING = re.compile(
    r"^(?:#{1,6}\s*)?(inclusion\s+criteria|eligible\s+participants)"
    r"\s*:?\s*(.*)$",
    re.IGNORECASE,
)
_EXCLUSION_HEADING = re.compile(
    r"^(?:#{1,6}\s*)?"
    r"(exclusion\s+criteria|patients\s+are\s+not\s+eligible\s+if)"
    r"\s*:?\s*(.*)$",
    re.IGNORECASE,
)
_LIST_PREFIX = re.compile(
    r"^\s*(?:(?:\d+|[A-Za-z])[\.\)]|[-*•])\s+"
)
_NUMBER = r"[-+]?(?:\d+(?:\.\d+)?|\.\d+)"
_UNIT = (
    r"%|years?|months?|weeks?|days?|kg/m\s*2|kg/m\^2|mL/min|"
    r"mmol/L|mg/dL|g/dL|ng/mL|IU/L|kg|lbs?|cm|mmHg|bpm"
)
_UNIT_PATTERN = re.compile(rf"(?:{_UNIT})", re.IGNORECASE)
_BETWEEN_PATTERN = re.compile(
    rf"\b(?:between|from)\s+({_NUMBER})\s*({_UNIT})?\s*"
    rf"(?:and|to)\s+({_NUMBER})\s*({_UNIT})?",
    re.IGNORECASE,
)
_SYMBOL_PATTERN = re.compile(
    rf"(\>=|\<=|>|<|=)\s*({_NUMBER})\s*({_UNIT})?",
    re.IGNORECASE,
)
_PHRASE_PATTERN = re.compile(
    rf"\b(at least|at most|minimum|maximum|no more than|not less than|"
    rf"greater than or equal to|less than or equal to|greater than|less than|"
    rf"or older|or younger)\b\s*(?:of\s*)?({_NUMBER})?\s*({_UNIT})?",
    re.IGNORECASE,
)
_TRAILING_AGE_PATTERN = re.compile(
    rf"\b({_NUMBER})\s*(years?)\s+(or older|or younger|and older|and younger)\b",
    re.IGNORECASE,
)

_CATEGORY_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("PREGNANCY", ("pregnant", "pregnancy", "childbearing potential")),
    ("BREASTFEEDING", ("breastfeeding", "lactating", "nursing mothers")),
    ("AGE", (" age ", "aged ", "older than", "younger than")),
    ("BODY_MEASUREMENTS", ("body mass index", " bmi ", "body weight", "height")),
    (
        "ORGAN_FUNCTION",
        (
            "renal function",
            "renal impairment",
            "kidney function",
            "kidney impairment",
            "creatinine clearance",
            " egfr ",
            "hepatic function",
            "liver function",
        ),
    ),
    (
        "LABORATORY",
        (
            "hba1c",
            "hemoglobin",
            "haemoglobin",
            "platelet",
            "neutrophil",
            "bilirubin",
            "laboratory",
            "lab value",
        ),
    ),
    (
        "DIAGNOSIS",
        (
            "diagnosis",
            "type 2 diabetes",
            "type ii diabetes",
            "t2dm",
            "disease",
            "disorder",
        ),
    ),
    (
        "TREATMENT_HISTORY",
        (
            "prior treatment",
            "prior medication",
            "previous treatment",
            "previous medication",
            "washout",
            "treatment failure",
        ),
    ),
    ("MEDICATION", ("medication", "drug", "therapy", "concomitant")),
    ("PROCEDURE", ("surgery", "surgical", "procedure", "operation")),
    ("MEDICAL_HISTORY", ("medical history", "history of")),
    ("COMORBIDITY", ("comorbidity", "comorbidities", "coexisting")),
    ("DISEASE_SEVERITY", ("severe", "moderate", "mild", "stage ")),
    ("LIFESTYLE", ("smoker", "smoking", "alcohol", "substance use")),
    ("DEMOGRAPHIC", ("sex", "gender", "race", "ethnicity")),
)

_CONCEPTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(?:t2dm|type ii diabetes|type 2 diabetes(?: mellitus)?)\b", re.I), "Type 2 Diabetes Mellitus"),
    (re.compile(r"\b(?:bmi|body mass index)\b", re.I), "Body Mass Index"),
    (re.compile(r"\bhba1c\b", re.I), "Glycated Hemoglobin"),
    (re.compile(r"\begfr\b", re.I), "Estimated Glomerular Filtration Rate"),
    (re.compile(r"\bcreatinine clearance\b", re.I), "Creatinine Clearance"),
    (re.compile(r"\bpregnan(?:cy|t)\b", re.I), "Pregnancy"),
    (re.compile(r"\b(?:breastfeeding|lactating)\b", re.I), "Breastfeeding"),
)

_COMPLEX_TERMS = re.compile(
    r"\b(if|when|unless|except|washout|interaction|treatment failure|"
    r"previous treatment|prior treatment|disease stage|stage [ivx]+)\b",
    re.IGNORECASE,
)
_AMBIGUOUS_TERMS = re.compile(
    r"\b(adequate|adequately|normal|acceptable|clinically significant|"
    r"controlled|uncontrolled|stable)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ParsedCriterion:
    criterion_type: CriterionType
    category: str
    original_text: str
    normalized_text: str
    extracted_value: float | None
    operator: str | None
    unit: str | None
    lower_bound: float | None
    upper_bound: float | None
    clinical_concept: str | None
    logical_relationship: Literal["AND", "OR", "NOT", "UNKNOWN"]
    confidence: float
    review_status: Literal["AUTO_EXTRACTED", "NEEDS_REVIEW", "REJECTED"]
    review_reason: str | None
    extraction_method: str = EXTRACTION_METHOD
    extraction_version: int = EXTRACTION_VERSION


class EligibilityExtractionProvider(Protocol):
    extraction_method: str

    def extract(self, text: str) -> list[ParsedCriterion]:
        """Extract criteria without modifying the supplied source text."""


class DeterministicEligibilityExtractionProvider:
    extraction_method = EXTRACTION_METHOD

    def extract(self, text: str) -> list[ParsedCriterion]:
        return extract_eligibility_criteria(text)


def normalize_processing_text(text: str) -> str:
    cleaned = clean_eligibility_text(text) or ""
    return " ".join(cleaned.split())


def split_criteria(text: str) -> list[tuple[CriterionType, str]]:
    chunks: list[tuple[CriterionType, str]] = []
    criterion_type: CriterionType = "UNKNOWN"
    for raw_line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw_line.strip()
        if not line:
            continue

        inclusion_match = _INCLUSION_HEADING.match(line)
        exclusion_match = _EXCLUSION_HEADING.match(line)
        if inclusion_match:
            criterion_type = "INCLUSION"
            remainder = inclusion_match.group(2).strip()
            if remainder:
                chunks.extend(_split_line(criterion_type, remainder))
            continue
        if exclusion_match:
            criterion_type = "EXCLUSION"
            remainder = exclusion_match.group(2).strip()
            if remainder:
                chunks.extend(_split_line(criterion_type, remainder))
            continue

        chunks.extend(_split_line(criterion_type, raw_line.strip()))
    return chunks


def _split_line(
    criterion_type: CriterionType, line: str
) -> list[tuple[CriterionType, str]]:
    content = _LIST_PREFIX.sub("", line).strip()
    if not content:
        return []
    if ";" not in content or re.search(r"\b(?:and|or)\b", content, re.I):
        return [(criterion_type, content)]
    parts = [part.strip() for part in content.split(";") if part.strip()]
    if len(parts) > 1:
        return [(criterion_type, part) for part in parts]
    return [(criterion_type, content)]


def _logical_relationship(text: str) -> Literal["AND", "OR", "NOT", "UNKNOWN"]:
    logical_text = _logical_text(text)
    has_and = bool(re.search(r"\band\b", logical_text, re.I))
    has_or = bool(re.search(r"\bor\b", logical_text, re.I))
    has_not = bool(re.search(r"\b(?:not|without|no)\b", logical_text, re.I))
    if has_and and has_or:
        return "UNKNOWN"
    if has_and:
        return "AND"
    if has_or:
        return "OR"
    if has_not:
        return "NOT"
    return "UNKNOWN"


def _logical_text(text: str) -> str:
    logical_text = _BETWEEN_PATTERN.sub("", text)
    logical_text = _TRAILING_AGE_PATTERN.sub("", logical_text)
    return _PHRASE_PATTERN.sub("", logical_text)


def _classify_category(text: str) -> str:
    padded = f" {text.lower()} "
    matches = [
        category
        for category, keywords in _CATEGORY_KEYWORDS
        if any(keyword in padded for keyword in keywords)
    ]
    if (
        _TRAILING_AGE_PATTERN.search(text)
        or re.search(r"\bage\b", text, re.I)
    ):
        matches.append("AGE")
    matches = list(set(matches))
    if "ORGAN_FUNCTION" in matches and "DISEASE_SEVERITY" in matches:
        matches.remove("DISEASE_SEVERITY")
    if "TREATMENT_HISTORY" in matches and "MEDICATION" in matches:
        matches.remove("MEDICATION")
    if not matches:
        return "OTHER"
    if len(set(matches)) > 1:
        return "UNKNOWN"
    return matches[0]


def _clinical_concept(text: str) -> str | None:
    concepts = {
        normalized
        for pattern, normalized in _CONCEPTS
        if pattern.search(text)
    }
    return next(iter(concepts)) if len(concepts) == 1 else None


def _canonical_unit(unit: str | None) -> str | None:
    if not unit:
        return None
    cleaned = re.sub(r"\s+", "", unit)
    aliases = {
        "year": "years",
        "month": "months",
        "week": "weeks",
        "day": "days",
        "kg/m2": "kg/m2",
        "kg/m^2": "kg/m2",
    }
    return aliases.get(cleaned.lower(), cleaned)


def _number_data(text: str) -> tuple[float | None, str | None, str | None, float | None, float | None]:
    between = _BETWEEN_PATTERN.search(text)
    if between:
        unit = between.group(2) or between.group(4)
        return (
            None,
            "BETWEEN",
            _canonical_unit(unit),
            float(between.group(1)),
            float(between.group(3)),
        )

    symbol = _SYMBOL_PATTERN.search(text)
    if symbol:
        return (
            float(symbol.group(2)),
            symbol.group(1).replace("=>", ">=").replace("=<", "<="),
            _canonical_unit(symbol.group(3)),
            None,
            None,
        )

    trailing_age = _TRAILING_AGE_PATTERN.search(text)
    if trailing_age:
        operator = ">=" if "older" in trailing_age.group(3).lower() else "<="
        return (
            float(trailing_age.group(1)),
            operator,
            _canonical_unit(trailing_age.group(2)),
            None,
            None,
        )

    phrase = _PHRASE_PATTERN.search(text)
    if not phrase or phrase.group(2) is None:
        return None, None, None, None, None
    operator_by_phrase = {
        "at least": ">=",
        "minimum": ">=",
        "not less than": ">=",
        "greater than or equal to": ">=",
        "at most": "<=",
        "maximum": "<=",
        "no more than": "<=",
        "less than or equal to": "<=",
        "greater than": ">",
        "less than": "<",
        "or older": ">=",
        "or younger": "<=",
    }
    return (
        float(phrase.group(2)),
        operator_by_phrase[phrase.group(1).lower()],
        _canonical_unit(phrase.group(3)),
        None,
        None,
    )


def extract_criterion(
    criterion_type: CriterionType, original_text: str
) -> ParsedCriterion:
    normalized = normalize_processing_text(original_text)
    category = _classify_category(normalized)
    logical = _logical_relationship(normalized)
    value, operator, unit, lower_bound, upper_bound = _number_data(normalized)
    concept = _clinical_concept(normalized)
    reasons: list[str] = []

    if criterion_type == "UNKNOWN":
        reasons.append("Inclusion or exclusion section is not clearly identified.")
        category = "UNKNOWN"
    if category == "OTHER":
        reasons.append("The clinical concept is not supported by the current dictionary.")
    elif category == "UNKNOWN":
        reasons.append("The criterion contains multiple or ambiguous clinical categories.")
    if _AMBIGUOUS_TERMS.search(normalized):
        reasons.append("Ambiguous clinical wording requires human interpretation.")
    if _COMPLEX_TERMS.search(normalized):
        reasons.append("Complex or time-dependent logic is not fully interpreted.")
    if (value is not None or lower_bound is not None) and unit is None:
        reasons.append("A numerical threshold is present without a recognized unit.")
    threshold_count = len(_SYMBOL_PATTERN.findall(normalized)) + len(
        _BETWEEN_PATTERN.findall(normalized)
    )
    if threshold_count > 1:
        reasons.append("Multiple numerical thresholds require human review.")
    if logical == "UNKNOWN" and re.search(
        r"\b(?:and|or)\b", _logical_text(normalized), re.I
    ):
        reasons.append("The nested logical relationship is ambiguous.")
    if logical in {"AND", "OR"}:
        reasons.append("Combined logical conditions require confirmation of their relationship.")
    if re.search(r"\b(?:at least|at most|between|minimum|maximum|[<>]=?)\b", normalized, re.I) and value is None and lower_bound is None:
        reasons.append("A numerical operator could not be extracted reliably.")

    if reasons:
        review_status: Literal["AUTO_EXTRACTED", "NEEDS_REVIEW"] = "NEEDS_REVIEW"
        confidence = 0.30
        if category in {"AGE", "LABORATORY", "ORGAN_FUNCTION", "BODY_MEASUREMENTS"} and (
            value is not None or lower_bound is not None
        ):
            confidence = 0.45
    else:
        review_status = "AUTO_EXTRACTED"
        confidence = 0.95 if category == "AGE" and value is not None else 0.90

    return ParsedCriterion(
        criterion_type=criterion_type,
        category=category,
        original_text=original_text,
        normalized_text=normalized,
        extracted_value=value,
        operator=operator,
        unit=unit,
        lower_bound=lower_bound,
        upper_bound=upper_bound,
        clinical_concept=concept,
        logical_relationship=logical,
        confidence=confidence,
        review_status=review_status,
        review_reason=" ".join(reasons) if reasons else None,
    )


def extract_eligibility_criteria(text: str) -> list[ParsedCriterion]:
    if not text or not text.strip():
        raise ValueError("Eligibility text is empty.")
    parsed = [
        extract_criterion(criterion_type, original_text)
        for criterion_type, original_text in split_criteria(text)
    ]
    duplicate_counts = Counter(item.normalized_text.casefold() for item in parsed)
    if any(count > 1 for count in duplicate_counts.values()):
        parsed = [
            ParsedCriterion(
                **{
                    **item.__dict__,
                    "confidence": min(item.confidence, 0.40),
                    "review_status": "NEEDS_REVIEW",
                    "review_reason": " ".join(
                        filter(
                            None,
                            [
                                item.review_reason,
                                "Duplicate-looking criterion requires review to preserve intent.",
                            ],
                        )
                    ),
                }
            )
            if duplicate_counts[item.normalized_text.casefold()] > 1
            else item
            for item in parsed
        ]
    return parsed
