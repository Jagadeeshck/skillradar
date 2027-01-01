# Resume tools
Phase 4 adds an ATS readiness check, spelling and grammar checks, guarded rewrite suggestions, CV versions with DOCX and PDF downloads, and tailored cover letters and recruiter emails. All of it runs locally with rules. A model is optional.
## ATS readiness check
`POST /resume/ats-check` (multipart: optional `file`, optional `job_id` or `target_role`, `variant`). The check always uses the caller's latest resume. A file is read in memory for the check only and is never stored. `job_id` wins over `target_role`.
The score is SkillRadar's own heuristic. It is not the result of any real applicant tracking system, and the response says so.
| Check | Weight |
|---|---|
| Text can be read from the file | 10 |
| File type | 5 |
| Formatting that parsers struggle with | 10 |
| Standard section headings | 10 |
| Contact details | 8 |
| Dates in work history | 7 |
| Keywords from the target | 25 |
| Quantified achievements | 10 |
| Length | 5 |
| Spelling and grammar | 10 |
A check that cannot be assessed is dropped and the others are renormalised. File checks need an uploaded file. Keyword coverage needs a target job or role. The response lists the checks that were not assessed.
A per-check credit of 0.9 or more is `pass`, 0.5 or more is `warn`, and below that is `fail`. The overall score is `good` at 80 or more, `needs_work` from 60 to 79, and `at_risk` below 60. Keywords are only suggested for skills the resume already shows. The response warns against claiming skills you do not have.

## Resume score and ATS score

`GET /resumes/{id}/scores` returns two 0 to 100 integers for one of your resumes, each with a band, its checks and a fix for every check that is not a pass. `GET /resumes` embeds `{resume_score, ats_score, bands}` for each item, and the profile overview carries the same `ats_score` and `resume_score` for your primary resume. Every response says: "Estimate from SkillRadar's own rule-based checks. It is not a score from a real ATS vendor." No model is needed. Fixes are fixed rule texts such as "Add a number to 3 bullets", and no fix adds a fact about you.

The ATS score runs the same `run_ats_check` rules as `POST /resume/ats-check`, without a target. The resume score weights are in `services/api/app/services/resume_scoring.py` (`WEIGHTS`) and total 100:

| Check | Weight | Source |
| --- | --- | --- |
| Sections present (profile, experience, achievements, education, skills, target roles) | 15 | completeness |
| Contact information | 10 | ATS contact rule |
| Quantified achievements | 20 | share of bullets with a number, full credit at 40% |
| Skills for your target role | 20 | skills open jobs of your target role families ask for |
| Keywords from your chosen jobs | 15 | saved or tracked jobs, else the agent shortlist |
| Length | 5 | ATS length rule |
| Date consistency | 5 | ATS date rule |
| Readable by software | 10 | file type, text extraction and layout risks from the upload |

File checks use booleans and counts stored at upload (`file_checks`). A resume without them reports the file checks as not assessed ("upload the file again"), and the weights of the remaining checks are renormalised, so a missing file never counts as a failure. The same applies to keyword coverage when you have no saved, tracked or shortlisted jobs, and to skills coverage when no target family has open jobs with skills.

The two scores are our own estimate and never come from a real applicant tracking system, and the response says so. File checks come from facts saved at upload (file type, page count, tables, columns, images, text boxes, header or footer text, unusual fonts). The file itself is not kept. Delete removes the resume text, parsed fields and every CV version made from it. Replace swaps the file, re-parses the text and drops the versions made from the old file.
### How scores stay fast

`GET /resumes` once hung for minutes. Cause: the spelling check computed a correction for every unknown word (names, jargon), and pyspellchecker takes 2 to 8 seconds per such word. A one-page CV took about 112 seconds, and the list repeated that for every resume while its request thread held a database transaction. Now:

- Scoring never asks for spelling suggestions (`check_text(..., suggest=False)`), because the score only counts issues. The spelling endpoints still return suggestions, but at most 15 per call and for at most 1.5 seconds, after which issues come back without suggestions.
- The text-only part of scoring (structure, spelling, ATS rules) is cached in memory under a hash of the resume text, the stored file facts and the skills catalogue size, at most 64 entries. Editing or replacing the file changes the text, so the key changes and nothing needs invalidating. Upload and replace fill the cache before they respond. `services/api/app/services/resume_scoring.py` has `analyse_text`, `analyse_many` and `warm`.
- The parts that depend on you (agent preferences, saved or shortlisted jobs, role keywords) are loaded once per request, not once per resume. The skills catalogue is loaded once and refreshed every 5 minutes. Role keywords are read as plain columns, not as job entities.
- The list releases its database transaction before the CPU-bound work and stops scoring after 2 seconds. A resume that did not fit gets `scores: null` and is scored on the next call, because finished work stays cached. After an API restart the first list can take a few seconds for several long CVs; later lists are cache hits (about 0.15 to 0.3 seconds for 10 three-page CVs on a laptop).
- The web client gives up on a GET after 20 seconds, and the Profile page shows an error with a Retry button for the resume list, career roles and score cards.

