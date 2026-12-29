# Browser extension (SkillRadar Apply Assistant)

The extension fills a job application form with the pack you approved in SkillRadar. You read the form and press Submit yourself. It is a Chrome Manifest V3 extension in `apps/extension`, built with esbuild and TypeScript. It is not published to the Chrome Web Store; you load it unpacked.

## What it does and never does

It does:

- List your approved applications (the packs you approved in the SkillRadar agent queue).
- On the application page you have open, after you click **Fill this page**, type your name, email, phone, city, links, cover letter and your saved screening answers into the matching fields, and attach your tailored CV when the browser allows it.
- Outline each filled field and show a report: filled, needs your input, skipped.
- Tell SkillRadar the application is submitted, only when you press **I submitted this application** and confirm.

It never:

- Clicks, submits or activates anything on the page, including the Submit button. It only sets field values and fires `input` and `change` events. Tests spy on `click`, `submit` and `requestSubmit` and fail if any fires, and a source test fails if those calls appear in `src/`.
- Fills diversity, equal opportunity, disability, veteran, criminal record, security clearance, date of birth, consent, privacy, marketing or signature fields. Mapping files that target them are rejected by the validator.
- Overwrites a field that already has a value.
- Logs in for you, stores a third-party password or cookie, solves a CAPTCHA, or reads other tabs. It runs only on the tab where you clicked.
- Reads your SkillRadar sign-in. It holds a separate, limited token (see Pairing).
- Sends your data anywhere except the SkillRadar API you configured at build time.

SkillRadar has no API submission route to employers. Greenhouse, Lever, Ashby, SmartRecruiters and Workable only document submission endpoints that need an API key issued by the employer (see `docs/skillradar-agent.md`). The extension is the route for supported sites; any other apply URL is opened for you, and without a URL you copy the text.

## Permissions

| Permission | Why |
| --- | --- |
| `activeTab` | Gives temporary access to the tab you clicked in, only after you click the toolbar button. Used to inject the filler into that tab. |
| `scripting` | Injects `content.js` into that one tab (`chrome.scripting.executeScript`). |
| `storage` | Keeps the extension token in `chrome.storage.local`, locked to trusted extension contexts so content scripts cannot read it. |
| Host permission for your API origin only | The background worker calls the SkillRadar API. Default `http://localhost:8000/*`. |

There are no `content_scripts`, no `<all_urls>`, no `externally_connectable` and no `tabs` permission. Supported application hosts are used only to show a hint in the popup and to choose a field mapping. `apps/extension/test/manifest.test.ts` builds the extension and checks the exact permission list.

## Pairing

1. Sign in to SkillRadar as a job seeker and ask for a pairing code (`POST /agent/extension/pairing-codes`; the Agent settings page calls this). The code has 10 characters (Crockford base32), works once and expires after 120 seconds. The server stores only its SHA-256. You can hold at most 5 unused codes.
2. Click the extension icon, paste the code and press **Connect**. The background worker calls `POST /extension/pair` and receives a token that starts with `skx_`. The server stores only its SHA-256 and expires the token after 30 days. Five wrong codes from one IP address in a minute lock pairing for that minute.
3. The token works only on the `/extension/*` routes: list approved packs, read one pack, download its CV, and report "applied" for an approved pack. It cannot approve, dismiss or edit anything, and the web API rejects it. The extension routes reject a normal sign-in token.
4. **Disconnect** first calls `POST /extension/revoke` with the stored token (best effort, 4 second timeout), then removes the token from the browser. The endpoint revokes only the presented token and answers 204; a repeat call or an already revoked token gets 401 like every other `/extension` route, and a JWT cannot call it. The popup says "Disconnected and revoked on the server." when the server confirmed, and otherwise tells you to revoke the token in SkillRadar (`GET /agent/extension/tokens`, `DELETE /agent/extension/tokens/{id}`, which still works). The extension also drops its token on any 401 response.

Only the background worker talks to the API. The content script receives the fields for the current form (profile, answers, cover letter, CV) and never the token.

## Install (load unpacked)

Requires Chrome 160 or later and Node 24 with pnpm.

```bash
pnpm install
# optional, for a non-local API; the origin becomes the one host permission
export SKILLRADAR_API_URL=https://api.example.com
pnpm --filter @skillradar/extension build     # or: make extension-build
```

