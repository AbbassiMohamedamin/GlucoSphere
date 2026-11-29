/** Shapes returned by the API. Mirrors backend/app/schemas. */

export type Role = "patient" | "clinician" | "admin";
export type Tier = "lifestyle" | "clinical";
export type Band = "low" | "moderate" | "high";
export type Tone = "neutral" | "good" | "warn" | "bad";

export interface User {
  id: string;
  email: string;
  first_name: string;
  last_name: string;
  role: Role;
  initials: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: "bearer";
  expires_in: number;
}

export interface Question {
  code: string;
  text: string;
  topic: string;
  answer_type: "single" | "multi" | "number" | "text";
  options: string[];
  unit: string | null;
  minimum: number | null;
  maximum: number | null;
  help_text: string | null;
  information_value: number;
  need: number;
  is_new: boolean;
}

export interface NextQuestions {
  /** Which engine ordered them; "postgres" means the graph was unreachable. */
  source: "graph" | "postgres";
  questions: Question[];
}

export interface Fact {
  code: string;
  topic: string;
  question: string;
  answer: string;
  unit: string | null;
  answered_at: string;
  stale: boolean;
}

export interface Completeness {
  weighted: number;
  answered_count: number;
  total_count: number;
  label: string;
}

export interface Driver {
  feature: string;
  shap: number;
  direction: "increases" | "decreases" | "unknown";
  rank: number;
  method?: string | null;
}

export interface Risk {
  id: string | null;
  tier: Tier;
  probability: number;
  threshold: number;
  label: number;
  band: Band;
  drivers: Driver[];
  missing_features: string[];
  model_version: string | null;
  created_at: string | null;
}

export interface Assessment {
  lifestyle: Risk | null;
  clinical: Risk | null;
  completeness: Completeness;
  clinical_locked: boolean;
  clinical_unlock_hint: string;
}

export interface TimelinePoint {
  id: string;
  at: string;
  probability: number;
  threshold: number;
  band: Band;
  drivers: Driver[];
  completeness: number;
  trigger: string | null;
}

export interface AnswerResponse {
  answer_id: string;
  assessment: Assessment;
  next_questions: Question[];
}

export interface Scan {
  id: string;
  predicted_class: string;
  label: string | null;
  severity: number;
  confidence: number;
  probabilities: number[];
  class_names: string[];
  expected_severity: number;
  tta_used: boolean;
  created_at: string;
  has_gradcam: boolean;
}

export interface ScanExplanation {
  stage_code: string;
  stage_name: string | null;
  severity: number | null;
  what_it_means: string | null;
  confidence: number | null;
  next_stage: string | null;
  next_stage_description: string | null;
  typical_onset_years: number | null;
  your_drivers: Array<{
    code?: string;
    factor: string;
    modifiable: boolean;
    strength: number;
  }>;
  what_you_can_do: Array<{ code: string; name: string; category: string }>;
  disclaimer: string;
}

export interface Report {
  id: string;
  kind: "form" | "pdf";
  report_date: string | null;
  doctor: string | null;
  hba1c: number | null;
  fasting_glucose: number | null;
  systolic_bp: number | null;
  diastolic_bp: number | null;
  weight_kg: number | null;
  created_at: string;
  has_pdf: boolean;
}

export interface Kpi {
  key: string;
  label: string;
  value: string;
  detail: string | null;
  tone: Tone;
  progress: number | null;
}

export interface Notification {
  id: string;
  kind: string;
  title: string;
  body: string | null;
  payload: Record<string, unknown>;
  at?: string;
  created_at?: string;
  read_at?: string | null;
}

export interface Dashboard {
  greeting: string;
  kpis: Kpi[];
  risk: Assessment;
  timeline: TimelinePoint[];
  glucose_today: Array<{ at: string; value: number; context: string | null }>;
  unread_questions: number;
  notifications: Notification[];
  latest_scan: Scan | null;
  news: Array<{
    id: string;
    slug: string;
    title: string;
    category: string;
    published_at: string;
    author: string;
    image_url: string | null;
  }>;
  forum: Array<{
    id: string; title: string; category: string; reply_count: number;
    image_url: string | null;
  }>;
  tip: string | null;
}

export interface Cohort {
  available: boolean;
  cohort_size: number;
  minimum_cohort_size: number | null;
  reason: string | null;
  my_probability: number | null;
  cohort_mean: number | null;
  delta: number | null;
  shared_factors: CohortFactor[];
  cohort_only_factors: CohortFactor[];
}

export interface CohortFactor {
  code: string;
  name: string;
  category: string;
  modifiable: boolean;
  cohort_share: number;
  you_have_it: boolean;
}

export interface Recommendation {
  code: string;
  name: string;
  category: string;
  effort: "low" | "medium" | "high";
  description: string | null;
  evidence_level: string | null;
  expected_effect: number | null;
  because_of: string;
  because_of_name: string;
  your_value: number | null;
  from_features: string[];
  content: Array<{ id: string; kind: string; title: string; slug: string }>;
  /** The graph path behind the suggestion, for the UI to render verbatim. */
  trace: string[];
  priority: number;
}

