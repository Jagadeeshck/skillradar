# AI providers
Resume parsing is local-first. Rules extract skills, titles, seniority, years of experience and education. A local LLM improves the result when rule confidence is low. An optional cloud model is a last resort.
## Interface
`app/ai/base.py` defines `LLMProvider.complete_json(prompt, schema)` and `EmbeddingProvider.embed(texts)`. Providers raise `AIProviderError` on any failure. `app/ai/factory.py` builds providers from settings.
## Model choices
| Use | Default | RAM | Notes |
|---|---|---|---|
| LLM (Ollama) | `qwen2.5:7b-instruct` | about 8 GB free (4.7 GB download, q4) | Strong at JSON output |
| Low-RAM LLM | `llama3.2:3b` | about 4 GB | Set `OLLAMA_MODEL=llama3.2:3b` |
| Embeddings (optional) | `BAAI/bge-small-en-v1.5`, 384 dimensions | under 1 GB | Via sentence-transformers |
| Reranker (optional, off) | `cross-encoder/ms-marco-MiniLM-L-6-v2`, Apache-2.0 | about 0.5 GB with torch, 91 MB model | Via sentence-transformers; `RERANKER_ENABLED=true`, see docs/matching-quality.md section 7 |
| Cloud fallback (optional) | `gemini-2.0-flash` | none | Off by default |
Model tags are settings, not pinned products. Tag availability could not be checked offline when this was written.
## Ollama setup
Ollama runs on the host, not in Compose.
```bash
# install from https://ollama.com, then:
make ollama-pull        # ollama pull qwen2.5:7b-instruct
```
Settings: `AI_LLM_PROVIDER=ollama`, `OLLAMA_BASE_URL` (`http://localhost:11434`; Compose sets `http://host.docker.internal:11434`), `OLLAMA_MODEL`, `AI_TIMEOUT_SECONDS`. Linux hosts must make Ollama listen on an address the container can reach (`OLLAMA_HOST=0.0.0.0`).
## Chain, fallback and redaction
1. Rules parser runs first and produces a confidence score.
2. If confidence is below `AI_CONFIDENCE_THRESHOLD` (0.6) and Ollama is configured, the local model is asked.
3. If still below the threshold and `AI_FALLBACK_PROVIDER=gemini` with `GEMINI_API_KEY`, the cloud model gets the text after redaction (`app/ai/redact.py`: emails, URLs, phone numbers and street-address lines removed). **Names, employers, schools and cities are not removed**; they reach Gemini when you enable the fallback, because the parser needs titles and employers. Keep `AI_FALLBACK_PROVIDER=none` (the default) if that is not acceptable.
4. Any failure or timeout keeps the best earlier result.
## Degradation matrix
| Situation | Result |
|---|---|
| `AI_LLM_PROVIDER=none` (code default) | Rules parser only |
| Ollama not running or timeout | Rules result, no error to the user |
| Ollama up, high rule confidence | Rules result, no LLM call |
| Gemini key missing | Fallback skipped |
| Gemini error | Best earlier result |
## PII rules
- Resumes are sensitive personal data. Use synthetic resumes in development and tests.
- Logs record provider names and exception classes only, never resume text, prompts or responses.
- Only redacted text can leave the machine, and only to the optional fallback.
- Embeddings use skills, titles and seniority, never raw resume text.
- Upload limits: `RESUME_MAX_BYTES` (5 MB, 413), PDF and DOCX magic-byte checks (415).
## Phase 4 AI uses
Three features may call a model. All have a rules result that is used when no model is configured, when the call fails, or when the model output fails validation.
| Use | Input sent to the model | Validation |
|---|---|---|
| Rewrite suggestions (`services/rewrite.py`) | One bullet or the summary, plus public job data | `guardrail.check_generated`; a violation blocks the suggestion |
| Cover letter and recruiter email (`services/letters.py`) | Redacted CV facts and public job data, with `{{NAME}}` as the name | `guardrail.check_generated`; a violation falls back to the template |
| Interview practice score (`services/interview_scoring.py`) | The question and your answer | Integer 0 to 100; covered and missed points still come from the rules |
Before a cloud fallback call the text goes through `redact_text` and your own name tokens are removed (`strip_name_tokens`). The contact block, employer addresses and the full resume are never sent. Letters keep a `{{NAME}}` placeholder that is filled locally. Logs and APM spans carry hashed ids, counts and exception class names only. See [`resume-tools.md`](resume-tools.md) and [`interview-prep.md`](interview-prep.md).
## Data that can reach a cloud provider
The only cloud provider is Gemini, and it receives a request only when `AI_FALLBACK_PROVIDER=gemini` and `GEMINI_API_KEY` are both set. With the defaults (`AI_FALLBACK_PROVIDER=none`) nothing leaves the machine except through a local Ollama server you run yourself. `GeminiProvider` runs `redact_text` on every prompt again before sending. The table lists what each prompt builder puts in the text, read from the code.
| Prompt builder | Sent when | What the text contains |
|---|---|---|
| `rewrite._prompt` (CV suggestions) | The request sets `use_ai`, a local model failed or is absent, and the fallback is configured | One CV bullet or the summary, verbatim after redaction and name removal; the target job title and its public skill names |
| `letters._prompt` (cover letter, recruiter email) | The request sets `use_ai`, same condition | Job title, company name, the skills you hold that the job asks for, years of work history, your most recent job title. No bullets, no employer history, no contact block |
| `interview_scoring._ai_prompt` (practice answer) | The request sets `use_ai`, same condition | The question and your typed answer, verbatim after redaction and name removal |
| `study_plan.build_prompt` (study plan) | The request sets `use_ai`, same condition | Skill names in your gap, learning resource ids, skills and titles, week and hour counts. No resume text |
| Resume parser (`StructuredResumeParser`, `app/services/resume_parser.py`) | Upload time, rule confidence below `AI_CONFIDENCE_THRESHOLD` and the local model did not lift it. There is no per-upload opt-in: the server setting decides | Up to 12,000 characters of the resume text after `redact_text`. `strip_name_tokens` is not applied here, so your name is included |
Removed before sending:
- `redact_text` (`app/ai/redact.py`) removes email addresses, URLs, phone numbers with nine or more digits, and lines that look like street addresses.
- `strip_name_tokens` (`rewrite.py`) removes every token of your contact name and display name from rewrite, letter and interview prompts. Letters carry `{{NAME}}`, which is filled locally.
Not removed:
- Employer, colleague, client, school and city names that appear inside bullets, the summary and practice answers. The model needs them to rewrite the text, and no pattern can tell them from other words.
- Job titles, skill names and the company name of the job you target.
- In the resume parser path, your name.
The agent builds application packs in rules mode. A pack calls a model only when you opt in for that request, and then it follows the same rules as the table above. Logs and APM spans carry hashed ids, counts and exception class names, never prompt text. If this is not acceptable, keep `AI_FALLBACK_PROVIDER=none`.
## Optional embeddings extra
`services/api/requirements-ai.txt` pins `sentence-transformers`. It is not installed in CI or the default Docker image, is not wired into routes yet, and its torch wheels on Python 3.15 are unverified. Install it in a separate virtual environment: `pip install -r services/api/requirements-ai.txt`.

## Optional local reranker
The fit list can be reranked locally with a small cross-encoder (`RERANKER_ENABLED`, default off). It reads the same privacy-safe profile summary as the embeddings (role family, level, skills with years, recent role titles; no name, email or employer) and is downloaded on first use into `HF_HOME`. Without sentence-transformers or when the model cannot load, the context scores are used unchanged. Decision, latency and evaluation: docs/matching-quality.md section 7.
