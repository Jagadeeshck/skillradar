import { Card, CardTitle } from "@/components/ui/card";
import { LoginForm } from "@/components/auth/auth-form";

export default async function LoginPage({ searchParams }: { searchParams: Promise<{ next?: string }> }) {
  const { next } = await searchParams;
  return (
    <div className="mx-auto max-w-md space-y-6">
      <h1 className="text-3xl font-bold tracking-tight">Sign in</h1>
      <Card>
        <CardTitle>Welcome back</CardTitle>
        <div className="mt-5"><LoginForm next={next ?? null} /></div>
      </Card>
    </div>
  );
}
