import { JobsTable } from "@/components/jobs/jobs-table";

export default function JobsPage() {
  return <div className="space-y-6"><div><h1 className="text-3xl font-bold tracking-tight">Jobs</h1><p className="mt-2 text-muted-foreground">Filter high-fit roles by skills, location, role family, and match score.</p></div><JobsTable /></div>;
}
