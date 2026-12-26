# Third-party software notices
SkillRadar is proprietary software of KJC InfoTech Limited (see `LICENSE`). It depends on
third-party components, each under its own license. Their licenses are not changed by the
SkillRadar license.
## Status
The full dependency table is not generated yet. It must be generated from the API
`requirements.txt` closure and the production dependencies of `apps/web`, `apps/mobile`
and `packages/shared`, and regenerated whenever dependencies change.
## Notes
- **psycopg / psycopg-binary (LGPL-3.0)**: installed as separate libraries and not modified
  or statically linked, so users can replace them.
- **Elasticsearch**: a separate product run from the official Elastic images under the Elastic
  license that applies to the deployment. It is not distributed with SkillRadar.
- **Local AI models** pulled through Ollama are not distributed with SkillRadar. Each model's
  own license applies to its use.