1. Open `chrome://extensions` and switch on **Developer mode**.
2. Click **Load unpacked** and choose `apps/extension/dist`.
3. Pin the SkillRadar icon. After you rebuild, press the reload icon on the extension card.

`SKILLRADAR_API_URL` is read at build time (default `http://localhost:8000`). It must be an `http` or `https` URL. If you change it, rebuild and reload. `make extension-test` runs the tests.

## Using it

1. Approve a job in the SkillRadar agent queue. Only approved items appear in the extension.
2. Open the employer's application page and click the SkillRadar icon. The popup shows whether the page is a supported site.
3. Choose the application and press **Fill this page**. Review every field, answer the ones in the report, attach the CV if it says "attach_manually", and submit the form yourself.
4. After you submit, press **I submitted this application** and confirm. SkillRadar then marks the application as applied.

## Supported sites

Mappings exist for these ATS families. They were built from the public form structure and tested only on synthetic fixtures in `apps/extension/test/fixtures`. **None of them is verified on a real employer site.** Expect gaps and treat a miss as a mapping to fix, not as proof of a bug in the engine.

| ATS | Hosts | Verified on real sites |
| --- | --- | --- |
| Greenhouse | `boards.greenhouse.io`, `job-boards.greenhouse.io` (and `.eu`) | No |
| Lever | `jobs.lever.co`, `jobs.eu.lever.co` | No |
| Ashby | `jobs.ashbyhq.com` | No |
| SmartRecruiters | `jobs.smartrecruiters.com`, `careers.smartrecruiters.com` | No |
| Workable | `apply.workable.com` | No |
| Workday | `*.myworkdayjobs.com` | No |
| Oracle Recruiting and Taleo | `*.oraclecloud.com`, `*.taleo.net` | No |

On any other page the generic mapping (labels only) is tried. Workday and Oracle use custom dropdowns and multi-step forms; text fields are filled, custom dropdowns are left for you.

## How a field is found

Mappings are data, one JSON file per ATS in `apps/extension/src/mappings/` (`greenhouse.json`, `lever.json`, `ashby.json`, `smartrecruiters.json`, `workable.json`, `workday.json`, `oracle.json`, `generic.json`). Each field lists `key`, `kind`, `selectors`, `autocomplete`, `labels`, `names`, `exclude` and an optional `minScore`. The resolver scores every control on the page: a selector hit scores 1.0, a `name` or `id` match 0.8, an `autocomplete` match 0.8, a label or `aria-label` match 0.7, a placeholder 0.5. The best control at or above `minScore` (default 0.6) wins, an element is used once, and ties go to document order. It looks inside open shadow roots and same-origin iframes and skips hidden, disabled and read-only controls. Selectors are advisory: when a site renames an `id`, the label still matches. When nothing scores high enough the field stays empty and is reported.

## Add or fix a mapping

1. Edit the JSON file for the ATS (or add `labels` and `names` to an existing field). Keep labels lower case and specific. Add `exclude` words for look-alike fields (for example `confirm` for the email field).
2. Keys must come from the fixed list in `src/mappings/validate.ts` (`FIELD_KEYS`). Selectors must not target buttons or submit controls, and labels must not match sensitive fields; the validator rejects both when the extension loads and in tests.
3. Add or change a fixture in `apps/extension/test/fixtures/<ats>/` that shows the new case. Mark the element that must be filled with `data-expect="<key>"` and every element that must stay empty with `data-never="true"`.
4. Run `make extension-test`. The mapper tests check that each expected field is filled, that renamed-id and no-id variants still resolve through labels, and that a form with only placeholders stays unfilled.

## Privacy

- The extension keeps one thing: the extension token in `chrome.storage.local`.
- Pack contents (name, email, phone, answers, CV) go from the SkillRadar API to the background worker and then to the tab you chose. They are not stored by the extension and not logged.
- The server logs hashed ids, counts and formats only. It never logs pairing codes, tokens, CV text or answers.
- CV downloads are sent with `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`.

## Not verified

- Behaviour on real Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Workday and Oracle pages, including multi-step forms and custom dropdowns.
- Attaching the CV with `DataTransfer` in Chrome (the tests use jsdom, which has no `DataTransfer`, so they cover only the fake and the manual fallback).
- Loading the built folder in Chrome 160. The tests check the manifest and bundles but do not start a browser.
