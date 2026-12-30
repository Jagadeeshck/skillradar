# Interview preparation
Interview prep builds a plan for one job or one target role, lets you practise answers and scores them with a rubric. It works offline.
## Creating a prep
`POST /interview-preps` with a `job_id` or a `target_role` text. Each prep belongs to one user. Another user's prep returns 404. The job page application kit links to `/interview?job_id=<id>`, which opens your prep for that job or creates it when you click (see `docs/career-graph.md` section 11).
## Where the content comes from
- Technical questions: the bundled bank `app/data/interview_bank.json` (96 skill questions, 14 generic ones, 8 behavioural prompts). Skills come from the job's required and core skills, or from the most requested skills for a role. A prep has at most 8 topics, 12 technical questions and 2 questions per skill.
- STAR mapping: the behavioural prompts are paired with your own CV experience (employers and titles you already have) so you start from real stories. Nothing is invented.
- Company summary: built only from the `Company` and `Job` rows SkillRadar already holds (open jobs, common skills, locations). There is no web lookup. If we hold little data, the summary says so.
- Checklist: research the company, re-read the job description, prepare three STAR stories, prepare questions to ask, check logistics. You tick items with `PATCH /interview-preps/{id}/checklist`.
## Practice scoring
`POST /interview-preps/{id}/practice` scores an answer of up to 4,000 characters. The score is a keyword and structure score. It is not a judgement of whether the answer is correct.
- Behavioural (STAR), 100 points: situation 15, task 15, action 30, result 25, reflection 5, clarity 10.
- Technical, 100 points: coverage of the question's `expected_points` 70, structure and length 15, specificity (an example, a trade-off, "because", "in production") 15.
Feedback names the covered and missed points. At most 200 attempts are kept per prep.
## AI fallback
With no model the rubric above is the score. With a configured model, the score is the model's validated 0 to 100 integer, and the covered and missed lists still come from the rules. Answers sent to a cloud model are redacted first and have your name removed. If the model fails, the rubric score is used.
## Limits
The question bank is small and English only. Keyword stems can miss a correct answer phrased in unusual words. Company data is only as good as the jobs we have ingested. Treat the score as a prompt for practice.
