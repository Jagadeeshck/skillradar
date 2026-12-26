import type { AlertCriteria } from "@skillradar/shared";
export type AlertForm = {
  keyword: string;
  skills: string;
  role_family: string;
  country: string;
  city: string;
  remote_policy: string;
  min_match_score: string;
  min_skillradar_score: string;
};
export const EMPTY_ALERT_FORM: AlertForm = {
  keyword: "",
  skills: "",
  role_family: "",
  country: "",
  city: "",
  remote_policy: "",
  min_match_score: "",
  min_skillradar_score: "",
};
/** Builds the API criteria from the form, dropping empty fields. Match score is entered as a percentage (0-100). */
export function toCriteria(form: AlertForm): AlertCriteria {
  const criteria: AlertCriteria = {};
  for (const key of ["keyword", "role_family", "country", "city", "remote_policy"] as const) {
    const value = form[key].trim();
    if (value) criteria[key] = value;
  }
  const skills = form.skills.split(",").map((skill) => skill.trim()).filter(Boolean);
  if (skills.length) criteria.skills = skills;
  const match = parseFloat(form.min_match_score);
  if (Number.isFinite(match)) criteria.min_match_score = Math.min(Math.max(match, 0), 100) / 100;
  const radar = parseFloat(form.min_skillradar_score);
  if (Number.isFinite(radar)) criteria.min_skillradar_score = Math.min(Math.max(Math.round(radar), 0), 100);
  return criteria;
}
/** An alert needs a name and at least one criterion. Returns an error message or null. */
export function validateAlert(name: string, criteria: AlertCriteria): string | null {
  if (!name.trim()) return "Give the alert a name.";
  if (Object.keys(criteria).length === 0) return "Add at least one criterion.";
  return null;
}
