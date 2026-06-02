import { Card, CardTitle } from "@/components/ui/card";

const companies = ["Elastic", "OpenSearch Project", "Confluent", "Snowflake", "Databricks", "AWS"];

export default function CompaniesPage() {
  return <div className="space-y-6"><div><h1 className="text-3xl font-bold tracking-tight">Companies</h1><p className="mt-2 text-muted-foreground">Track company career pages, industries, sizes, and hiring activity.</p></div><div className="grid gap-4 md:grid-cols-3">{companies.map((company) => <Card key={company}><CardTitle>{company}</CardTitle><p className="mt-3 text-sm text-muted-foreground">Hiring signals and source coverage placeholder.</p></Card>)}</div></div>;
}