## Spelling and grammar
`POST /resume/spellcheck` with `variant` `en-GB` (default) or `en-US`. `GET /resume/completeness` reports which CV sections are missing.
- Engine: `pyspellchecker` 0.9.1 (MIT, pure Python, bundled word list, no network, no Java).
- Its word list is US English only. A rule-based variant mapper in `app/services/spellcheck.py` and `app/data/uk_us_variants.json` (`-our/-or`, `-ise/-ize`, `-isation/-ization`, `-re/-er`, `-yse/-yze`, doubled `l`, plus an exception table) accepts the chosen variant and reports the other as a `variant` issue, not a misspelling.
- Whitelist: skill names and aliases from the taxonomy, `Skill` table names, and `app/data/tech_terms.txt`.
- Skipped tokens: emails, URLs, tokens with digits or `/ + # . _`, ALL-CAPS words, camelCase and capitalised mid-sentence words (treated as proper nouns).
- Grammar rules: repeated word, a/an, first-person pronouns in a CV, double spaces, sentence without a capital, inconsistent bullet tense per role (past for ended roles, present for the current one), and "responsible for" passivity.
Limits: there is no grammar model. Proper nouns that are not capitalised mid-sentence, unusual surnames and new product names can be flagged. Check each issue before you change your CV.
## UK conventions
The generated CV follows UK practice: A4, single column, no photo, no date of birth, no full home address, no "references available". Dates read `Mar 2021 – Present`. The default variant is `en-GB`.
## Rewrite suggestions
`POST /resume-documents/{id}/suggestions` returns suggestions for single bullets and the summary. They are deterministic transforms of your own text: "Responsible for managing X" becomes "Managed X", first-person and filler words are dropped, spelling and tense are normalised, and job-relevant skills you already list move to the front. Missing numbers appear as a tip ("add a number if you have one"), never as invented text. `accept` applies a suggestion and `reject` discards it. A suggestion marked `blocked` cannot be accepted.
If a local or cloud model is configured it may propose wording for single items. The result is used only if it passes the guardrail. Otherwise the rule result is used.
## No-invention guardrail
`app/services/guardrail.py` builds source facts from your approved CV content: employers, titles, institutions, degrees, dates, skills, numerals and vocabulary. Generated text is checked for:
- taxonomy skills and tech terms not in the source,
- capitalised mid-sentence tokens not in the source (employer-like names),
- years, month-years, percentages, currency amounts and numbers not in the source,
- degree words (BSc, MSc, PhD, MBA, Bachelor, Master),
- job-title phrases not in your titles,
- qualification claims ("certified", "chartered", "licensed", "accredited", "fluent in X") not in the source.
Cover letters and emails also allow the target job's title and company name. A violation blocks a rewrite suggestion. For a letter or email it makes the service fall back to the rules template. Text you type yourself is flagged (`flags[]`), not blocked.
## CV versions and downloads
One template, `ats-classic`: A4, Liberation Sans 10.5 pt, name 18 pt bold, section headings 11 pt bold uppercase, 2 cm margins. Sections: contact line, Personal profile, Key skills, Work experience, Education, Certifications, Projects. No tables, text boxes, images, headers or footers. DOCX uses real Heading and List Bullet styles. The PDF is single-flow text with Liberation Sans embedded, so European names render and extract. Tests re-check the generated files with our own ATS inspector.
Endpoints under `/resume-documents`: create from the parsed resume (`/from-profile`), list, read, edit, delete, suggestions, accept, reject, `tailor` (a version for one job) and `download?format=docx|pdf`. Downloads are rendered on demand and streamed with a server-made filename slug, `X-Content-Type-Options: nosniff` and `Cache-Control: no-store`. They are not stored.
## Cover letters and recruiter emails
`POST /applications/{id}/documents/{cover_letter|recruiter_email}/generate`. A letter starts from a template filled from your CV and the job. With `use_ai` and a configured model, the model may draft the text. The draft must pass the guardrail or the template is used. The cover letter template also names your most recent employer and title and quotes one verbatim bullet from that role (cut at 200 characters, preferring a bullet that names a skill the job asks for). Nothing is added that is not in your CV. Cover letters download as DOCX or PDF. Recruiter emails are plain text, and the clients open them with `mailto:` in your own mail app. SkillRadar sends no email.
## Privacy
Resumes are personal data. Logs, APM span attributes and embeddings never contain resume text, bullets, names, emails or phone numbers. They carry hashed ids, counts and error class names. Before any cloud fallback call the text is redacted and your own name tokens are removed. Letters use a `{{NAME}}` placeholder that is filled locally. Use synthetic CVs in development.
## Versions
`pyspellchecker==0.9.1` (MIT), `fpdf2==2.9.0` (LGPL-3.0-only), `python-docx==1.2.0` (MIT), Liberation Sans 2.1.5 (SIL OFL 1.1, bundled in `services/api/app/assets/fonts`).
