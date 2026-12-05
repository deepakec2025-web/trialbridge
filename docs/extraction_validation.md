# Extraction Validation

Validation uses fictional protocol text in
`data/validation_cases/eligibility_cases.json`. It does not contain patient data
and never calls ClinicalTrials.gov.

The fixture set covers:

1. A simple age inclusion.
2. A diagnosis requirement.
3. An HbA1c numerical range.
4. A creatinine-clearance threshold.
5. A BMI threshold.
6. Pregnancy exclusion.
7. Breastfeeding exclusion.
8. Multiple inclusion criteria.
9. Multiple exclusion criteria.
10. An `AND` condition.
11. An `OR` condition.
12. A nested logical condition.
13. Missing headings.
14. Ambiguous renal wording.
15. A missing laboratory unit.
16. Unsupported clinical terminology.
17. Empty eligibility text.
18. Unusual formatting.
19. Duplicate-looking criteria.
20. A washout-period criterion.

Tests also verify whitespace normalization, original-text preservation, list
splitting, safe synonym mapping, operator/unit extraction, review decisions,
database relationships, version history, API validation and safe failure
responses.

Run all validation:

```bash
PYTHONPATH=backend .venv/bin/pytest -q backend/tests
PYTHONPATH=backend .venv/bin/python -m compileall -q backend/app backend/tests
git diff --check
```

Passing these automated checks does not constitute clinical or regulatory
validation. A qualified human must review uncertain output and the underlying
protocol.
