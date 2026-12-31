"use client";
import Link from "next/link";
import { clampPercent } from "@skillradar/shared";
import type { CareerGraphNode, FitFeedbackItem } from "@/lib/api";
import { FitFeedback } from "@/components/jobs/fit-feedback";
const LEVEL_NAME: Record<CareerGraphNode["kind"], string> = { profile: "Profile", role: "Role", location: "Location", company: "Company", job: "Job" };
const buttonClass = "rounded-md border px-2.5 py-1 text-xs font-semibold hover:bg-muted";
/** Whole-number fit, or a plain note when there is no resume to measure against. */
export function FitText({ fit }: { fit: number | null | undefined }) {
  if (fit === null || fit === undefined) return <span className="text-muted-foreground">No fit yet</span>;
  return <span className="font-semibold">{clampPercent(fit)}% fit</span>;
}
export function Flags({ flags }: { flags: string[] }) {
  return <>{flags.map((flag) => <span key={flag} className="mr-1 rounded-full bg-warning/10 px-2 py-0.5 text-xs font-medium text-warning ring-1 ring-warning/30">{flag}</span>)}</>;
}
/** The ranked rows of the current level. Same data as the graph, as a table. */
export function CareerList({ rows, canChoose, onChoose, feedback = {} }: { rows: CareerGraphNode[]; canChoose: boolean; onChoose: (node: CareerGraphNode) => void; feedback?: Record<string, FitFeedbackItem> }) {
  if (rows.length === 0) return <p className="text-sm text-muted-foreground">Nothing to show at this step.</p>;
  const kind = rows[0]!.kind;
  return (
    <div className="overflow-x-auto rounded-lg border">
      <table className="w-full text-left text-sm">
        <caption className="sr-only">{LEVEL_NAME[kind]} choices, best first</caption>
        <thead className="bg-muted text-xs uppercase text-muted-foreground">
          <tr><th scope="col" className="px-3 py-2">{LEVEL_NAME[kind]}</th><th scope="col" className="px-3 py-2">Fit</th><th scope="col" className="px-3 py-2">Open roles</th><th scope="col" className="px-3 py-2">Notes</th><th scope="col" className="px-3 py-2"><span className="sr-only">Action</span></th></tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} className="border-t align-top">
              <th scope="row" className="px-3 py-2 font-medium">{row.label}{row.detail ? <span className="block text-xs font-normal text-muted-foreground">{row.detail}</span> : null}</th>
              <td className="px-3 py-2"><FitText fit={row.fit} /></td>
              <td className="px-3 py-2">{row.open_jobs ?? ""}</td>
              <td className="px-3 py-2"><Flags flags={row.flags} />{row.why ? <span className="text-xs text-muted-foreground">{row.why}</span> : null}{row.kind === "job" && row.fit != null ? <div className="mt-2"><FitFeedback jobId={Number(row.id)} initial={feedback[row.id] ?? null} /></div> : null}</td>
              <td className="px-3 py-2 text-right">
                {row.kind === "job" && row.href ? <Link className={buttonClass} href={row.href}>Open job</Link> : null}
                {canChoose && row.kind !== "job" ? <button type="button" className={buttonClass} onClick={() => onChoose(row)}>Explore {row.label}</button> : null}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
