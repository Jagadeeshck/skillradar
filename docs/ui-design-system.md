# UI design system

Status: all 3 slices done (tokens, shell, Market, Dashboard, Jobs, Companies, Career, Profile, remaining pages, mobile).

## Source of truth

`packages/shared/src/design-tokens.ts` holds palette (light and dark), type scale, spacing, radius, shadow/glow and motion. `apps/web/app/globals.css` mirrors the colour values by hand as CSS variables on `:root` and `.dark`, mapped to Tailwind colours with `@theme inline` (`bg-card`, `text-muted-foreground`, `border-border`, `text-primary`, `bg-success`, `chart-1..6`). `apps/web/app/globals.test.ts` fails if the two drift and checks contrast. To add a token: add it to `Palette` in the TS file, add the variable in both CSS blocks, add the `--color-*` mapping.

## Themes

Light, dark or system (default). The choice is stored in `localStorage` key `skillradar-theme`. An inline script in `<head>` (`components/theme/theme-script.ts`) sets the `dark` class on `<html>` before first paint, so there is no flash. `ThemeToggle` is in the sidebar and the mobile topbar and follows OS changes while on system.

## Contrast (measured, WCAG 2.x ratio)

Text pairs must reach 4.5, focus ring and chart series 3. The test also checks each semantic colour as text on a 10% tint of itself (pill style).

| Pair (foreground on background) | Light | Dark |
|---|---|---|
| foreground on background | 17.7 | 16.0 |
| cardForeground on card | 18.9 | 14.6 |
| mutedForeground on background | 7.3 | 8.6 |
| mutedForeground on card | 7.9 | 7.9 |
| mutedForeground on muted | 6.6 | 6.9 |
| primaryForeground on primary | 6.3 | 6.3 |
| accentForeground on accent | 5.4 | 10.5 |
| primary on card | 6.3 | 5.8 |
| accent on card | 5.4 | 9.6 |
| success on card | 7.1 | 9.9 |
| warning on card | 7.1 | 10.3 |
| danger on card | 6.5 | 6.2 |
| ring on card | 6.3 | 8.7 |
| chart1 on card | 6.3 | 5.8 |
| chart2 on card | 5.4 | 9.6 |
| chart3 on card | 7.1 | 9.9 |
| chart4 on card | 7.1 | 10.3 |
| chart5 on card | 6.3 | 6.4 |
| chart6 on card | 5.7 | 6.3 |

## Type, spacing, radius, elevation, motion

- Type: system font stack, no webfont. Sizes 12/14/16/18/20/24/32/44/56 px; hero uses `clamp()`. Tabular numerals for stats.
- Spacing: 4 px base (4, 8, 12, 16, 20, 24, 32, 40, 48, 64).
- Radius: 6, 10, 14, 20 px and full.
- Elevation: `shadow-sm`, `shadow-card`, and `glow` (indigo glow on hover/focus for interactive cards); `glass` is a translucent blurred surface.
- Motion: CSS only, 150 to 300 ms, `fade-up`, radar `sweep`, `pulse-dot`, `shimmer`. A global `prefers-reduced-motion: reduce` rule removes animation and transitions, and the radar sweep has `motion-reduce:animate-none`.
- Icons: lucide-react, 16/20/24 px, `aria-hidden` unless standalone.

## Components

- `components/ui`: Card (default, glass, glow, interactive), Button and ButtonLink, Pill (tones), TrendChip, StatCard, Hero and Scribble, EmptyState, Skeleton, PageHeader.
- `components/brand/radar-motif.tsx`: decorative radar.
- `components/charts` (hand-rolled SVG, no dependency, server-renderable): Sparkline, RankBars, Donut, SalaryRangePlot, SkillHeat, RadialGauge. Each has `role="img"` with an `aria-label` and a visually hidden table. Percentages come from `fractionToPercent` / `clampPercent` only.
- `components/layout`: Sidebar, MobileTopbar (native `<dialog>` drawer, focus trap and Escape from the browser, 44 px targets), NavLinks (`aria-current="page"`), BrandLogo (swaps with theme). Skip link to `#main` is in `app/layout.tsx`.
- `app/loading.tsx`, `app/error.tsx` (uses `retry`, as in this Next version), `app/not-found.tsx`.

