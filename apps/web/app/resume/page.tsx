import { Card, CardTitle } from "@/components/ui/card";
import { RoleGuard } from "@/components/auth/role-guard";
import { ResumeTools } from "./resume-tools";
import { ResumeUpload } from "./resume-upload";
import { PageHeader } from "@/components/ui/page-header";

export default function ResumePage() {
  return (
    <div className="space-y-6">
      <PageHeader title="Resume analysis" description="Upload a resume to extract skills, seniority, likely role families, and matching jobs." />
      <Card className="border-warning/40 bg-warning/10 text-warning">
        <CardTitle>Privacy warning</CardTitle>
        <p className="mt-3 text-sm leading-6">
          Resume data is sensitive. This local MVP stores extracted resume text and profile data only in your local database for development workflows.
        </p>
        {/* TODO: Add encryption, retention policy controls, delete profile workflow, and persisted user consent state. */}
      </Card>
      <Card>
        <CardTitle>Upload resume</CardTitle>
        <div className="mt-5">
          <RoleGuard role="job_seeker">
            <ResumeUpload />
          </RoleGuard>
        </div>
      </Card>
      <Card>
        <CardTitle>Resume tools</CardTitle>
        <div className="mt-5">
          <RoleGuard role="job_seeker">
            <ResumeTools />
          </RoleGuard>
        </div>
      </Card>
    </div>
  );
}
