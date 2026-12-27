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
## Optional embeddings extra
`services/api/requirements-ai.txt` pins `sentence-transformers`. It is not installed in CI or the default Docker image, is not wired into routes yet, and its torch wheels on Python 3.15 are unverified. Install it in a separate virtual environment: `pip install -r services/api/requirements-ai.txt`.