## Decisions

- Theme follows the OS by default instead of forcing dark.
- No time series exists in the API, so the trend visuals are two-point previous-to-current lines and change chips. A time-series endpoint would be a separate API task.
- System fonts and an SVG scribble instead of a webfont; no mascot, abstract radar illustrations only.
- Light success and warning are darker (`#166534`, `#92400E`) so tinted pills pass 4.5:1.
- `BarRow` stays as a thin token-based row only in `app/companies/[id]/profile-view.tsx`. Skills moved to `RankBars`.
- Remote and contract are shown as two donuts because a job can be both.

## Open points

- Optional: licensed display font, mascot.
- Colour migration is finished (slices 2 and 3). Map and graph canvases stay dark by design.
- Career, Resume, Interview and Recruiter need a session, so they have no screenshots and are covered by component tests only.
- A manual in-browser keyboard pass of the mobile drawer and theme toggle is not recorded; those rest on unit tests.

## Profile overview and resumes panel
The Profile page opens with the account header and summary stat cards, then two `RadialGauge` score cards (resume score and ATS readiness, shown as "n / 100" with an "Estimate" label, expandable checks with status icon, weight, detail and fix), then the resumes panel (list with a Primary pill, upload, replace, inline rename, make primary, re-parse and delete with a confirm dialog of role `alertdialog`), then snapshot, career roles, skills, gaps, recommended jobs, career paths, salary, checklist and activity. Onboarding (no resume) shows the resumes panel as the upload call to action and hides scores. On the phone the resume tab uses the same list with `Alert` for delete confirmation. Colours come from tokens only. Not checked in a real browser or on a device.
## Slice status

| Slice | Scope | Status |
| --- | --- | --- |
| 1 | Tokens, contrast, type, core components, shell | Completed |
| 2 | Jobs, Companies, Career, Profile | Completed |
| 3 | Remaining pages, auth, mobile | Completed |

## Accessibility

- Focus ring: a 2px `:focus-visible` ring on all interactive elements, using the ring token.
- Keyboard: all controls are native buttons, links and inputs. The mobile drawer is a native `dialog` (Escape closes it, focus is trapped while open). The current nav item has `aria-current="page"`.
- Skip link: the first focusable element jumps to the main content.
- Reduced motion: animations and transitions are disabled under `prefers-reduced-motion: reduce`.
- Charts: gauges, donuts and bars carry a text alternative (label and value) and never rely on colour alone.
- Contrast: measured for text and tinted pills in both themes (see Contrast). Dark canvases are outside that scope.
- No dependencies were added, so `make licenses` is not required.

## Slice 2 notes (Jobs, Companies, Career, Profile)
- Hard-coded colours in these routes now use token classes (`bg-card`, `text-danger`, `bg-success/10`, `chart-1`). Fit scores use `RadialGauge` (job match, job detail) or a `Pill` plus bar (recommended companies); all go through `fractionToPercent` / `clampPercent`.
- Jobs table keeps its columns; it gains filter chips for active filters, skill pills, logo badges and an `EmptyState`.
- Each of jobs, companies, career and profile has `loading.tsx` (Skeleton) and `error.tsx` (shared `components/ui/route-error.tsx`).
- Recharts bar chart on the company profile reads `var(--chart-1)`, `var(--border)` and `var(--muted-foreground)`.
- Dark-canvas exceptions (stay dark in both themes): `company-map-gl.tsx` and `career-graph-canvas.tsx` overlays use fixed slate/cyan classes; `company-map.tsx` (SVG fallback) and `company-network.tsx` take colours from the `canvas` constants in `design-tokens.ts`; Cytoscape career colours come from `CAREER_PALETTE` / `GRAPH_PANEL` in shared; `logo-badge.tsx` keeps a white logo background and white initials on the brand gradient.
- Career is client-rendered behind sign-in, so it has no screenshot (no auth in the fake API).

