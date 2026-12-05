from app.services.criterion_evaluator import CriterionEvaluation


def explain_evaluation(evaluation: CriterionEvaluation) -> str:
    if evaluation.status == "NEEDS_REVIEW":
        return (
            f"{evaluation.review_reason} A human clinical reviewer must assess "
            "the criterion before it can be used in research matching."
        )
    if evaluation.status == "UNKNOWN":
        return (
            f"{evaluation.review_reason} The criterion is not treated as failed "
            "because the required synthetic patient information is unavailable."
        )

    subject = "The synthetic patient record"
    if evaluation.patient_value is not None:
        value = str(evaluation.patient_value)
        if evaluation.patient_unit:
            value = f"{value} {evaluation.patient_unit}"
        subject = f"The synthetic patient record has a value of {value}"

    threshold = (
        f" The criterion threshold or condition is "
        f"{evaluation.criterion_threshold}."
        if evaluation.criterion_threshold
        else ""
    )
    if evaluation.status == "MET" and evaluation.criterion_type == "EXCLUSION":
        return (
            f"{subject}.{threshold} The recorded information does not match the "
            "stated exclusion condition."
        )
    if evaluation.status == "NOT_MET" and evaluation.criterion_type == "EXCLUSION":
        return (
            f"{subject}.{threshold} The recorded information matches the stated "
            "exclusion condition, so the exclusion criterion is not satisfied."
        )
    if evaluation.status == "MET":
        return f"{subject}.{threshold} The condition is satisfied by this record."
    return (
        f"{subject}.{threshold} The condition is not satisfied by this record."
    )


def overall_reason(
    classification: str,
    *,
    met_count: int,
    not_met_count: int,
    unknown_count: int,
    needs_review_count: int,
) -> str:
    del met_count
    if classification == "NOT_MATCHED":
        return (
            f"{not_met_count} evaluated criterion or criteria were not satisfied. "
            f"{unknown_count} could not be assessed because information was "
            f"unavailable, and {needs_review_count} require human clinical review. "
            "This is a research-support result, not a final eligibility decision."
        )
    if classification == "NEEDS_REVIEW":
        return (
            f"{unknown_count} criterion or criteria could not be assessed because "
            f"information was unavailable, and {needs_review_count} require human "
            "clinical review. No evaluated criterion was identified as not met. "
            "This is not a final eligibility decision."
        )
    return (
        "All available criteria were evaluated by supported deterministic rules "
        "without a detected mismatch. This potential match is not a final clinical "
        "eligibility decision."
    )
