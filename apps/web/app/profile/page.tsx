import { Card, CardTitle } from "@/components/ui/card";

export default function ProfilePage() {
  return <div className="space-y-6"><h1 className="text-3xl font-bold tracking-tight">Profile</h1><Card><CardTitle>Career preferences</CardTitle><p className="mt-4 text-sm text-muted-foreground">Target roles, preferred locations, remote policy, and skill priorities will be configured here. Authentication is intentionally out of scope for the MVP scaffold.</p></Card></div>;
}
