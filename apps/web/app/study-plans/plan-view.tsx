import type { StudyPlanItem, StudyPlanRead } from "@skillradar/shared";
import { Card, CardTitle } from "@/components/ui/card";

function ItemRow({ item }: { item: StudyPlanItem }) {
  return (
    <li className={`rounded-lg border p-3 text-sm ${item.is_suggestion ? "border-dashed bg-amber-50" : ""}`}>
      <div className="flex flex-wrap items-center gap-2">
        {item.url && !item.is_suggestion ? (
          <a href={item.url} target="_blank" rel="noopener noreferrer" className="font-medium text-primary hover:underline">{item.title}</a>
        ) : (
          <span className="font-medium">{item.title}</span>
        )}
        {item.is_suggestion ? <span className="rounded-full bg-amber-200 px-2 py-0.5 text-xs font-semibold text-amber-900">Suggestion, no verified link</span> : null}
        {item.is_free === true ? <span className="rounded-full bg-green-100 px-2 py-0.5 text-xs font-semibold text-green-800">Free</span> : null}
        {item.is_free === false ? <span className="rounded-full bg-slate-200 px-2 py-0.5 text-xs font-semibold text-slate-800">Paid</span> : null}
      </div>
      <p className="mt-1 text-muted-foreground">
        {[item.skill, item.provider, item.type, item.level, item.est_hours ? `about ${item.est_hours} h` : null].filter(Boolean).join(" · ")}
      </p>
    </li>
  );
}

export function PlanView({ plan }: { plan: StudyPlanRead }) {
  const body = plan.plan;
  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-2xl font-bold tracking-tight">{plan.title}</h2>
        <p className="text-sm text-muted-foreground">Built by {plan.mode === "ai" ? "the AI planner from catalog resources" : "the rules planner from the resource catalog"}.</p>
      </div>
      <section className="grid gap-4 md:grid-cols-2">
        {body.weeks.map((week) => (
          <Card key={week.week}>
            <CardTitle>Week {week.week} · {week.hours} h</CardTitle>
            <p className="mt-2 text-sm font-medium">{week.focus.join(", ") || "Continue previous skill"}</p>
            <ul className="mt-3 space-y-2">
              {week.items.map((item, index) => <ItemRow key={`${item.resource_id ?? "s"}-${index}`} item={item} />)}
            </ul>
          </Card>
        ))}
      </section>
      {body.uncovered_skills.length > 0 ? (
        <p className="text-sm text-muted-foreground">No catalog resource yet for: {body.uncovered_skills.join(", ")}.</p>
      ) : null}
      {body.deferred_skills.length > 0 ? (
        <p className="text-sm text-muted-foreground">Does not fit in {plan.inputs.weeks as number | undefined ?? "the chosen"} weeks: {body.deferred_skills.join(", ")}.</p>
      ) : null}
    </div>
  );
}
