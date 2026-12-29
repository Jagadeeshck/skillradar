"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useAuth } from "@/components/auth/auth-provider";
import { Card, CardTitle } from "@/components/ui/card";
import { createCompanyReview, deleteMyCompanyReviews, getMyCompanyReviews, reportCompanyReview, type CompanyReviews, type MyCompanyReview, type ReviewReportReason } from "@/lib/api";
import type { CompanyProfile } from "@/lib/api";
const RATINGS = [
  ["rating_culture", "Culture"],
  ["rating_work_life", "Work-life balance"],
  ["rating_pay_benefits", "Pay and benefits"],
  ["rating_management", "Management"],
  ["rating_growth", "Growth"],
] as const;
const RELATIONSHIPS = [["employed", "I work here"], ["former", "I used to work here"], ["interviewed", "I interviewed here"]] as const;
const REPORT_REASONS: [ReviewReportReason, string][] = [["personal_info", "Contains personal details"], ["abusive", "Abusive"], ["spam", "Spam"], ["false", "False"], ["other", "Other"]];
type Ratings = Record<(typeof RATINGS)[number][0], number>;
const field = "mt-1 w-full rounded-md border bg-white px-2 py-1.5 text-sm";
function problem(error: unknown): string {
  const body = (error as { body?: { detail?: unknown } } | null)?.body;
  const detail = body?.detail;
  if (detail === "already_reviewed_this_year") return "You have already reviewed this company this year.";
  if (detail === "review_limit_reached") return "You have reached the daily review limit. Try again tomorrow.";
  if (Array.isArray(detail) && detail.length > 0) return String((detail[0] as { msg?: string }).msg ?? "Check the form and try again.").replace(/^Value error, /, "");
  return "Could not send the review. Try again.";
}
export function ReviewsSection({ companyId, summary, reviews, minCount }: { companyId: number; summary: CompanyProfile["reviews"]; reviews: CompanyReviews | null; minCount: number }) {
  const auth = useAuth();
  const isSeeker = !auth.loading && auth.role === "job_seeker";
  const signedIn = !auth.loading && Boolean(auth.session);
  const [mine, setMine] = useState<MyCompanyReview[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [relationship, setRelationship] = useState<(typeof RELATIONSHIPS)[number][0]>("employed");
  const [ratings, setRatings] = useState<Ratings>({ rating_culture: 3, rating_work_life: 3, rating_pay_benefits: 3, rating_management: 3, rating_growth: 3 });
  const [interview, setInterview] = useState("");
  const [pros, setPros] = useState("");
  const [cons, setCons] = useState("");
  const [notes, setNotes] = useState("");
  const [reported, setReported] = useState<Set<number>>(new Set());
  useEffect(() => {
    if (!isSeeker) return;
    let alive = true;
    getMyCompanyReviews(companyId).then((items) => alive && setMine(items)).catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [isSeeker, companyId]);
  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setMessage(null);
    try {
      const created = await createCompanyReview(companyId, {
        relationship,
        ...ratings,
        interview_rating: relationship === "interviewed" && interview ? Number(interview) : null,
        pros: pros.trim() || null,
        cons: cons.trim() || null,
        interview_notes: notes.trim() || null,
      });
      setMine((items) => [created, ...items]);
      setMessage("Thank you. Your review is saved. It is shown publicly once the company has enough reviews to keep authors anonymous.");
      setPros("");
      setCons("");
      setNotes("");
    } catch (error) {
      setMessage(problem(error));
    } finally {
      setBusy(false);
    }
  }
  async function removeMine() {
    setBusy(true);
    try {
      await deleteMyCompanyReviews(companyId);
      setMine([]);
      setMessage("Your reviews for this company were deleted.");
    } catch {
      setMessage("Could not delete your reviews. Try again.");
    } finally {
      setBusy(false);
    }
  }
  async function report(reviewId: number, reason: ReviewReportReason) {
    try {
      await reportCompanyReview(reviewId, reason);
      setReported((current) => new Set(current).add(reviewId));
    } catch {
      setMessage("Could not send the report. Try again.");
    }
  }
  const enough = !summary.thin && summary.overall != null;
  return (
    <Card>
      <CardTitle>Employee reviews</CardTitle>
      {enough ? (
        <div className="mt-4">
          <p className="text-2xl font-bold">{summary.overall?.toFixed(1)} <span className="text-sm font-normal text-muted-foreground">of 5 from {summary.count} reviews</span></p>
          <dl className="mt-3 grid gap-2 sm:grid-cols-5">
            {RATINGS.map(([key, label]) => (
              <div key={key} className="rounded-lg border p-2 text-sm"><dt className="text-xs text-muted-foreground">{label}</dt><dd className="font-semibold">{summary.ratings?.[key.replace("rating_", "")]?.toFixed(1) ?? "n/a"}</dd></div>
            ))}
          </dl>
          {summary.interview_count ? <p className="mt-2 text-sm">Interview experience: {summary.interview_rating?.toFixed(1) ?? "n/a"} of 5 ({summary.interview_count} reports)</p> : null}
        </div>
      ) : (
        <p className="mt-3 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">Not enough reviews yet ({summary.count} of {minCount}). Ratings and review text appear once {minCount} people have reviewed this company, so no one can be identified.</p>
      )}
      {enough && reviews && reviews.items.length > 0 ? (
        <ul className="mt-4 space-y-3">
          {reviews.items.map((review) => (
            <li key={review.id} className="rounded-lg border p-3 text-sm">
              <p className="text-xs text-muted-foreground">{review.relationship === "employed" ? "Current employee" : review.relationship === "former" ? "Former employee" : "Interviewed"}, {review.year}</p>
              {review.pros ? <p className="mt-1"><span className="font-semibold">Pros:</span> {review.pros}</p> : null}
              {review.cons ? <p className="mt-1"><span className="font-semibold">Cons:</span> {review.cons}</p> : null}
              {review.interview_notes ? <p className="mt-1"><span className="font-semibold">Interview:</span> {review.interview_notes}</p> : null}
              {signedIn ? (
                reported.has(review.id) ? <p className="mt-2 text-xs text-muted-foreground">Reported. Thank you.</p> : (
                  <label className="mt-2 block text-xs text-muted-foreground">
                    <span className="sr-only">Report this review</span>
                    <select defaultValue="" onChange={(event) => event.target.value && report(review.id, event.target.value as ReviewReportReason)} className="rounded border bg-white px-1 py-0.5 text-xs">
                      <option value="">Report…</option>
                      {REPORT_REASONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                    </select>
                  </label>
                )
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
      <div className="mt-6 border-t pt-4">
        <h3 className="font-semibold">Write a review</h3>
        {!signedIn && !auth.loading ? <p className="mt-2 text-sm">Please <Link className="font-semibold text-primary hover:underline" href="/login">sign in</Link> as a job seeker to review this company.</p> : null}
        {signedIn && !isSeeker ? <p className="mt-2 text-sm text-muted-foreground">Reviews can be written by job seeker accounts.</p> : null}
        {isSeeker ? (
          <form onSubmit={submit} className="mt-3 space-y-3">
            <p className="rounded-lg bg-indigo-50 p-3 text-sm text-indigo-900">Never include names or contact details. Reviews with emails, phone numbers, links or @handles are rejected.</p>
            <label className="block text-xs font-medium text-muted-foreground">Your relationship
              <select className={field} value={relationship} onChange={(event) => setRelationship(event.target.value as typeof relationship)}>{RELATIONSHIPS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select>
            </label>
            <div className="grid gap-3 sm:grid-cols-5">
              {RATINGS.map(([key, label]) => (
                <label key={key} className="text-xs font-medium text-muted-foreground">{label}
                  <select className={field} value={ratings[key]} onChange={(event) => setRatings({ ...ratings, [key]: Number(event.target.value) })}>{[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n}</option>)}</select>
                </label>
              ))}
            </div>
            {relationship === "interviewed" ? (
              <label className="block text-xs font-medium text-muted-foreground">Interview experience (optional)
                <select className={field} value={interview} onChange={(event) => setInterview(event.target.value)}><option value="">Skip</option>{[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n}</option>)}</select>
              </label>
            ) : null}
            <label className="block text-xs font-medium text-muted-foreground">Pros (optional)<textarea className={field} rows={2} maxLength={1000} value={pros} onChange={(event) => setPros(event.target.value)} /></label>
            <label className="block text-xs font-medium text-muted-foreground">Cons (optional)<textarea className={field} rows={2} maxLength={1000} value={cons} onChange={(event) => setCons(event.target.value)} /></label>
            <label className="block text-xs font-medium text-muted-foreground">Interview notes (optional)<textarea className={field} rows={2} maxLength={1000} value={notes} onChange={(event) => setNotes(event.target.value)} /></label>
            <div className="flex flex-wrap items-center gap-3">
              <button type="submit" disabled={busy} className="rounded-md bg-primary px-4 py-1.5 text-sm font-semibold text-primary-foreground disabled:opacity-60">Submit review</button>
              {mine.length > 0 ? <button type="button" disabled={busy} onClick={removeMine} className="rounded-md border px-3 py-1.5 text-sm">Delete my reviews ({mine.length})</button> : null}
            </div>
          </form>
        ) : null}
        {message ? <p role="status" className="mt-3 text-sm">{message}</p> : null}
      </div>
    </Card>
  );
}
