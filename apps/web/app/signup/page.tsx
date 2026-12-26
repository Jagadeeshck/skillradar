import { Card, CardTitle } from "@/components/ui/card";
import { SignupForm } from "@/components/auth/auth-form";

export default function SignupPage() {
  return (
    <div className="mx-auto max-w-md space-y-6">
      <h1 className="text-3xl font-bold tracking-tight">Create your account</h1>
      <Card>
        <CardTitle>Sign up</CardTitle>
        <div className="mt-5"><SignupForm /></div>
      </Card>
    </div>
  );
}
