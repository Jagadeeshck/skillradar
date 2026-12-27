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

export type InsightsOverview = Schemas["InsightsOverview"];
export type DataStatus = Schemas["DataStatus"];
export type Attribution = Schemas["Attribution"];
export type CountShare = Schemas["CountShare"];
export type TrendResponse = Schemas["TrendResponse"];
export type TrendItem = Schemas["TrendItem"];
export type InsightJob = Schemas["InsightJob"];
export type InsightJobList = Schemas["InsightJobList"];
export type SalaryResponse = Schemas["SalaryResponse"];
export type SalaryItem = Schemas["SalaryItem"];
export type TopCompaniesResponse = Schemas["TopCompaniesResponse"];
export type TopCompany = Schemas["TopCompany"];
export type SkillDemandResponse = Schemas["SkillDemandResponse"];
export type SkillDemandItem = Schemas["SkillDemandItem"];
export type LearningResourceRead = Schemas["LearningResourceRead"];
/** Fields with server defaults are optional for callers. */
export type StudyPlanCreate = Partial<Schemas["StudyPlanCreate"]>;
export type StudyPlanRead = Schemas["StudyPlanRead"];
export type StudyPlanBody = Schemas["StudyPlanBody"];
export type StudyPlanWeek = Schemas["StudyPlanWeek"];
export type StudyPlanItem = Schemas["StudyPlanItem"];
export type SpellVariant = Schemas["SpellcheckRequest"]["variant"];
export type SpellIssueRead = Schemas["SpellIssueRead"];
export type SpellcheckResponse = Schemas["SpellcheckResponse"];
export type AtsCheckResponse = Schemas["AtsCheckResponse"];
export type AtsCheckItem = Schemas["AtsCheckItem"];
export type AtsKeyword = Schemas["AtsKeyword"];
export type CompletenessResponse = Schemas["CompletenessResponse"];
export type CompletenessItem = Schemas["CompletenessItem"];
export type ResumeContent = Schemas["ResumeContent"];
export type ResumeDocumentRead = Schemas["ResumeDocumentRead"];
export type ResumeDocumentFromProfile = Schemas["ResumeDocumentFromProfile"];
export type ResumeDocumentPatch = Schemas["ResumeDocumentPatch"];
export type ResumeDocumentUpdated = Schemas["ResumeDocumentUpdated"];
export type ResumeContentFlag = Schemas["ResumeContentFlag"];
/** Fields with server defaults are optional for callers. */
export type RewriteSuggestionCreate = Partial<Schemas["RewriteSuggestionCreate"]>;
export type RewriteSuggestionRead = Schemas["RewriteSuggestionRead"];
export type RewriteSuggestionsResponse = Schemas["RewriteSuggestionsResponse"];
export type RewriteAcceptResponse = Schemas["RewriteAcceptResponse"];
export type RewriteTip = Schemas["RewriteTip"];
export type GuardrailInfo = Schemas["GuardrailInfo"];
