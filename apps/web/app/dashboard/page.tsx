import { MetricCard } from "@/components/dashboard/metric-card";
import { Card, CardTitle } from "@/components/ui/card";

const skills = ["Kubernetes", "Python", "AWS", "Kafka", "Databricks"];
const companies = ["Elastic", "Snowflake", "Databricks", "Confluent", "HashiCorp"];

export default function DashboardPage() {
  return (
    <div className="space-y-8">
      <div>
        <p className="text-sm font-medium text-primary">Career intelligence workspace</p>
        <h1 className="mt-2 text-3xl font-bold tracking-tight">Find roles that match your real skills.</h1>
        <p className="mt-3 max-w-3xl text-muted-foreground">SkillRadar combines resume signals, job ingestion, skill classification, and recommendation scoring into one focused dashboard.</p>
      </div>
      <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-5">
        <MetricCard title="Active jobs" value="1,248" detail="Indexed from terms-compliant sources" />
        <MetricCard title="Hot jobs" value="86" detail="High demand and recently posted" />
        <MetricCard title="Resume match score" value="78%" detail="Upload a resume to personalize" />
        <MetricCard title="Top skills in demand" value="23" detail="Cloud, data, platform, search" />
        <MetricCard title="Companies hiring now" value="142" detail="Across multiple technology stacks" />
      </section>
      <section className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardTitle>Top skills in demand</CardTitle>
          <div className="mt-5 space-y-3">
            {skills.map((skill, index) => <div key={skill} className="flex items-center justify-between rounded-lg bg-muted px-4 py-3"><span>{skill}</span><span className="font-semibold">#{index + 1}</span></div>)}
          </div>
        </Card>
        <Card>
          <CardTitle>Companies hiring now</CardTitle>
          <div className="mt-5 grid gap-3 sm:grid-cols-2">
            {companies.map((company) => <div key={company} className="rounded-lg border p-4 font-medium">{company}</div>)}
          </div>
        </Card>
      </section>
    </div>
  );
}
