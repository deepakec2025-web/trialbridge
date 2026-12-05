# Site Readiness Assessment

## Data sources and provenance

Site profiles are separate from Module 1 trial records and must use one of
`PUBLIC_SOURCE`, `SYNTHETIC_CONFIGURED`, or `MANUALLY_REVIEWED`. A public
ClinicalTrials.gov location can be copied as an immutable `source_snapshot`;
personal contact data is neither requested nor stored.

Capability values are `AVAILABLE`, `NOT_AVAILABLE`, or `UNKNOWN`. TrialBridge
does not convert the presence of a public facility into operational readiness.

## Dimensions

Assessments report independent information availability for:

- staffing;
- laboratory capability;
- equipment;
- regulatory documentation;
- ethics approval;
- participant access;
- imaging; and
- source recruitment status.

Unknown values are not negatives. Overall information completeness is the
number of fully available dimensions divided by all dimensions, multiplied by
100.

## Statuses

- `INFORMATION_COMPLETE`: all dimensions are known.
- `INFORMATION_PARTIAL`: some dimensions are known.
- `INFORMATION_INSUFFICIENT`: no dimensions are known.
- `MANUAL_REVIEW_REQUIRED`: at least 50% is known while gaps remain.

These labels describe information only. They do not mean a site is clinically
ready, approved, or authorized to recruit.

## Comparison and history

Comparisons show the latest version of each site label, its available and
missing dimensions, source recruitment status, configured capabilities, and
latest assessment. Profile updates append a new version and retain prior
versions and assessments.