export interface RiskFactor {
  code: string;
  name: string;
  category: string;
  modifiable: boolean;
  description: string | null;
  value: number | null;
  derived_from: string | null;
}

export interface AssistantReply {
  intent: string;
  text: string;
  sources: Array<{ type: string; name: string }>;
  disclaimer: string;
}

export interface NewsArticle {
  id: string;
  slug: string;
  title: string;
  category: string;
  summary: string;
  author: string;
  published_at: string;
  body?: string;
  image_url: string | null;
  image_credit: string | null;
  read_minutes: number;
}

export interface Topic {
  id: string;
  title: string;
  category: string;
  body: string;
  reply_count: number;
  last_activity_at: string | null;
  created_at: string;
  author_name: string | null;
  image_url: string | null;
  is_mine: boolean;
}

export interface Post {
  id: string;
  body: string;
  like_count: number;
  created_at: string;
  parent_id: string | null;
  author_name: string | null;
  liked_by_me: boolean;
  image_url: string | null;
  is_mine: boolean;
}

export interface QuizQuestion {
  id: string;
  prompt: string;
  options: string[];
  category: string;
}

export interface QuizResult {
  score: number;
  total: number;
  streak_days: number;
  best_streak: number;
  details: Array<{
    question_id: string;
    prompt: string;
    chosen_index: number;
    correct_index: number;
    correct: boolean;
    explanation: string;
  }>;
}

export interface LeaderboardRow {
  rank: number;
  name: string;
  score: number;
  is_me: boolean;
}

export interface BankQuestion {
  id: string;
  code: string;
  text: string;
  topic: string;
  answer_type: string;
  tier: string;
  feature: string | null;
  options: Array<{ label: string; value: unknown }>;
  unit: string | null;
  minimum: number | null;
  maximum: number | null;
  ttl_days: number | null;
  information_value: number;
  information_value_source: string | null;
  help_text: string | null;
  is_active: boolean;
  alert_on_publish: boolean;
  answered_count: number;
}

export interface PatientSummary {
  profile_id: string;
  name: string;
  email: string;
  risk_band: Band | null;
  latest_probability: number | null;
  completeness: number;
  last_activity: string | null;
  latest_scan_class: string | null;
}

export interface ModelInfo {
  loaded: boolean;
  error?: string | null;
  threshold?: number;
  roc_auc?: number;
  f1?: number;
  trained_at?: string | null;
  excludes_labs?: boolean;
  n_features?: number;
  caveat?: string;
}

export interface QuizCheck {
  correct: boolean;
  correct_index: number;
  explanation: string;
  /** One reason per option (AI rounds); null for reviewed-bank questions. */
  option_explanations: string[] | null;
  twist: string | null;
  source: "ai" | "bank";
  is_plot_twist: boolean;
}

export interface RoundQuestion {
  id: string;
  prompt: string;
  options: string[];
  category: string;
  kind: "choice" | "myth";
  difficulty: string | null;
  image_url: string | null;
  is_plot_twist: boolean;
  source: "ai" | "bank";
}

export interface QuizRound {
  engine: "ai" | "bank";
  theme: string;
  difficulty: string;
  questions: RoundQuestion[];
}

export interface QuizThemes {
  ai: boolean;
  themes: Array<{ key: string; label: string; icon: string }>;
  difficulties: string[];
}

export interface AdminQuiz {
  id: string;
  prompt: string;
  options: string[];
  correct_index: number;
  explanation: string;
  category: string;
}

// --- explainable AI ----------------------------------------------------------

export interface ExplainDriver {
  feature: string;
  label: string;
  direction: "increases" | "decreases" | "unknown";
  /** 0..1, relative to the strongest driver. Not percentage points. */
  strength: number;
  value: string | null;
  answered: boolean;
  derived_from: string[];
  modifiable: boolean;
}

export interface ExplainSuggestion {
  feature: string;
  label: string;
  action: string;
  current: string | null;
  target: number;
  after: number;
  change: number;
}

export interface SimulatorLever {
  feature: string;
  label: string;
  kind: "number" | "yesno";
  unit: string;
  min: number;
  max: number;
  step: number;
  healthy: "down" | "up" | "yes" | "no";
  current: number | null;
  answered: boolean;
}

export interface Explanation {
  probability: number;
  threshold: number;
  band: Band;
  base_rate: number;
  method: "shap" | "importance";
  drivers: ExplainDriver[];
  suggestions: ExplainSuggestion[];
  combined: { after: number; change: number; count: number } | null;
  confounded: Array<{ feature: string; label: string }>;
  simulator: SimulatorLever[];
  missing: string[];
  global_importance: Array<{ feature: string; label: string; value: number }>;
  model: {
    name: string;
    kind: string;
    data: string;
    target: string;
    inputs: string;
    auc: number | null;
    recall: number;
    precision: number;
    threshold: number;
    trained_at: string | null;
    explainer: string;
    limits: string[];
  };
}

export interface WhatIf {
  before: number;
  after: number;
  change: number;
  band: Band;
  threshold: number;
}
