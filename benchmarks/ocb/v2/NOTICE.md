# OCB v2 data provenance

The assessment contains factual observations, independently assigned labels, short
locators and fictional applicant profiles. No applicant is identified. The
software licence does not grant blanket rights over third-party material.

## TaiwanJobs

Data source: 勞動部勞動力發展署, [台灣就業通網站職缺清單, dataset 44062](https://data.gov.tw/dataset/44062).
臺灣政府資料開放授權條款第 1 版 · [Open Government Data License, version 1.0](https://data.gov.tw/licenses).
The original provider and publication date appear in the dataset catalogue.
This adaptation retains selected numeric identifiers, education, experience,
occupation codes and dates, with brief contradictory fragments where needed.
OPin independently added the sample selection, labels and profiles.
The provider does not endorse these inferences.

The [catalogue](https://data.gov.tw/datasets/export/csv) documented the HTTPS
XML endpoint, occupation and postcode queries and a 1,000-row limit.
Its December 30, 2026 download had SHA-256
`3e319247de711c72a04d2dbb1df0753e5293bce9d4cf501a7f659ab8a8440eba`.
The service returned 404 for robots.txt. Fourteen public XML responses were
observed under the documented limit. The [receipt list](receipts.json)
records the queries and original response digests. Row locators are one-based
Data elements, hashed by inclusive XML C14N without comments. Job detail links
use `https://job.taiwanjobs.gov.tw/Internet/jobwanted/JobDetail.aspx?EMPLOYER_ID={employer}&HIRE_ID={hire}`.
The experiment covers open data fields only. Employers may add requirements.

## Other sources

[calls.json](calls.json) and [audit.json](audit.json) identify the programme
owners, official URLs, observed times, page digests and sections used for
independent agent review. UKRI Funding finder, [terms](https://www.ukri.org/about-us/terms-of-use/),
CC BY-NC-SA 4.0 except where otherwise stated. Summarised conditions and dates
are local interpretations. The Simpler.Grants.gov observations are not endorsed
or certified by the US Department of Health and Human Services. Consult each
publisher for full terms. Official HTML and attachments are not redistributed.
