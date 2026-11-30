/** TanStack Query hooks, one place per API domain. */

import {
  useMutation,
  useQuery,
  useQueryClient,
  type UseQueryOptions,
} from "@tanstack/react-query";

import { api } from "./client";
import type {
  AdminQuiz,
  AnswerResponse,
  Assessment,
  AssistantReply,
  BankQuestion,
  Cohort,
  Completeness,
  Dashboard,
  Fact,
  LeaderboardRow,
  ModelInfo,
  NewsArticle,
  NextQuestions,
  Notification,
  PatientSummary,
  Question,
  Post,
  QuizCheck,
  QuizQuestion,
  QuizResult,
  Recommendation,
  Report,
  RiskFactor,
  Scan,
  ScanExplanation,
  TimelinePoint,
  Topic,
  User,
  Explanation,
  WhatIf,
  QuizRound,
  QuizThemes,
} from "./types";

/** Everything that changes when an answer is submitted. */
const RISK_KEYS = [
  ["dashboard"],
  ["risk", "explain"],
  ["assessment"],
  ["timeline"],
  ["questions", "next"],
  ["questions", "completeness"],
  ["questions", "facts"],
  ["insights", "recommendations"],
  ["insights", "factors"],
  ["insights", "cohort"],
];

function useInvalidateRisk() {
  const client = useQueryClient();
  return () => {
    for (const key of RISK_KEYS) {
      void client.invalidateQueries({ queryKey: key });
    }
  };
}

// --- profile ---------------------------------------------------------------

export function useMe(options?: Partial<UseQueryOptions<User>>) {
  return useQuery({
    queryKey: ["me"],
    queryFn: () => api.get<User>("/auth/me"),
    retry: false,
    ...options,
  });
}

export interface ProfileEnvelope {
  user: User;
  profile: {
    id: string;
    diabetes_type: string | null;
    monitoring: string | null;
    treatment: string | null;
    risk_band: string | null;
  };
  completeness: Completeness;
  feature_values: Record<string, number>;
  missing_features: string[];
}

export function useProfile() {
  return useQuery({
    queryKey: ["profile"],
    queryFn: () => api.get<ProfileEnvelope>("/profile"),
  });
}

export function useUpdateProfile() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => api.patch("/profile", body),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["profile"] });
    },
  });
}

export function useNotifications(unreadOnly = true) {
  return useQuery({
    queryKey: ["notifications", unreadOnly],
    queryFn: () =>
      api.get<Notification[]>(`/profile/notifications?unread_only=${unreadOnly}`),
  });
}

export function useMarkNotificationRead() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.post(`/notifications/${id}/read`),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["notifications"] });
      void client.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
}

// --- dashboard and risk ----------------------------------------------------

export function useDashboard() {
  return useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api.get<Dashboard>("/dashboard"),
  });
}

export function useAssessment() {
  return useQuery({
    queryKey: ["assessment"],
    queryFn: () => api.get<Assessment>("/assessments/current"),
  });
}

export function useTimeline(tier = "lifestyle", days = 180) {
  return useQuery({
    queryKey: ["timeline", tier, days],
    queryFn: () =>
      api.get<TimelinePoint[]>(
        `/assessments/timeline?tier=${tier}&days=${days}`,
      ),
  });
}

export function useModels() {
  return useQuery({
    queryKey: ["models"],
    queryFn: () =>
      api.get<Record<string, ModelInfo>>("/assessments/models"),
    staleTime: 1000 * 60 * 30,
  });
}

export function useAddGlucose() {
  const invalidate = useInvalidateRisk();
  return useMutation({
    mutationFn: (body: { value_mg_dl: number; context?: string }) =>
      api.post("/glucose", body),
    onSuccess: invalidate,
  });
}

// --- questions -------------------------------------------------------------

export function useNextQuestions(limit = 3) {
  return useQuery({
    queryKey: ["questions", "next", limit],
    queryFn: () => api.get<NextQuestions>(`/questions/next?limit=${limit}`),
  });
}

export function useCompleteness() {
  return useQuery({
    queryKey: ["questions", "completeness"],
    queryFn: () => api.get<Completeness>("/questions/completeness"),
  });
}

export function useFacts() {
  return useQuery({
    queryKey: ["questions", "facts"],
    queryFn: () => api.get<Fact[]>("/questions/facts"),
  });
}

export function useAnswerQuestion() {
  const invalidate = useInvalidateRisk();
  return useMutation({
    mutationFn: ({ code, value }: { code: string; value: unknown }) =>
      api.post<AnswerResponse>(`/questions/${code}/answer`, { value }),
    onSuccess: invalidate,
  });
}

// --- retinopathy -----------------------------------------------------------

export function useScans() {
  return useQuery({
    queryKey: ["scans"],
    queryFn: () => api.get<Scan[]>("/scans"),
  });
}

