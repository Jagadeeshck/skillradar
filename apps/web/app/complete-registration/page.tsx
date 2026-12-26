import { Card, CardTitle } from "@/components/ui/card";
import { CompleteRegistrationForm } from "@/components/auth/auth-form";

export default function CompleteRegistrationPage() {
  return (
    <div className="mx-auto max-w-md space-y-6">
      <h1 className="text-3xl font-bold tracking-tight">Complete registration</h1>
      <Card>
        <CardTitle>Choose your role</CardTitle>
        <p className="mt-2 text-sm text-muted-foreground">Your account exists but has no SkillRadar profile yet. The role cannot be changed later.</p>
        <div className="mt-5"><CompleteRegistrationForm /></div>
      </Card>
    </div>
  );
}
