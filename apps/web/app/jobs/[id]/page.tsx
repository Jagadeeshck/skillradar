import { Card, CardTitle } from "@/components/ui/card";

export default function JobDetailPage({ params }: { params: { id: string } }) {
  return <div className="space-y-6"><div><h1 className="text-3xl font-bold tracking-tight">Job #{params.id}</h1><p className="mt-2 text-muted-foreground">Detailed job intelligence and skill evidence will appear here.</p></div><Card><CardTitle>Skill relevance</CardTitle><p className="mt-4 text-sm text-muted-foreground">Rule-based evidence snippets, required skills, core skills, and recommendation rationale placeholder.</p></Card></div>;
}
