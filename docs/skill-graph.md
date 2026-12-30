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
## Interaction (Phase 6 rework)
The API still returns up to 300 job nodes and about 500 nodes in total. The clients no longer draw all of them. `packages/shared/src/graph-view.ts` picks a focused view with `selectFocusView`: you, up to 12 skills you have (strongest edge first), up to 10 missing skills (most `jobs_unlocked` first), up to 8 best jobs, and role family clusters while the total stays at or under 30 nodes. The page says "Showing N of M nodes".
- Click a node: it is selected (side panel) and its best 12 neighbours are added (`expand`). Clicking a cluster still filters to that role family.
- "Show more (+20)" adds the 20 most important hidden nodes. The search box finds a skill, job or company in the whole network, adds it and selects it. Zoom in, zoom out, Fit and Reset are on the canvas.
- Labels are drawn only for you, the selected and hovered node, the neighbours of the selected node and the 8 most important nodes (fewer than 20 in the default view). Cytoscape also hides labels below a font size of 8 px when zoomed out.
- The Filters form is a closed disclosure. The Graph and List tabs share the same data. The List tab is a sortable, searchable table of every node.
- Mobile uses the same view model with a cap of 30 nodes (6 jobs, 8 skills, 6 missing skills), labels for you, the selection and the top 5, and the full job and skill lists below the canvas.

## Layout
`sectorLayout` (graph-view.ts) is deterministic: you at the centre, skills on two inner bands ordered by category and status, jobs in one angular sector per role family (sector width follows family size, better scores nearer the centre) and clusters on the outer edge of their sector. The older `radialLayout` in `graph.ts` remains for callers that want the plain radial picture.

## Palette and accessibility
The graph panel is always dark (slate-950 to indigo-950 gradient) whatever the page theme, so labels cannot vanish on a dark scheme. Label colour is `#e2e8f0` with a 2 px `#0f172a` outline at 85% opacity; the old near-black label colour is gone. Nodes: you `#f8fafc`, skills you have `#34d399`, related `#fbbf24`, missing `#fb7185`, jobs from indigo `#818cf8` to cyan `#22d3ee` by score, clusters `#94a3b8`. `graph-view.test.ts` asserts a WCAG contrast of at least 4.5:1 for each against both ends of the gradient. The canvas has an `aria-label`, labelled controls and a legend, and the List tab offers every node as text.

## Libraries
Web: `cytoscape` 3.35.1 (MIT, canvas renderer, bundled types, no dependencies), loaded with `next/dynamic` and `ssr: false`. Mobile: `react-native-svg` 15.16.0 (MIT, the Expo SDK 58 pin). Alternatives considered: Sigma (needs graphology and a layout package), react-force-graph-2d (non-deterministic positions) and React Flow (DOM based, slow at hundreds of nodes).
## Related
The career graph at `/career` is a separate view (profile to role to location to company to job) and shares only the dark panel palette. See [`career-graph.md`](career-graph.md).