export function useUploadScan() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ file, tta }: { file: File; tta?: boolean }) => {
      const form = new FormData();
      form.append("file", file);
      const query = tta ? "?tta=true" : "";
      return api.post<Scan>(`/scans${query}`, form);
    },
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["scans"] });
      void client.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
}

export function useScanExplanation(scanId: string | null) {
  return useQuery({
    queryKey: ["scans", scanId, "explain"],
    queryFn: () => api.get<ScanExplanation>(`/scans/${scanId}/explain`),
    enabled: Boolean(scanId),
  });
}

// --- reports ---------------------------------------------------------------

export function useReports() {
  return useQuery({
    queryKey: ["reports"],
    queryFn: () => api.get<Report[]>("/reports"),
  });
}

export function useSaveReport() {
  const invalidate = useInvalidateRisk();
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      api.post<Report>("/reports", body),
    onSuccess: () => {
      invalidate();
      void client.invalidateQueries({ queryKey: ["reports"] });
    },
  });
}

export function useUploadReportPdf() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (file: File) => {
      const form = new FormData();
      form.append("file", file);
      return api.post<Report>("/reports/pdf", form);
    },
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["reports"] });
    },
  });
}

// --- insights --------------------------------------------------------------

export function useCohort() {
  return useQuery({
    queryKey: ["insights", "cohort"],
    queryFn: () => api.get<Cohort>("/insights/cohort"),
  });
}

export function useRecommendations(limit = 6) {
  return useQuery({
    queryKey: ["insights", "recommendations", limit],
    queryFn: () =>
      api.get<Recommendation[]>(`/insights/recommendations?limit=${limit}`),
  });
}

export function useRiskFactors() {
  return useQuery({
    queryKey: ["insights", "factors"],
    queryFn: () => api.get<RiskFactor[]>("/insights/factors"),
  });
}

export function useAskAssistant() {
  return useMutation({
    mutationFn: (question: string) =>
      api.post<AssistantReply>("/insights/assistant", { question }),
  });
}

export function useSuggestedPrompts() {
  return useQuery({
    queryKey: ["insights", "prompts"],
    queryFn: () => api.get<string[]>("/insights/assistant/prompts"),
  });
}

// --- community -------------------------------------------------------------

export function useNews(category?: string) {
  return useQuery({
    queryKey: ["news", category ?? "all"],
    queryFn: () =>
      api.get<NewsArticle[]>(
        `/news${category && category !== "All" ? `?category=${encodeURIComponent(category)}` : ""}`,
      ),
  });
}

export function useNewsCategories() {
  return useQuery({
    queryKey: ["news", "categories"],
    queryFn: () => api.get<string[]>("/news/categories"),
  });
}

export function useArticle(slug: string | null) {
  return useQuery({
    queryKey: ["news", "article", slug],
    queryFn: () => api.get<NewsArticle>(`/news/${slug}`),
    enabled: Boolean(slug),
  });
}

export function useTopics(search?: string, category?: string) {
  return useQuery({
    queryKey: ["forums", search ?? "", category ?? "All"],
    queryFn: () => {
      const params = new URLSearchParams();
      if (search) params.set("search", search);
      if (category && category !== "All") params.set("category", category);
      const query = params.toString();
      return api.get<Topic[]>(`/forums/topics${query ? `?${query}` : ""}`);
    },
  });
}

export function usePosts(topicId: string | null) {
  return useQuery({
    queryKey: ["forums", "posts", topicId],
    queryFn: () => api.get<Post[]>(`/forums/topics/${topicId}/posts`),
    enabled: Boolean(topicId),
  });
}

export function useCreateTopic() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: {
      title: string; category: string; body: string; image_name?: string | null;
    }) =>
      api.post<Topic>("/forums/topics", body),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["forums"] });
    },
  });
}

export function useCreatePost(topicId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: {
      body: string; parent_id?: string | null; image_name?: string | null;
    }) =>
      api.post<Post>(`/forums/topics/${topicId}/posts`, body),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["forums"] });
    },
  });
}

export function useToggleLike() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (postId: string) =>
      api.post<{ liked: boolean; like_count: number }>(
        `/forums/posts/${postId}/like`,
      ),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["forums", "posts"] });
    },
  });
}

// --- learning --------------------------------------------------------------

export function useQuiz() {
  return useQuery({
    queryKey: ["quiz", "today"],
    queryFn: () => api.get<QuizQuestion[]>("/quiz/today"),
  });
}

export function useSubmitQuiz() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (answers: Array<{ question_id: string; chosen_index: number }>) =>
      api.post<QuizResult>("/quiz/submit", { answers }),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["quiz"] });
      void client.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
}

export function useStreak() {
  return useQuery({
    queryKey: ["quiz", "streak"],
    queryFn: () =>
      api.get<{ current_days: number; best_days: number; played_today: boolean }>(
        "/quiz/streak",
      ),
  });
}

