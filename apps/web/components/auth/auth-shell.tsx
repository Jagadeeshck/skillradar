import { RadarMotif } from "@/components/brand/radar-motif";
import { Card, CardTitle } from "@/components/ui/card";

const POINTS = ["Your resume read as skills and experience, not keywords", "Companies and open roles ranked by how well you fit", "CV, cover letter and interview preparation for each job"];

/** Split layout for sign-in, sign-up and registration: a radar panel on the left (hidden on small screens), the form on the right. */
export function AuthShell({ title, cardTitle, description, children }: { title: string; cardTitle: string; description?: string; children: React.ReactNode }) {
  return (
    <div className="mx-auto grid max-w-5xl items-stretch gap-6 md:grid-cols-2">
      <aside className="hero-surface relative hidden overflow-hidden rounded-2xl border p-8 md:flex md:flex-col md:justify-between">
        <div className="relative z-10">
          <p className="text-sm font-semibold text-primary">SkillRadar</p>
          <p className="mt-2 text-2xl font-bold tracking-tight">See where your skills fit in the market.</p>
          <ul className="mt-6 space-y-3 text-sm text-muted-foreground">
            {POINTS.map((point) => (
              <li key={point} className="flex gap-2"><span aria-hidden="true" className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-success" />{point}</li>
            ))}
          </ul>
        </div>
        <div className="mx-auto mt-8 h-56 w-56 opacity-90" data-testid="auth-radar"><RadarMotif /></div>
      </aside>
      <div className="space-y-6 self-center">
        <h1 className="text-3xl font-bold tracking-tight">{title}</h1>
        <Card variant="glow">
          <CardTitle>{cardTitle}</CardTitle>
          {description ? <p className="mt-2 text-sm text-muted-foreground">{description}</p> : null}
          <div className="mt-5">{children}</div>
        </Card>
      </div>
    </div>
  );
}
