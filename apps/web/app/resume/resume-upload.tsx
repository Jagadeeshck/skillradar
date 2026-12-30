"use client";

import Link from "next/link";
import { useState } from "react";

import { analyseResume, getJobRecommendations, seedSampleJobs, type JobRecommendation, type ResumeProfile } from "@/lib/api";
import { fileSizeBucket, trackEvent } from "@/lib/telemetry";
import { fractionToPercent } from "@skillradar/shared";

const EMPTY_RECOMMENDATIONS_MESSAGE = "Resume analysed successfully, but no open jobs are loaded yet.";
const isDevelopment = process.env.NODE_ENV !== "production";

export function ResumeUpload() {
  const [file, setFile] = useState<File | null>(null);
  const [profile, setProfile] = useState<ResumeProfile | null>(null);
  const [recommendations, setRecommendations] = useState<JobRecommendation[]>([]);
  const [recommendationMessage, setRecommendationMessage] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isSeeding, setIsSeeding] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function loadRecommendations(resumeProfileId: number) {
    const matches = await getJobRecommendations(resumeProfileId);
    const recommendationList = matches.recommendations ?? [];
    setRecommendations(recommendationList);
    setRecommendationMessage(matches.message);
    void trackEvent("recommendations.viewed", { recommendation_count: recommendationList.length }, "/resume");
    void trackEvent("resume.analysis.viewed", { recommendation_count: recommendationList.length }, "/resume");
  }

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) {
      setError("Choose a PDF, DOCX, or TXT resume first.");
      return;
    }
    setIsLoading(true);
    setError(null);
    setRecommendations([]);
    setRecommendationMessage(null);
    const fileMetadata = {
      file_type: file.name.split(".").pop()?.toLowerCase() ?? file.type,
      file_size_bucket: fileSizeBucket(file.size),
    };
    void trackEvent("resume.upload.started", fileMetadata, "/resume");
    try {
      const analysis = await analyseResume(file);
      setProfile(analysis.profile);
      void trackEvent("resume.upload.completed", { ...fileMetadata, skills_count: analysis.extracted_skills.length }, "/resume");
      await loadRecommendations(analysis.profile.id);
    } catch (err) {
      void trackEvent("resume.upload.failed", fileMetadata, "/resume");
      setError(err instanceof Error ? err.message : "Resume analysis failed.");
    } finally {
      setIsLoading(false);
    }
  }

  async function onLoadSampleJobs() {
    if (!profile) return;
    setIsSeeding(true);
    setError(null);
    try {
      await seedSampleJobs();
      await loadRecommendations(profile.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load sample jobs.");
    } finally {
      setIsSeeding(false);
    }
  }

  const showEmptyRecommendations = profile && recommendations.length === 0 && !isLoading;

  return (
    <div className="space-y-6">
      <form onSubmit={onSubmit} className="rounded-xl border border-dashed p-8 text-center">
        <p className="font-medium">Upload PDF, DOCX, or text resume</p>
        <p className="mt-2 text-sm text-muted-foreground">Local MVP stores extracted resume data only in your local development database.</p>
        {/* TODO: Add explicit user consent capture before upload in production. */}
        <input
          className="mt-5 block w-full cursor-pointer rounded-lg border bg-background p-2 text-sm"
          type="file"
          accept=".pdf,.docx,.txt,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain"
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
        />
        <button className="mt-5 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground disabled:opacity-60" disabled={isLoading}>
          {isLoading ? "Analysing…" : "Analyse resume"}
        </button>
        {error ? <p className="mt-4 text-sm font-medium text-red-600">{error}</p> : null}
      </form>

      {profile ? (
        <section className="grid gap-4 lg:grid-cols-[1fr_1fr]">
          <div className="rounded-xl border bg-card p-6">
            <h2 className="text-xl font-semibold">Extracted profile</h2>
            <dl className="mt-4 space-y-3 text-sm">
              <div>
                <dt className="font-medium">Resume profile ID</dt>
                <dd className="text-muted-foreground">{profile.id}</dd>
              </div>
              <div>
                <dt className="font-medium">Parser</dt>
                <dd className="text-muted-foreground">{profile.parser ?? "Not recorded"}</dd>
              </div>
              <div>
                <dt className="font-medium">Years of experience</dt>
                <dd className="text-muted-foreground">{profile.years_experience ?? "Not detected"}</dd>
              </div>
              <div>
                <dt className="font-medium">Seniority</dt>
                <dd className="text-muted-foreground">{profile.seniority ?? "Not detected"}</dd>
              </div>
              <div>
                <dt className="font-medium">Likely role families</dt>
                <dd className="text-muted-foreground">{profile.target_roles?.length ? profile.target_roles.join(", ") : "No likely role family detected"}</dd>
              </div>
            </dl>
            <p className="mt-4 rounded-lg bg-muted p-4 text-sm leading-6 text-muted-foreground">{profile.summary}</p>
          </div>

          <div className="rounded-xl border bg-card p-6">
            <h2 className="text-xl font-semibold">Extracted skills</h2>
            <div className="mt-4 flex flex-wrap gap-2">
              {(profile.extracted_skills ?? []).map((skill) => (
                <span key={skill} className="rounded-full bg-muted px-3 py-1 text-sm font-medium">
                  {skill}
                </span>
              ))}
              {!profile.extracted_skills?.length ? <p className="text-sm text-muted-foreground">No taxonomy skills detected.</p> : null}
            </div>
          </div>
        </section>
      ) : null}

      {showEmptyRecommendations ? (
        <section className="rounded-xl border bg-card p-6">
          <h2 className="text-xl font-semibold">Recommended jobs</h2>
          <div className="mt-4 rounded-lg border border-dashed p-5">
            <p className="font-medium">{EMPTY_RECOMMENDATIONS_MESSAGE}</p>
            <p className="mt-2 text-sm text-muted-foreground">Run <code className="rounded-sm bg-muted px-1 py-0.5">make seed</code> or <code className="rounded-sm bg-muted px-1 py-0.5">make demo</code>, then analyse again.</p>
            {recommendationMessage ? <p className="mt-2 text-sm text-muted-foreground">{recommendationMessage}</p> : null}
            <div className="mt-4 flex flex-wrap items-center gap-3">
              <Link className="text-sm font-semibold text-primary hover:underline" href="/jobs">
                View jobs
              </Link>
              {isDevelopment ? (
                <button
                  className="rounded-lg border px-4 py-2 text-sm font-semibold disabled:opacity-60"
                  type="button"
                  disabled={isSeeding}
                  onClick={onLoadSampleJobs}
                >
                  {isSeeding ? "Loading sample jobs…" : "Load sample jobs"}
                </button>
              ) : null}
            </div>
          </div>
        </section>
      ) : null}

      {recommendations.length ? (
        <section className="rounded-xl border bg-card p-6">
          <h2 className="text-xl font-semibold">Recommended jobs</h2>
          <div className="mt-4 space-y-4">
            {recommendations.map((recommendation) => (
              <article key={recommendation.id} className="rounded-lg border p-4">
                <div className="flex flex-col gap-2 md:flex-row md:items-start md:justify-between">
                  <div>
                    <Link className="text-lg font-semibold text-primary hover:underline" href={`/jobs/${recommendation.job_id}`} onClick={() => void trackEvent("recommendation.clicked", { recommendation_id: recommendation.id, match_score_bucket: Math.round(recommendation.match_score * 10) * 10 }, "/resume")}>
                      {recommendation.job?.title ?? `Job #${recommendation.job_id}`}
                    </Link>
                    <p className="text-sm text-muted-foreground">{recommendation.job?.company?.name ?? "Unknown company"}</p>
                  </div>
                  <div className="rounded-full bg-primary px-3 py-1 text-sm font-semibold text-primary-foreground">
                    {fractionToPercent(recommendation.match_score)}% match
                  </div>
                </div>
                <p className="mt-3 text-sm text-muted-foreground">{recommendation.match_summary}</p>
                {recommendation.missing_skills?.length ? (
                  <p className="mt-3 text-sm"><span className="font-medium">Missing skills:</span> {recommendation.missing_skills.join(", ")}</p>
                ) : null}
                <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-muted-foreground">
                  {(recommendation.recommended_actions ?? []).map((action) => (
                    <li key={action}>{action}</li>
                  ))}
                </ul>
              </article>
            ))}
          </div>
        </section>
      ) : null}
    </div>
  );
}
