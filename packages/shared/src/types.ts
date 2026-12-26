import type { components } from "./generated/schema";

export type Schemas = components["schemas"];
export type JobRead = Schemas["JobRead"];
export type JobSkillRead = Schemas["JobSkillRead"];
export type DashboardStats = Schemas["DashboardStats"];
export type UserRead = Schemas["UserRead"];
export type UserCreate = Schemas["UserCreate"];
export type ResumeProfileRead = Schemas["ResumeProfileRead"];
export type ResumeAnalyseResponse = Schemas["ResumeAnalyseResponse"];
export type JobRecommendationRead = Schemas["JobRecommendationRead"];
export type JobRecommendationRequest = Schemas["JobRecommendationRequest"];
export type JobRecommendationResponse = Schemas["JobRecommendationResponse"];
/** Roles a user may request when signing up (never admin). */
export type SignupRole = UserCreate["role"];
/** Every role stored on a user, including admin. */
export type UserRole = UserRead["role"];
export type IngestionRunRead = Schemas["IngestionRunRead"];
export type IngestionRunCreate = Schemas["IngestionRunCreate"];
export type JobMatchResponse = Schemas["JobMatchResponse"];
export type MatchSkill = Schemas["MatchSkill"];
export type ActionPlanItem = Schemas["ActionPlanItem"];
export type ApplicationStatus = Schemas["ApplicationCreate"]["status"];
/** Fields with server defaults are optional for callers. */
export type ApplicationCreate = Omit<Schemas["ApplicationCreate"], "status" | "notes"> & Partial<Pick<Schemas["ApplicationCreate"], "status" | "notes">>;
export type ApplicationUpdate = Schemas["ApplicationUpdate"];
export type ApplicationRead = Schemas["ApplicationRead"];
export type ApplicationDetail = Schemas["ApplicationDetail"];
export type AlertCriteria = Schemas["AlertCriteria"];
export type JobAlertCreate = Omit<Schemas["JobAlertCreate"], "is_active"> & Partial<Pick<Schemas["JobAlertCreate"], "is_active">>;
export type JobAlertUpdate = Schemas["JobAlertUpdate"];
export type JobAlertRead = Schemas["JobAlertRead"];
export type AlertRunResponse = Schemas["AlertRunResponse"];
export type NotificationRead = Schemas["NotificationRead"];
export type UnreadCountResponse = Schemas["UnreadCountResponse"];
export type MarkAllReadResponse = Schemas["MarkAllReadResponse"];
/** Fields with server defaults are optional for callers. */
export type CandidateSearchRequest = Partial<Schemas["CandidateSearchRequest"]>;
export type CandidateSearchResponse = Schemas["CandidateSearchResponse"];
export type CandidateSearchHit = Schemas["CandidateSearchHit"];
export type FacetBucket = Schemas["FacetBucket"];
export type SavedSearchCreate = Omit<Schemas["SavedSearchCreate"], "request"> & { request: CandidateSearchRequest };
export type SavedSearchRead = Schemas["SavedSearchRead"];
