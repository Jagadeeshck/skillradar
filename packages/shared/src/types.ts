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
