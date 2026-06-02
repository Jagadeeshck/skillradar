"use client";

import { Card } from "@/components/ui/card";

type JobRow = {
  id: string;
  title: string;
  company: string;
  location: string;
  remotePolicy: string;
  roleFamily: string;
  matchScore: number;
  skills: string[];
};

const jobs: JobRow[] = [
  { id: "1", title: "Senior Platform Engineer", company: "HashiCorp", location: "Remote, US", remotePolicy: "Remote", roleFamily: "Platform Engineering", matchScore: 91, skills: ["Terraform", "Kubernetes", "Go"] },
  { id: "2", title: "Search Infrastructure Engineer", company: "Elastic", location: "Amsterdam, NL", remotePolicy: "Hybrid", roleFamily: "Search/Elasticsearch/OpenSearch", matchScore: 87, skills: ["Elasticsearch", "Kibana", "Python"] },
  { id: "3", title: "Data Platform Engineer", company: "Databricks", location: "San Francisco, US", remotePolicy: "On-site", roleFamily: "Data Engineering", matchScore: 82, skills: ["Spark", "Databricks", "AWS"] },
];

const filters = ["keyword", "city", "country", "remote policy", "company size", "skill", "role family", "match score"];

export function JobsTable() {
  return (
    <div className="space-y-4">
      <Card className="grid gap-3 md:grid-cols-4">
        {filters.map((filter) => <input key={filter} className="rounded-lg border px-3 py-2 text-sm" placeholder={`Filter by ${filter}`} />)}
      </Card>
      <Card className="overflow-hidden p-0">
        <table className="w-full text-left text-sm">
          <thead className="bg-muted text-muted-foreground">
            <tr><th className="p-4">Role</th><th>Company</th><th>Location</th><th>Role family</th><th>Skills</th><th className="pr-4 text-right">Match</th></tr>
          </thead>
          <tbody>
            {jobs.map((job) => (
              <tr key={job.id} className="border-t">
                <td className="p-4 font-medium"><a href={`/jobs/${job.id}`} className="text-primary hover:underline">{job.title}</a><div className="text-xs text-muted-foreground">{job.remotePolicy}</div></td>
                <td>{job.company}</td><td>{job.location}</td><td>{job.roleFamily}</td><td>{job.skills.join(", ")}</td><td className="pr-4 text-right font-semibold">{job.matchScore}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