export function useLeaderboard() {
  return useQuery({
    queryKey: ["game", "leaderboard"],
    queryFn: () => api.get<LeaderboardRow[]>("/game/leaderboard"),
  });
}

export function useSubmitScore() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { score: number; duration_seconds?: number }) =>
      api.post<{ score: number; personal_best: number }>("/game/scores", body),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["game"] });
    },
  });
}

// --- admin -----------------------------------------------------------------

export function useBankQuestions() {
  return useQuery({
    queryKey: ["admin", "questions"],
    queryFn: () => api.get<BankQuestion[]>("/admin/questions"),
  });
}

export function useSaveBankQuestion() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...body }: Record<string, unknown> & { id?: string }) =>
      id
        ? api.patch<BankQuestion>(`/admin/questions/${id}`, body)
        : api.post<BankQuestion>("/admin/questions", body),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["admin", "questions"] });
    },
  });
}

export function useDeleteBankQuestion() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.delete(`/admin/questions/${id}`),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["admin", "questions"] });
    },
  });
}

export function usePatients() {
  return useQuery({
    queryKey: ["admin", "patients"],
    queryFn: () => api.get<PatientSummary[]>("/admin/patients"),
  });
}

export function useAdminUsers() {
  return useQuery({
    queryKey: ["admin", "users"],
    queryFn: () =>
      api.get<{
        total: number;
        shown: number;
        users: Array<{
          id: string;
          email: string;
          name: string;
          role: string;
          is_active: boolean;
          created_at: string;
        }>;
      }>("/admin/users"),
  });
}

// --- added for the template build -------------------------------------------

export function useChatStatus(enabled = true) {
  return useQuery({
    queryKey: ["chat", "status"],
    enabled,
    queryFn: () => api.get<{ llm: boolean }>("/chat/status"),
    staleTime: 5 * 60_000,
  });
}

export function useQuestion(code: string | null) {
  return useQuery({
    queryKey: ["questions", "one", code],
    queryFn: () => api.get<Question>(`/questions/${code}`),
    enabled: Boolean(code),
  });
}

export function useCheckQuiz() {
  return useMutation({
    mutationFn: (body: { question_id: string; chosen_index: number }) =>
      api.post<QuizCheck>("/quiz/check", body),
  });
}

/** Upload a photo for a post; the server strips location data. */
export function useUploadImage() {
  return useMutation({
    mutationFn: (file: File) => {
      const form = new FormData();
      form.append("file", file);
      return api.post<{ image_name: string; image_url: string }>("/media", form);
    },
  });
}

export function useAdminQuiz() {
  return useQuery({
    queryKey: ["admin", "quiz"],
    queryFn: () => api.get<AdminQuiz[]>("/admin/quiz"),
  });
}

/** Generic admin save/delete for the quiz, news and topic tabs. */
export function useAdminMutation(kind: "quiz" | "news" | "topics") {
  const client = useQueryClient();
  const done = () => {
    void client.invalidateQueries({ queryKey: ["admin"] });
    void client.invalidateQueries({ queryKey: ["news"] });
    void client.invalidateQueries({ queryKey: ["forums"] });
    void client.invalidateQueries({ queryKey: ["quiz"] });
  };
  return {
    save: useMutation({
      mutationFn: ({ id, ...body }: Record<string, unknown> & { id?: string }) =>
        id ? api.patch(`/admin/${kind}/${id}`, body) : api.post(`/admin/${kind}`, body),
      onSuccess: done,
    }),
    remove: useMutation({
      mutationFn: (id: string) => api.delete(`/admin/${kind}/${id}`),
      onSuccess: done,
    }),
  };
}

export function useSetRole() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, role }: { id: string; role: string }) =>
      api.patch(`/admin/users/${id}/role?role=${role}`),
    onSuccess: () => void client.invalidateQueries({ queryKey: ["admin", "users"] }),
  });
}

// --- explainable AI --------------------------------------------------------

export function useExplanation() {
  return useQuery({
    queryKey: ["risk", "explain"],
    queryFn: () => api.get<Explanation>("/assessments/explain"),
    staleTime: 60_000,
  });
}

export function useWhatIf() {
  return useMutation({
    mutationFn: (overrides: Record<string, number>) =>
      api.post<WhatIf>("/assessments/what-if", { overrides }),
  });
}

// --- AI quiz rounds --------------------------------------------------------

export function useQuizThemes() {
  return useQuery({
    queryKey: ["quiz", "themes"],
    queryFn: () => api.get<QuizThemes>("/quiz/themes"),
    staleTime: 5 * 60_000,
  });
}

export function useNewRound() {
  return useMutation({
    mutationFn: (body: { theme: string; difficulty: string }) =>
      api.post<QuizRound>("/quiz/round", body),
  });
}
