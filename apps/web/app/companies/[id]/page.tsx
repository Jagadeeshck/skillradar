import Link from "next/link";
import { notFound } from "next/navigation";
import { getCompanyProfile, getCompanyReviews, getJobs } from "@/lib/api";
import { CompanyProfileView } from "./profile-view";
export const dynamic = "force-dynamic";
export default async function CompanyPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const profile = await getCompanyProfile(id);
  if (!profile) notFound();
  const [reviews, jobs] = await Promise.all([getCompanyReviews(id), getJobs({ company: profile.name }).catch(() => [])]);
  const openRoles = jobs.filter((job) => job.company_id === profile.id).slice(0, 10);
  return (
    <div className="space-y-6">
      <Link href="/companies" className="text-sm font-semibold text-primary hover:underline">← All companies</Link>
      <CompanyProfileView profile={profile} reviews={reviews} openRoles={openRoles} />
    </div>
  );
}
