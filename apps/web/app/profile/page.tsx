import { PageHeader } from "@/components/ui/page-header";
import { ProfileView } from "./profile-view";
export default function ProfilePage() {
  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Your account" title="Profile" />
      <ProfileView />
    </div>
  );
}
