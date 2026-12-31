import type { CandidateSearchHit } from "@/lib/api";
import { Card } from "@/components/ui/card";
import { Pill } from "@/components/ui/pill";

export function CandidateCard({ hit }: { hit: CandidateSearchHit }) {
  const role = [hit.current_title, hit.current_company].filter(Boolean).join(" at ");
  const place = [hit.city, hit.state, hit.country].filter(Boolean).join(", ");
  const highlights = Object.values(hit.highlights ?? {}).flat().slice(0, 3);
  return (
    <Card className="space-y-2 p-4">
      <div className="flex items-start justify-between gap-2">
        <div>
          <h3 className="font-semibold">{hit.display_name ?? hit.candidate_id}</h3>
          {hit.headline ? <p className="text-sm text-foreground">{hit.headline}</p> : null}
        </div>
        <Pill tone="warning">Synthetic data</Pill>
      </div>
      <p className="text-sm text-muted-foreground">
        {[role, place, hit.total_years_experience != null ? `${hit.total_years_experience} yrs` : ""].filter(Boolean).join(" · ")}
      </p>
      {(hit.skills ?? []).length ? (
        <div className="flex flex-wrap gap-1">
          {(hit.skills ?? []).slice(0, 10).map((skill) => (
            <span key={skill} className="rounded-full bg-muted px-2 py-0.5 text-xs">
              {skill}
            </span>
          ))}
        </div>
      ) : null}
      {highlights.map((snippet, index) => (
        // Highlights contain only <em> markers from Elasticsearch; render as text to avoid injecting markup.
        <p key={index} className="text-xs italic text-muted-foreground">
          {snippet.replace(/<\/?em>/g, "")}
        </p>
      ))}
    </Card>
  );
}
