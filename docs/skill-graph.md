# Skill network graph
`GET /graph/skill-network` returns your skills and the jobs that match best as a graph. The web page `/skill-graph` draws it and the mobile app shows a lighter version. It uses your latest resume (404 if you have none).
## Nodes and edges
- Node ids: `user` (label "You", never your name), `skill:<lowercase name>`, `job:<id>`, `cluster:<role family or Other>`.
- Edges: user to strong skill 1.0, user to partial skill 0.5, skill to job with weight `skill_weight / total`, user to cluster with the cluster's average score.
## Skill statuses
- `strong`: the skill is in your resume.
- `partial`: not in your resume, but another resume skill shares its taxonomy category, or embeddings mode marked it related.
- `missing`: anything else.
A missing skill's `jobs_unlocked` is the number of candidate jobs scoring below 0.70 that reach 0.70 or more when that skill is added to your skills. It is computed over the filtered pool before `min_score` and the job cap. Skills also carry up to 3 free learning resources.
## Caps and clustering
At most `limit` job nodes are returned (default 120, maximum 300). The rest are summarised into at most 8 cluster nodes per role family, with `count` and `avg_score`. Clicking a cluster sets the `role_family` filter. Skill nodes are your skills plus at most 40 other skills (partial and missing together) ranked by the number of jobs that need them. The candidate pool is 600 jobs. This keeps the canvas under about 500 nodes and 2,000 edges.
## Filters
`country` (supported ISO-2 code), `work_mode`, `employment_type`, `min_salary` (at least 0), `min_score` (0 to 1, hides job nodes only), `role_family`, `limit` (1 to 300). Invalid values return 422.
## Layout
`packages/shared/src/graph.ts` computes a deterministic radial layout: you at the centre, and the job ring radius grows as `1 - score`. There is no force layout, so the picture is the same on every load. Mobile uses the same functions.
## Libraries
Web: `cytoscape` 3.35.1 (MIT, canvas renderer, bundled types, no dependencies), loaded with `next/dynamic` and `ssr: false`. Mobile: `react-native-svg` 15.16.0 (MIT, the Expo SDK 58 pin). Alternatives considered: Sigma (needs graphology and a layout package), react-force-graph-2d (non-deterministic positions) and React Flow (DOM based, slow at hundreds of nodes).
