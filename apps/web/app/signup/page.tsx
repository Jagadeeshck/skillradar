import { AuthShell } from "@/components/auth/auth-shell";
import { SignupForm } from "@/components/auth/auth-form";
export default function SignupPage() {
  return (
    <AuthShell title="Create your account" cardTitle="Sign up">
      <SignupForm />
    </AuthShell>
  );
}
