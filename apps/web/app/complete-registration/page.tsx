import { AuthShell } from "@/components/auth/auth-shell";
import { CompleteRegistrationForm } from "@/components/auth/auth-form";
export default function CompleteRegistrationPage() {
  return (
    <AuthShell title="Complete registration" cardTitle="Choose your role" description="Your account exists but has no SkillRadar profile yet. The role cannot be changed later.">
      <CompleteRegistrationForm />
    </AuthShell>
  );
}