![Jobs light](images/ui-redesign/after-jobs-light.png)
![Jobs dark](images/ui-redesign/after-jobs-dark.png)
![Job detail light](images/ui-redesign/after-job-detail-light.png)
![Companies light](images/ui-redesign/after-companies-light.png)
![Companies dark](images/ui-redesign/after-companies-dark.png)

## Slice 3 notes (remaining pages, auth, mobile)
### Page inventory
| Area | Routes | Treatment |
|---|---|---|
| Resume | `/resume` | PageHeader, token colours, EmptyState for no editable CV, Skeleton while loading |
| Interview | `/interview` | PageHeader, EmptyState for no preparations, Skeleton in the detail view |
| Skills | `/skills` | PageHeader, `RankBars` (replaces `BarRow` here), EmptyState for no resume, no jobs, no gaps, Skeleton |
| Study plans | `/study-plans` | PageHeader, `Pill` for Free, Paid and Suggestion |
| Skill graph | `/skill-graph` | PageHeader, token colours around the dark canvas |
| Recruiter | `/recruiter/search` | PageHeader, EmptyState before and after a search, `Pill` for synthetic data |
| Admin, agent, alerts, notifications, applications | `/ingestion`, `/agent/**`, `/alerts`, `/notifications`, `/applications` | token colours, EmptyState where a list can be empty |
| Auth | `/login`, `/signup`, `/complete-registration` | `AuthShell` split layout with radar panel (hidden below `md`), `FormMessage` shows errors and notices with icon, text and danger/success colour |
Error text uses `text-danger`, success `text-success`, warnings `text-warning`, tinted backgrounds `bg-danger/10` etc.
### Allowed hard-coded colours
Dark canvases stay dark in both themes: `company-map-gl.tsx`, `company-map.tsx`, `company-network.tsx`, `career-graph-canvas.tsx`, `components/graph/graph-canvas.tsx` (controls and legend), the dynamic-import loading placeholders in `career-view.tsx` and `skill-graph-view.tsx`, `logo-badge.tsx`, and `backdrop:bg-black/50` on the mobile drawer. No other `bg-white`, `slate`, `red`, `amber`, `green` or `indigo` classes remain in `apps/web/app` or `components`.
## Mobile mapping
`apps/mobile/src/lib/theme.ts` builds the StyleSheet from `palette[scheme]`, `typeScale` and `radius` in `@skillradar/shared`. `ui.tsx` exports `styles` as a proxy that resolves against the current OS scheme, so screens are unchanged. `app/_layout.tsx` follows `useColorScheme`, supplies a navigation theme from the palette and remounts on a scheme change. `app.json` `userInterfaceStyle` is now `automatic`. Colours and type sizes only; layouts are unchanged. `src/lib/__tests__/theme.test.ts` checks the palette equals the shared tokens and that text pairs reach 4.5:1 in both themes.
### Before and after (auth)
Before: a single narrow card, red and green text only. After: split layout below.
![Sign in light](images/ui-redesign/after-login-light.png)
![Sign in dark](images/ui-redesign/after-login-dark.png)
![Sign up dark](images/ui-redesign/after-signup-dark.png)
Resume, interview and recruiter pages sit behind sign-in and the Supabase middleware, so no screenshots were taken (no real session is available with synthetic data only); they are covered by component tests.
## Screenshots (synthetic data, fake API)

Before (main), light:

![Market before](images/ui-redesign/before-market-light.png)
![Dashboard before](images/ui-redesign/before-dashboard-light.png)

After, light and dark:

![Market light](images/ui-redesign/after-market-light.png)
![Market dark](images/ui-redesign/after-market-dark.png)
![Dashboard light](images/ui-redesign/after-dashboard-light.png)
![Dashboard dark](images/ui-redesign/after-dashboard-dark.png)
![Mobile drawer](images/ui-redesign/after-mobile-drawer-dark.png)
