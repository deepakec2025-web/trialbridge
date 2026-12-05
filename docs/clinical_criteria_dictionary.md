# Clinical Criteria Dictionary

The deterministic dictionary recognizes selected unambiguous wording. A match
is an extraction aid, not a validated clinical determination.

## Categories

| Category | Examples |
| --- | --- |
| `AGE` | age, years or older, years or younger |
| `DIAGNOSIS` | diagnosis, Type 2 Diabetes Mellitus, T2DM |
| `DISEASE_SEVERITY` | mild, moderate, severe, disease stage |
| `LABORATORY` | HbA1c, hemoglobin, platelets, neutrophils, bilirubin |
| `MEDICATION` | medication, drug, therapy, concomitant |
| `TREATMENT_HISTORY` | prior treatment, treatment failure, washout |
| `MEDICAL_HISTORY` | medical history, history of |
| `COMORBIDITY` | comorbidity, comorbidities, coexisting |
| `PREGNANCY` | pregnancy, pregnant, childbearing potential |
| `BREASTFEEDING` | breastfeeding, lactating |
| `BODY_MEASUREMENTS` | BMI, body mass index, body weight, height |
| `ORGAN_FUNCTION` | renal function, kidney impairment, hepatic function, eGFR |
| `PROCEDURE` | surgery, procedure, operation |
| `LIFESTYLE` | smoking, alcohol, substance use |
| `DEMOGRAPHIC` | sex, gender, race, ethnicity |
| `OTHER` | recognized section text with no supported concept |
| `UNKNOWN` | unclear section or conflicting/ambiguous categories |

## Safe concept aliases

| Source wording | Normalized concept |
| --- | --- |
| T2DM, Type II diabetes, Type 2 diabetes | Type 2 Diabetes Mellitus |
| BMI, body mass index | Body Mass Index |
| HbA1c | Glycated Hemoglobin |
| eGFR | Estimated Glomerular Filtration Rate |
| creatinine clearance | Creatinine Clearance |
| pregnant/pregnancy | Pregnancy |
| breastfeeding/lactating | Breastfeeding |

Original wording is always retained. Unknown synonyms, terms with multiple
meanings, multiple diseases, and overlapping categories are not silently
expanded. These cases receive `NEEDS_REVIEW`.
