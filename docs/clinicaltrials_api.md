# ClinicalTrials.gov API v2 integration

TrialBridge uses the official ClinicalTrials.gov API v2 study endpoint:

`https://clinicaltrials.gov/api/v2/studies`

Official documentation: https://clinicaltrials.gov/data-api/api  
Official OpenAPI specification: https://clinicaltrials.gov/api/oas/v2

## Search

`GET /studies` is used for searches. TrialBridge maps:

- `condition` to `query.cond`
- `intervention` to `query.intr`
- `page_size` to `pageSize`
- `page_token` to `pageToken`
- `format=json`

The page size is always sent explicitly from `CLINICALTRIALS_PAGE_SIZE` (or the
request override). A next page is considered available only when the response
contains `nextPageToken`; TrialBridge returns that token unchanged.

## Projected fields

The request sends `fields` using official Study Field names. The projection
includes:

`NCTId`, `BriefTitle`, `OfficialTitle`, `BriefSummary`, `StudyType`, `Phase`,
design fields, `OverallStatus`, `StartDate`, `CompletionDate`,
`LastUpdatePostDate`, `EligibilityCriteria`, `Condition`, intervention fields,
location fields, and sponsor/collaborator fields.

`LastUpdatePostDate` is the official posted date of the study's latest update.
It is distinct from the start date, completion date, status verification date,
and the time at which TrialBridge retrieves the record.

For NCT retrieval, TrialBridge calls:

`GET /studies/{NCT ID}`

with the same projection. Missing fields are represented as `null` or an empty
collection; the original projected JSON study remains available as
`raw_api_response`.
