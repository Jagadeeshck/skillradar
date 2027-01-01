# User guide: job seeker
This guide shows how to use SkillRadar as a job seeker on the web app and the phone app. Every screen, button and rule below was checked against the code in `apps/web`, `apps/mobile` and `services/api`. Where a feature is not built, the guide says so or leaves it out.
## Three things to know first
1. **You approve every application.** SkillRadar never applies for you. The agent prepares a pack and waits. Nothing is sent, and no application is marked as applied, until you act.
2. **Your resume is personal data (PII).** It holds your name, contact details and work history. Upload only what you are happy to store, and delete it when you no longer need it (see [Your resume is personal data](#your-resume-is-personal-data)).
3. **Demo logins are local-only.** The demo accounts exist only on a developer's own machine (see [Demo logins](#demo-logins-local-only)).
## Signing up and signing in
| Step | Web | Phone |
|---|---|---|
| Create an account | `/signup`: email, password (at least 8 characters), optional display name, role | Sign up screen, then the register screen |
| Sign in | `/login`: email and password | Sign in screen |
| Where you land | `/career` (your career graph) | The tab bar |
- The role choice is permanent. The sign-up form offers **Job seeker**. It offers **Recruiter** only when the deployment switches recruiter self-signup on, which is off by default (see [`auth-and-roles.md`](auth-and-roles.md)).
- If your account exists but has no SkillRadar profile, the app sends you to `/complete-registration` to choose a role.
- Pages that need you to be signed in redirect to `/login` first and return you afterwards. `/jobs`, `/companies` and the market page (`/`) are public.
## Finding your way around
The web sidebar for a job seeker has: Career, Market, Dashboard, Jobs, Companies, Resume, Skills, Study plan, Skill graph, Interview, Agent, Applications, Alerts, Notifications and Profile.
The phone app shows eight tabs to a job seeker: Market, Jobs, Skills, Resume, Applications, Agent, Alerts and Profile (recruiters and admins see fewer). Companies, CV versions, interview preparation, agent review and agent settings open as screens on top of the tabs. The phone app has no Career, Dashboard, Study plan, Skill graph or Notifications page; the Alerts tab lists both your alerts and your notifications.
## Step 1: add your resume
Everything personal in SkillRadar (fit scores, the agent, tailored CVs) starts from your resume.
1. Open **Profile** (web) and find **Your resumes**, or open the **Resume** tab on the phone.
2. Choose **Upload a resume** and pick a PDF, DOCX or plain text file. The limit is 5 MB per file.
3. SkillRadar reads the file and extracts skills, seniority, titles and education.
What you can do with each resume in the list:
| Action | What it does |
|---|---|
| **Make primary** | The primary resume is the active one. The agent, matching, the profile page and tailored CVs read it. Your first upload becomes primary. Later uploads do not take over. |
| **Rename** | Changes the label only. |
| **Replace file** | Swaps the file in the same entry and reads it again. The name and primary flag stay. |
| **Re-parse** | Reads the stored file again. |
| **Delete** | Asks for confirmation (**Delete permanently**). |
- You can keep up to 5 resumes. At the limit the upload button is disabled and the page asks you to delete one.
- Each resume shows a resume score and an ATS readiness score (0 to 100). They are our own estimates, not an employer's verdict. The scoring rules are in [`resume-tools.md`](resume-tools.md).
- If the list cannot be loaded, the panel shows the error with a **Retry** button.
- The `/resume` page has the older **Resume analysis** tools: extracted profile and skills, recommended jobs, tailored CV versions (download as PDF or DOCX), spelling and ATS panels.
### Your resume is personal data
- The `/resume` page shows this warning: "Resume data is sensitive. This local MVP stores extracted resume text and profile data only in your local database for development workflows."
- The same page carries an unfinished note in the code: encryption, retention controls, a full delete-profile workflow and stored consent are not built. Do not treat the local MVP as a hardened store for real CVs.
- Only you can read your resumes. A resume that is not yours returns "not found", not "forbidden".
- Logs hold hashed ids and counts, never resume text.
- Deleting a resume removes its text, parsed fields, CV versions, suggestions and recommendations. The newest remaining resume then becomes primary. Cover letters and recruiter emails already saved on an application are kept as your record of what you sent.
- The agent builds packs by rules, so nothing goes to a cloud model by default. What can leave the machine, and only through the optional fallback after redaction, is described in [`ai-providers.md`](ai-providers.md).
- When you run SkillRadar yourself, use a synthetic CV for testing.
## Step 2: find jobs
Open **Jobs** (`/jobs`, public).
- **Jobs that fit your resume** appears for signed-in job seekers. It lists open jobs scored against your primary resume, with a whole-number fit percentage, a Strong, Good or Stretch badge, **Why this fits** and **Why not**. Jobs below 50% are not shown, and the list is never padded with weak matches. Each card has **Good fit** and **Not a fit** buttons that you can undo. Details: [`matching-quality.md`](matching-quality.md).
- **Describe the job you want** is the search box. Write it in plain words, for example "remote Kubernetes roles in Berlin paying over 70k". Filters and a **Clear filters** button sit beside it. Demo and mock jobs are hidden unless you tick **Include demo jobs**.
- A freshness badge shows when jobs were last updated. Each job row and the job page show when the job was last verified.
- Open a job to see its SkillRadar score, role classification, apply URL, extracted skills, evidence snippets, **Your match**, the **Application kit** and the description.
### Also search the wider web (optional, off by default)
The **From the wider web** card on the Jobs page has one checkbox, **Also search the wider web**.
- Only role names, generic skills, a city or country and seniority are used. Your resume text, name and employers are never sent.
- The card lists the exact searches under **We searched for:**. Each link is marked **Not verified by SkillRadar, no fit score**.
- You get 5 searches a day by default, with a one-minute wait between them. The card shows "Your searches today: N of 5". If a limit is reached it says so, and local results are not affected.
- The default provider (`own`) answers from boards SkillRadar has already validated and stored, so nothing leaves SkillRadar. An optional provider (Brave) needs a key set by whoever runs the system. Its results are shown once and never stored. See [`job-source-strategy.md`](job-source-strategy.md).
- The card asks you to upload a resume first if you have none.
### Where the jobs come from
The jobs you see are copied from public company career boards on Greenhouse, Lever, Ashby, SmartRecruiters and Workable. SkillRadar does not scrape LinkedIn, Indeed or Glassdoor.
```mermaid
flowchart LR
    A["Public company career boards<br/>(Greenhouse, Lever, Ashby,<br/>SmartRecruiters, Workable)"] --> B["Board registry<br/>(approved, enabled boards)"]
    C["Board discovery script<br/>run by an administrator"] --> D["Pending boards<br/>(disabled, not yet ingested)"]
    D -->|"administrator approves"| B
    B --> E["Scheduled ingestion<br/>fetch, parse, remove duplicates,<br/>classify skills"]
    E --> F[("PostgreSQL<br/>jobs and companies")]
    F --> G[("Elasticsearch<br/>search index")]
    G --> H["Jobs page, fit list,<br/>alerts and the agent"]
    E --> I["Closing check<br/>jobs gone from a board are closed"]
    I --> F
```
- A job reaches you only after its company board is approved and enabled, fetched, classified and indexed.
- The default schedule fetches every 360 minutes, with a catch-up when the system starts after being off for more than 24 hours. The interval is a setting, so a deployment may differ.
- A job that disappears from its board for two complete fetches in a row (and was last seen more than 20 hours earlier) is marked closed. Closed jobs stay visible, with a **Closed** chip and date, if you saved, applied to or were shortlisted for them. Their apply links are disabled.
- Administrators handle boards. The admin view is in [`guide-admin.md`](guide-admin.md). The full design is in [`architecture.md`](architecture.md).
## Step 3: let the agent prepare applications
Open **Agent** (`/agent`, or the Agent tab on the phone).
The agent is off until you turn it on in **Settings** (`/agent/settings`). Settings hold your titles, role families, countries, cities, work modes, salary floor, sponsorship need, companies to prefer or avoid, shortlist size (1 to 10, default 5), follow-up days and time zone. An empty list means no limit.
- **Run now** builds a shortlist immediately. You get 3 manual runs a day by default. The page shows how many are left.
- Otherwise the agent runs once a day after 07:00 in your time zone.
- **Pause agent** stops the daily run, reminders and manual runs without losing your settings. **Resume agent** restarts them.
- The shortlist can be shorter than your shortlist size. It is never padded.
- The page also shows your queue and application pipeline counts, outcome statistics (rates appear only after enough applications) and recent activity.
### Review, approve and apply
This is the approval flow. Each step after the shortlist needs you.
```mermaid
sequenceDiagram
    autonumber
    actor You
    participant Agent as SkillRadar agent
    participant Tracker as Your applications
    participant Employer as Employer's apply page
    Agent->>You: Shortlist with a pack per job (status: pending)
    You->>Agent: Open Review, read and edit the pack
    alt You approve
        You->>Agent: Approve
        Agent->>Tracker: Job saved (status: saved, not applied)
        You->>Employer: Open the apply page yourself
        You->>Employer: Submit the application yourself
        You->>Agent: I applied
        Agent->>Tracker: Status changes to applied
    else You dismiss
        You->>Agent: Dismiss with a reason
        Note over Agent: The job is not suggested again
    end
```
On the review page (`/agent/queue/<id>`) you see the job, why it was picked, and the pack:
- **Tailored CV** with **Download PDF** and a link to your CV versions.
- **Cover letter** and **Recruiter email**, each with an editable subject and body.
- **Screening answers**. Answers come only from your CV and the profile answers you saved. A fact the agent does not have is left empty with "Needs your input". The agent does not guess. A drafted "why this role" answer stays unused until you edit it or press **Approve this answer**.
- Buttons **Save edits**, **Approve** and **Dismiss**. Save your edits before you approve.
What each action does:
- **Approve** saves the job to Applications with the status `saved`. The page says: "Approving saves the job to your applications and unlocks the apply steps. It does not send anything."
- **Dismiss** asks for a reason. The job is not suggested again.
- After approval you see **Open the apply page** and copy buttons for the cover letter, the recruiter email and each answer. If the apply page is on a supported site, the browser extension can fill the form. You still check every field and press the site's own submit button.
- **I applied** moves the application to `applied`. Only you can do this. Shortlisting, reminders and the extension never change a status on their own. In the extension the matching step is the button **I submitted this application**, which asks you to confirm.
- Approving, dismissing and editing need your signed-in session. The extension's limited token cannot do them.
- The SkillRadar API has no code that submits applications for you. The reasons are in [`skillradar-agent.md`](skillradar-agent.md).
## Step 4: track your applications
Open **Applications** (`/applications`).
- Statuses are saved, applied, interviewing, offer and rejected. Filter with the buttons along the top.
- Change a status with the **Status** drop-down. Notes save when you leave the box. **Delete** removes the entry.
- Open **Cover letter and recruiter email** on an entry to see the saved documents.
- On any job page, **Save** and **Mark as applied** add the job to the tracker yourself. They are your own record and send nothing to an employer.
## Step 5: alerts and notifications
- **Alerts** (`/alerts`): fill in the form (name, keyword, skills that must all match, role family, country, city, remote policy, minimum match %, minimum SkillRadar score) and choose **Create alert**. Use the **Active** box to pause one, **Delete** to remove it, and **Run now** to check immediately.
- A background job checks every 15 minutes by default. A minimum match needs a resume, otherwise that alert sends nothing.
- **Notifications** (`/notifications`) lists matches and agent reminders, with **Mark read** and **Mark all as read**.
- Push notifications on the phone need a build configured with an Expo project id. Otherwise the app shows "Push is not configured". Real device delivery has not been verified (see [`testing.md`](testing.md)).
## Other pages
| Page | What it is for |
|---|---|
| Career (`/career`) | A graph that starts from your resume's role families and leads to places, companies and jobs. Fit is out of 100%. |
| Dashboard (`/dashboard`) | Job and skill statistics from the stored jobs. |
| Skills, Study plan, Skill graph | Skill demand, learning plans with free resources, and how your skills connect. |
| Interview (`/interview`) | Topics, questions, a checklist and answer practice. Practice scores are keyword and structure scores, not a judgement of whether an answer is correct. |
| Companies | Company profiles built from live job data. |
| Profile (`/profile`) | Account, your resumes, score gauges, a generated career snapshot and a checklist of next actions. |
## Demo logins (local-only)
On a developer's own machine, `make up` creates three demo accounts so each role can be tried without signing up. They are for local use only.
- The job seeker demo account is `demo.seeker@example.com`. It holds a synthetic resume, "Alex Example", not a real person.
- The shared password is a documented local default that lives in `.env.example`. Never reuse it, and never set it on a hosted deployment.
- The script that creates them refuses to run unless the app is in local mode and the sign-in service is on the same machine. There is no web route that creates them.
- They do not exist on a public deployment. Sign up with your own email there.
- Setup details: [`auth-and-roles.md`](auth-and-roles.md) and [`build-guide.md`](build-guide.md).
## Limits to keep in mind
- Jobs come from the boards SkillRadar has approved. A job posted only on LinkedIn or Indeed will not appear, because those sites are not scraped.
- A "Planned, not built" idea is described in [`architecture.md`](architecture.md) as not implemented: searching for new boards automatically when a search finds few matches. It does not exist today.
- Scores and fit percentages are estimates from our own rules. They do not predict an employer's decision.
