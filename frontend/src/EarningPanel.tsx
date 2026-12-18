import { useCallback, useEffect, useState, type FormEvent } from "react";

type Course = {
  course_id: string;
  title: string;
  description: string;
  skill: string;
  level: string;
  lessons: Array<{ lesson_id: string; title: string; content: string; exercise: string; deliverable: string; estimated_minutes: number }>;
};
type Learning = { course_id: string; title: string; status: string; progress_percent: number; completed_lessons: number; total_lessons: number };
type Business = { business_id: string; name: string; category: string; description?: string; country_code?: string; currency?: string; status: string };
type Skill = { evidence_id: string; skill_name: string; verification_status: string };
type PluginSubmission = { submission_id: string; name: string; version: string; status: string; organization_id: string | null; manifest: { plugin_id: string; permissions: string[] } };
type AssessmentQuestion = { question_id: string; prompt: string; options: string[] };
type AssessmentAttempt = { attempt_id: string; course_id: string; score_percent: number; passed: boolean; submitted_at: string };
type LearningProject = { project_id: string; course_id: string; lesson_id: string; title: string; description: string; status: string };
type LearningProjectDraft = { lesson_id: string; title: string; description: string; artifact_url: string };
type OpportunityReportDraft = { reason: string; description: string };
type LedgerEntry = { entry_id: string; order_id: string; entry_type: string; gross_minor: number; fee_minor: number; net_minor: number; currency: string };
type RevenueSummaryItem = { currency: string; provider_gross_minor: number; platform_fee_minor: number; provider_net_minor: number; buyer_spend_minor: number; provider_capture_count: number; provider_refund_count: number };
type UserNotification = { notification_id: string; notification_type: string; title: string; message: string; read_at: string | null; created_at: string };
type Match = { opportunity: { opportunity_id: string; title: string; category: string; country_code: string }; match_score: number; matched_skills: string[] };
type OpportunitySubmission = { opportunity_id: string; title: string; category: string; country_code: string; language: string; budget_amount: number | null; currency: string; status: string };
type BusinessInquiry = { inquiry_id: string; business_id: string; business_name: string; sender_user_id: string; message: string; status: string; reply: string };
type ReviewQueue = {
  trust_reviews: Array<{ review_id: string; evidence_id: string; skill_name: string; evidence_type: string; description: string; user_id: string }>;
  microbusinesses: Array<{ business_id: string; name: string; description: string; owner_user_id: string }>;
  plugin_submissions: Array<{ submission_id: string; name: string; version: string; description: string; seller_user_id: string; manifest: { plugin_id: string; permissions: string[]; dependencies: Record<string, string>; entrypoint: string | null }; organization_id: string | null }>;
  opportunities: Array<{ opportunity_id: string; title: string; description: string; category: string; country_code: string; owner_user_id: string }>;
  learning_projects: Array<{ project_id: string; user_id: string; course_id: string; lesson_id: string; title: string; description: string; artifact_url: string | null }>;
  opportunity_reports: Array<{ report_id: string; opportunity_id: string; opportunity_title: string; reason: string; description: string; owner_user_id: string; reporter_user_id: string }>;
  disputes: Array<{ dispute_id: string; order_id: string; reason: string; description: string; buyer_user_id: string; provider_user_id: string }>;
};

const apiBase = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

const zeroDecimalCurrencies = new Set(["BIF","CLP","DJF","GNF","ISK","JPY","KMF","KRW","PYG","RWF","UGX","UYI","VND","VUV","XAF","XOF","XPF"]);
const threeDecimalCurrencies = new Set(["BHD","IQD","JOD","KWD","LYD","OMR","TND"]);
function formatMinorUnits(amount: number, currency: string) {
  const exponent = zeroDecimalCurrencies.has(currency) ? 0 : threeDecimalCurrencies.has(currency) ? 3 : 2;
  return `${(amount / (10 ** exponent)).toFixed(exponent)} ${currency}`;
}

async function call<T>(path: string, token: string, init?: RequestInit): Promise<T> {
  const response = await fetch(apiBase + path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
      ...init?.headers
    }
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string } | null;
    throw new Error(body?.detail ?? `Request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export default function EarningPanel() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [token, setToken] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [courses, setCourses] = useState<Course[]>([]);
  const [learning, setLearning] = useState<Learning[]>([]);
  const [assessmentHistory, setAssessmentHistory] = useState<AssessmentAttempt[]>([]);
  const [learningProjects, setLearningProjects] = useState<LearningProject[]>([]);
  const [projectDrafts, setProjectDrafts] = useState<Record<string, LearningProjectDraft>>({});
  const [businesses, setBusinesses] = useState<Business[]>([]);
  const [publicBusinesses, setPublicBusinesses] = useState<Business[]>([]);
  const [businessInquiries, setBusinessInquiries] = useState<BusinessInquiry[]>([]);
  const [sentBusinessInquiries, setSentBusinessInquiries] = useState<BusinessInquiry[]>([]);
  const [inquiryDrafts, setInquiryDrafts] = useState<Record<string, string>>({});
  const [inquiryReplies, setInquiryReplies] = useState<Record<string, string>>({});
  const [skills, setSkills] = useState<Skill[]>([]);
  const [matches, setMatches] = useState<Match[]>([]);
  const [myOpportunities, setMyOpportunities] = useState<OpportunitySubmission[]>([]);
  const [growth, setGrowth] = useState<{ counts: Record<string, number>; milestones: Array<{ id: string; title: string; achieved: boolean }> } | null>(null);
  const [reviewQueue, setReviewQueue] = useState<ReviewQueue | null>(null);
  const [skillName, setSkillName] = useState("");
  const [businessName, setBusinessName] = useState("");
  const [businessDescription, setBusinessDescription] = useState("");
  const [businessCategory, setBusinessCategory] = useState("digital-services");
  const [editingBusinessId, setEditingBusinessId] = useState("");
  const [businessCountry, setBusinessCountry] = useState("CZ");
  const [businessCurrency, setBusinessCurrency] = useState("EUR");
  const [pluginName, setPluginName] = useState("");
  const [pluginDescription, setPluginDescription] = useState("");
  const [pluginPermissions, setPluginPermissions] = useState("");
  const [pluginOrganizationId, setPluginOrganizationId] = useState("");
  const [pluginSubmissions, setPluginSubmissions] = useState<PluginSubmission[]>([]);
  const [pluginPackageFiles, setPluginPackageFiles] = useState<Record<string, File | null>>({});
  const [ledger, setLedger] = useState<LedgerEntry[]>([]);
  const [revenueSummary, setRevenueSummary] = useState<RevenueSummaryItem[]>([]);
  const [notifications, setNotifications] = useState<UserNotification[]>([]);
  const [unreadNotifications, setUnreadNotifications] = useState(0);
  const [assessmentCourse, setAssessmentCourse] = useState("");
  const [assessmentQuestions, setAssessmentQuestions] = useState<AssessmentQuestion[]>([]);
  const [assessmentAnswers, setAssessmentAnswers] = useState<Record<string, string>>({});
  const [lessonReflections, setLessonReflections] = useState<Record<string, string>>({});
  const [radarCountry, setRadarCountry] = useState("");
  const [radarLanguage, setRadarLanguage] = useState("");
  const [radarCategory, setRadarCategory] = useState("");
  const [radarMinBudget, setRadarMinBudget] = useState("");
  const [radarMaxBudget, setRadarMaxBudget] = useState("");
  const [radarCurrency, setRadarCurrency] = useState("");
  const [opportunityReportDrafts, setOpportunityReportDrafts] = useState<Record<string, OpportunityReportDraft>>({});
  const [opportunityTitle, setOpportunityTitle] = useState("");
  const [opportunityDescription, setOpportunityDescription] = useState("");
  const [opportunityCategory, setOpportunityCategory] = useState("digital-services");
  const [opportunityCountry, setOpportunityCountry] = useState("CZ");
  const [opportunityLanguage, setOpportunityLanguage] = useState("cs");
  const [opportunityBudget, setOpportunityBudget] = useState("");
  const [opportunityCurrency, setOpportunityCurrency] = useState("EUR");

  const refresh = useCallback(async (session: string) => {
    setError("");
    try {
      const [courseResult, learningResult, assessmentHistoryResult, projectResult, businessResult, publicBusinessResult, inquiryResult, sentInquiryResult, skillResult, matchResult, growthResult, pluginResult, ledgerResult, revenueSummaryResult, opportunityResult, notificationResult] = await Promise.all([
        call<{ items: Course[] }>("/hub/earning/learning/courses", session),
        call<{ items: Learning[] }>("/hub/earning/learning/me", session),
        call<{ items: AssessmentAttempt[] }>("/hub/earning/learning/assessment-attempts/me", session),
        call<{ items: LearningProject[] }>("/hub/earning/learning/projects/me", session),
        call<{ items: Business[] }>("/hub/earning/microbusinesses/me", session),
        call<{ items: Business[] }>("/hub/earning/microbusinesses/public", session),
        call<{ items: BusinessInquiry[] }>("/hub/earning/microbusinesses/inquiries/me", session),
        call<{ items: BusinessInquiry[] }>("/hub/earning/microbusinesses/inquiries/sent", session),
        call<{ items: Skill[] }>("/hub/earning/skills/me", session),
        call<{ items: Match[] }>("/hub/earning/radar/matches", session),
        call<typeof growth>("/hub/earning/growth/me", session),
        call<{ items: PluginSubmission[] }>("/hub/earning/plugins/submissions/me", session),
        call<{ items: LedgerEntry[] }>("/hub/my/revenue-ledger", session),
        call<{ items: RevenueSummaryItem[] }>("/hub/my/revenue-summary", session),
        call<{ items: OpportunitySubmission[] }>("/hub/earning/opportunities/me", session),
        call<{ items: UserNotification[]; unread_count: number }>("/hub/earning/notifications/me", session)
      ]);
      setCourses(courseResult.items);
      setLearning(learningResult.items);
      setAssessmentHistory(assessmentHistoryResult.items);
      setLearningProjects(projectResult.items);
      setBusinesses(businessResult.items);
      setPublicBusinesses(publicBusinessResult.items);
      setBusinessInquiries(inquiryResult.items);
      setSentBusinessInquiries(sentInquiryResult.items);
      setSkills(skillResult.items);
      setMatches(matchResult.items);
      setMyOpportunities(opportunityResult.items);
      setGrowth(growthResult);
      setPluginSubmissions(pluginResult.items);
      setLedger(ledgerResult.items);
      setRevenueSummary(revenueSummaryResult.items);
      setNotifications(notificationResult.items);
      setUnreadNotifications(notificationResult.unread_count);
      let queue: ReviewQueue = { trust_reviews: [], microbusinesses: [], plugin_submissions: [], opportunities: [], learning_projects: [], opportunity_reports: [], disputes: [] };
      let reviewer = false;
      try {
        const earningQueue = await call<Omit<ReviewQueue, "disputes">>("/hub/earning/review/queue", session);
        queue = { ...queue, ...earningQueue };
        reviewer = true;
      } catch { /* Non-reviewer accounts simply do not see moderation tools. */ }
      try {
        const disputeQueue = await call<{ items: ReviewQueue["disputes"] }>("/hub/review/disputes", session);
        queue.disputes = disputeQueue.items;
        reviewer = true;
      } catch { /* Dispute review requires its own server-side allowlist. */ }
      setReviewQueue(reviewer ? queue : null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load earning workspace");
    }
  }, []);

  useEffect(() => {
    if (token) void refresh(token);
  }, [token, refresh]);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const response = await fetch(apiBase + "/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password })
      });
      const body = await response.json() as { access_token?: string; detail?: string };
      if (!response.ok || !body.access_token) throw new Error(body.detail ?? "Sign-in failed");
      setToken(body.access_token);
      setPassword("");
      setNotice("Signed in. Session token remains in memory only.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Sign-in failed");
    } finally {
      setBusy(false);
    }
  }

  async function enroll(courseId: string) {
    setBusy(true); setError(""); setNotice("");
    try {
      await call(`/hub/earning/learning/enroll/${encodeURIComponent(courseId)}`, token, {
        method: "POST", body: JSON.stringify({ learning_goal: "Build practical, demonstrable skills" })
      });
      setNotice("Learning path started.");
      await refresh(token);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Enrollment failed");
    } finally { setBusy(false); }
  }

  async function addSkill(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError(""); setNotice("");
    try {
      await call("/hub/earning/skills/evidence", token, {
        method: "POST", body: JSON.stringify({ skill_name: skillName, evidence_type: "project", description: "Added from the WORLD EARNING workspace." })
      });
      setSkillName("");
      setNotice("Skill evidence saved as unverified.");
      await refresh(token);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not save skill evidence");
    } finally { setBusy(false); }
  }



  async function createOpportunity(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await call<{ opportunity_id: string; status: string }>(
        "/hub/earning/opportunities", token,
        { method: "POST", body: JSON.stringify({
          title: opportunityTitle,
          description: opportunityDescription,
          category: opportunityCategory,
          country_code: opportunityCountry.toUpperCase(),
          language: opportunityLanguage.toLowerCase(),
          budget_amount: opportunityBudget ? Number(opportunityBudget) : null,
          currency: opportunityCurrency.toUpperCase()
        }) }
      );
      setOpportunityTitle(""); setOpportunityDescription(""); setOpportunityBudget("");
      setNotice(`Demand submitted for moderation (${result.status}). It appears in the public radar only after independent approval.`);
      await refresh(token);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not submit opportunity");
    } finally { setBusy(false); }
  }

  async function markNotificationRead(notificationId: string) {
    setBusy(true); setError(""); setNotice("");
    try {
      await call(`/hub/earning/notifications/${encodeURIComponent(notificationId)}/read`, token, { method: "POST" });
      await refresh(token);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not mark notification as read");
    } finally { setBusy(false); }
  }

  async function submitBusinessInquiry(businessId: string) {
    const message = inquiryDrafts[businessId]?.trim() ?? "";
    if (message.length < 10) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await call(`/hub/earning/microbusinesses/public/${encodeURIComponent(businessId)}/inquiries`, token, {
        method: "POST", body: JSON.stringify({ message })
      });
      setInquiryDrafts((current) => ({ ...current, [businessId]: "" }));
      setNotice("Inquiry sent to the business owner.");
      await refresh(token);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not send business inquiry");
    } finally { setBusy(false); }
  }

  async function replyBusinessInquiry(inquiryId: string) {
    const message = inquiryReplies[inquiryId]?.trim() ?? "";
    if (message.length < 2) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await call(`/hub/earning/microbusinesses/inquiries/${encodeURIComponent(inquiryId)}/reply`, token, {
        method: "POST", body: JSON.stringify({ message })
      });
      setInquiryReplies((current) => ({ ...current, [inquiryId]: "" }));
      setNotice("Business inquiry reply saved.");
      await refresh(token);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not reply to business inquiry");
    } finally { setBusy(false); }
  }

  async function withdrawOpportunity(opportunityId: string) {
    setBusy(true); setError(""); setNotice("");
    try {
      await call(`/hub/earning/opportunities/${encodeURIComponent(opportunityId)}/withdraw`, token, { method: "POST" });
      setNotice("Opportunity withdrawn. It is no longer visible in the radar.");
      await refresh(token);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not withdraw opportunity");
    } finally { setBusy(false); }
  }

  async function applyRadarFilters(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError(""); setNotice("");
    try {
      const params = new URLSearchParams();
      if (radarCountry.trim()) params.set("country_code", radarCountry.trim().toUpperCase());
      if (radarLanguage.trim()) params.set("language", radarLanguage.trim().toLowerCase());
      if (radarCategory.trim()) params.set("category", radarCategory.trim().toLowerCase());
      if (radarMinBudget.trim()) params.set("min_budget", radarMinBudget.trim());
      if (radarMaxBudget.trim()) params.set("max_budget", radarMaxBudget.trim());
      if (radarCurrency.trim()) params.set("currency", radarCurrency.trim().toUpperCase());
      const query = params.toString();
      const result = await call<{ items: Match[] }>(
        `/hub/earning/radar/matches${query ? `?${query}` : ""}`, token
      );
      setMatches(result.items);
      setNotice(`Radar returned ${result.items.length} matching opportunities. Matches are discovery suggestions, not hiring decisions.`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not filter opportunities");
    } finally { setBusy(false); }
  }

  async function uploadPluginPackage(plugin: PluginSubmission) {
    const file = pluginPackageFiles[plugin.submission_id];
    if (!file || !plugin.organization_id || !plugin.manifest.plugin_id) return;
    if (!file.name.toLowerCase().endsWith(".zip") || file.size > 5 * 1024 * 1024) {
      setError("Choose a ZIP package no larger than 5 MB.");
      return;
    }
    setBusy(true); setError(""); setNotice("");
    try {
      const buffer = await file.arrayBuffer();
      const bytes = new Uint8Array(buffer);
      let binary = "";
      for (let offset = 0; offset < bytes.length; offset += 0x8000) {
        binary += String.fromCharCode(...bytes.subarray(offset, Math.min(offset + 0x8000, bytes.length)));
      }
      const packageBase64 = btoa(binary);
      const digest = await crypto.subtle.digest("SHA-256", buffer);
      const expectedSha256 = Array.from(new Uint8Array(digest)).map((byte) => byte.toString(16).padStart(2, "0")).join("");
      const result = await call<{ plugin_id: string; version: string; sha256: string }>(
        `/organizations/${encodeURIComponent(plugin.organization_id)}/plugins/${encodeURIComponent(plugin.manifest.plugin_id)}/packages`,
        token,
        { method: "POST", body: JSON.stringify({ package_base64: packageBase64, expected_sha256: expectedSha256 }) }
      );
      setNotice(`Package ${result.plugin_id}@${result.version} uploaded and validated. It remains non-executable.`);
      setPluginPackageFiles((current) => ({ ...current, [plugin.submission_id]: null }));
      await refresh(token);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Plugin package upload failed");
    } finally { setBusy(false); }
  }

  async function submitOpportunityReport(opportunityId: string) {
    const draft = opportunityReportDrafts[opportunityId];
    if (!draft || draft.description.trim().length < 10) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await call(`/hub/earning/opportunities/${encodeURIComponent(opportunityId)}/reports`, token, {
        method: "POST", body: JSON.stringify(draft)
      });
      setOpportunityReportDrafts((current) => ({ ...current, [opportunityId]: { reason: "other", description: "" } }));
      setNotice("Opportunity report submitted for independent review.");
      await refresh(token);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not report opportunity");
    } finally { setBusy(false); }
  }

  async function submitLearningProject(courseId: string) {
    const draft = projectDrafts[courseId];
    if (!draft || draft.title.trim().length < 5 || draft.description.trim().length < 20) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await call("/hub/earning/learning/projects", token, {
        method: "POST",
        body: JSON.stringify({
          course_id: courseId,
          lesson_id: draft.lesson_id,
          title: draft.title,
          description: draft.description,
          artifact_url: draft.artifact_url.trim() || null
        })
      });
      setProjectDrafts((current) => ({ ...current, [courseId]: { ...draft, title: "", description: "", artifact_url: "" } }));
      setNotice("Practical project submitted for independent review.");
      await refresh(token);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not submit learning project");
    } finally { setBusy(false); }
  }

  async function openAssessment(courseId: string) {
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await call<{ items: AssessmentQuestion[] }>(
        `/hub/earning/learning/assessments/${encodeURIComponent(courseId)}`, token
      );
      setAssessmentCourse(courseId);
      setAssessmentQuestions(result.items);
      setAssessmentAnswers({});
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not open assessment");
    } finally { setBusy(false); }
  }

  async function submitAssessment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!assessmentCourse) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await call<{ score_percent: number; passed: boolean; accredited_certificate: boolean }>(
        `/hub/earning/learning/assessments/${encodeURIComponent(assessmentCourse)}/submit`, token,
        { method: "POST", body: JSON.stringify({ answers: assessmentAnswers }) }
      );
      setNotice(`Assessment result: ${result.score_percent}% · ${result.passed ? "passed" : "not passed"}. This is not an accredited certificate.`);
      setAssessmentCourse("");
      setAssessmentQuestions([]);
      setAssessmentAnswers({});
      await refresh(token);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Assessment submission failed");
    } finally { setBusy(false); }
  }

  async function completeNextLesson(courseId: string, reflection: string) {
    const course = courses.find((item) => item.course_id === courseId);
    const progress = learning.find((item) => item.course_id === courseId);
    if (!course || !progress || reflection.trim().length < 10) return;
    const nextLesson = course.lessons[progress.completed_lessons];
    if (!nextLesson) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await call("/hub/earning/learning/lessons/complete", token, {
        method: "POST", body: JSON.stringify({ lesson_id: nextLesson.lesson_id, reflection: reflection.trim() })
      });
      setLessonReflections((current) => ({ ...current, [courseId]: "" }));
      setNotice(`Lesson reflection saved: ${nextLesson.title}`);
      await refresh(token);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Lesson completion failed");
    } finally { setBusy(false); }
  }

  async function requestSkillReview(evidenceId: string) {
    setBusy(true); setError(""); setNotice("");
    try {
      await call("/hub/earning/trust/reviews", token, {
        method: "POST", body: JSON.stringify({ evidence_id: evidenceId, context: "Please review this submitted skill evidence." })
      });
      setNotice("Skill evidence sent to the review queue.");
      await refresh(token);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not request skill review");
    } finally { setBusy(false); }
  }

  async function requestBusinessPublication(businessId: string) {
    setBusy(true); setError(""); setNotice("");
    try {
      await call(`/hub/earning/microbusinesses/${encodeURIComponent(businessId)}/request-publication`, token, { method: "POST" });
      setNotice("Business draft submitted for review. It is not public yet.");
      await refresh(token);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not submit business draft");
    } finally { setBusy(false); }
  }

  async function addPlugin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError(""); setNotice("");
    try {
      await call("/hub/earning/plugins/submissions", token, {
        method: "POST", body: JSON.stringify({
          name: pluginName, version: "0.1.0", category: "business-tools",
          description: pluginDescription, pricing_model: "free", price_amount: 0,
          permissions: pluginPermissions.split(",").map((item) => item.trim()).filter(Boolean),
          organization_id: pluginOrganizationId.trim() || null
        })
      });
      setPluginName(""); setPluginDescription(""); setPluginPermissions("");
      setNotice("Plugin submission draft saved. Package execution and publication remain disabled.");
      await refresh(token);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not create plugin submission");
    } finally { setBusy(false); }
  }

  async function requestPluginReview(submissionId: string) {
    setBusy(true); setError(""); setNotice("");
    try {
      await call(`/hub/earning/plugins/submissions/${encodeURIComponent(submissionId)}/request-review`, token, { method: "POST" });
      setNotice("Plugin submission sent to the package-review queue.");
      await refresh(token);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not request plugin review");
    } finally { setBusy(false); }
  }

  async function addBusiness(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError(""); setNotice("");
    try {
      const payload = {
        name: businessName, category: businessCategory,
        description: businessDescription, country_code: businessCountry.toUpperCase(), currency: businessCurrency.toUpperCase()
      };
      if (editingBusinessId) {
        await call(`/hub/earning/microbusinesses/${encodeURIComponent(editingBusinessId)}`, token, {
          method: "PUT", body: JSON.stringify(payload)
        });
        setNotice("Microbusiness draft updated.");
      } else {
        await call("/hub/earning/microbusinesses", token, {
          method: "POST", body: JSON.stringify(payload)
        });
        setNotice("Microbusiness draft created. Publication requires review.");
      }
      setBusinessName(""); setBusinessDescription(""); setBusinessCategory("digital-services");
      setEditingBusinessId("");
      await refresh(token);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not save microbusiness");
    } finally { setBusy(false); }
  }

  function editBusiness(business: Business) {
    setEditingBusinessId(business.business_id);
    setBusinessName(business.name);
    setBusinessDescription(business.description ?? "");
    setBusinessCategory(business.category);
    setBusinessCountry(business.country_code ?? "CZ");
    setBusinessCurrency(business.currency ?? "EUR");
    setNotice("Editing draft. Submit the form to save changes.");
  }

  async function reviewItem(kind: "trust" | "business" | "plugin" | "opportunity" | "learning_project" | "opportunity_report" | "dispute", id: string, decision: string) {
    setBusy(true); setError(""); setNotice("");
    const paths = {
      trust: `/hub/earning/review/trust/${encodeURIComponent(id)}/decision`,
      business: `/hub/earning/review/businesses/${encodeURIComponent(id)}/decision`,
      plugin: `/hub/earning/review/plugins/${encodeURIComponent(id)}/decision`,
      opportunity: `/hub/earning/review/opportunities/${encodeURIComponent(id)}/decision`,
      learning_project: `/hub/earning/review/learning-projects/${encodeURIComponent(id)}/decision`,
      opportunity_report: `/hub/earning/review/opportunity-reports/${encodeURIComponent(id)}/decision`,
      dispute: `/hub/disputes/${encodeURIComponent(id)}/decision`
    };
    try {
      await call(paths[kind], token, {
        method: "POST",
        body: JSON.stringify({ decision, note: "Reviewed through the WORLDCORE reviewer workspace." })
      });
      setNotice("Review decision saved to the audit record.");
      await refresh(token);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Review decision failed");
    } finally { setBusy(false); }
  }

  if (!token) {
    return (
      <section className="panel earning-panel">
        <div className="panel-heading"><div><p className="eyebrow">WORLD PLUGIN HUB X / STAGE 2</p><h2>WORLD EARNING ENGINE</h2></div><span className="tag">ACCOUNT SESSION</span></div>
        <p className="muted">Sign in with an existing WORLDCORE account to open learning, skill evidence, opportunity matching and microbusiness tools. The session token is held in memory and cleared when you sign out or reload.</p>
        <form className="earning-login" onSubmit={signIn}>
          <div><label htmlFor="earning-email">Account email</label><input id="earning-email" type="email" autoComplete="username" value={email} onChange={(event) => setEmail(event.target.value)} required /></div>
          <div><label htmlFor="earning-password">Password</label><input id="earning-password" type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} required /></div>
          <button className="primary" type="submit" disabled={busy}>{busy ? "Signing in..." : "Sign in to earning workspace"}</button>
        </form>
        {error && <p className="earning-error" role="alert">{error}</p>}
      </section>
    );
  }

  return (
    <section className="panel earning-panel">
      <div className="panel-heading"><div><p className="eyebrow">WORLD PLUGIN HUB X / STAGE 2</p><h2>WORLD EARNING ENGINE</h2></div><button className="secondary" onClick={() => { setToken(""); setGrowth(null); setReviewQueue(null); }} disabled={busy}>Sign out</button></div>
      {error && <p className="earning-error" role="alert">{error}</p>}
      {notice && <p className="earning-notice" role="status">{notice}</p>}
      <div className="earning-notifications">
        <div className="subheading">WORLD NOTIFICATIONS · {unreadNotifications} unread</div>
        {notifications.length ? notifications.slice(0, 8).map((item) => <div className={item.read_at ? "earning-notification read" : "earning-notification"} key={item.notification_id}>
          <div><strong>{item.title}</strong><p>{item.message}</p></div>
          {!item.read_at && <button className="text-button" disabled={busy} onClick={() => void markNotificationRead(item.notification_id)}>Mark read</button>}
        </div>) : <p className="muted">No notifications yet.</p>}
      </div>
      {reviewQueue && <div className="earning-review">
        <div className="subheading">AUTHORIZED REVIEW QUEUE</div>
        {reviewQueue.trust_reviews.map((item) => <article className="earning-review-item" key={item.review_id}>
          <div><strong>Skill evidence: {item.skill_name}</strong><p>{item.evidence_type} · {item.description}</p></div>
          <div><button className="text-button" disabled={busy} onClick={() => void reviewItem("trust", item.review_id, "approved")}>Verify</button><button className="text-button danger-text" disabled={busy} onClick={() => void reviewItem("trust", item.review_id, "rejected")}>Reject</button></div>
        </article>)}
        {reviewQueue.microbusinesses.map((item) => <article className="earning-review-item" key={item.business_id}>
          <div><strong>Business: {item.name}</strong><p>{item.description}</p></div>
          <div><button className="text-button" disabled={busy} onClick={() => void reviewItem("business", item.business_id, "approved")}>Approve</button><button className="text-button danger-text" disabled={busy} onClick={() => void reviewItem("business", item.business_id, "rejected")}>Reject</button></div>
        </article>)}

        {reviewQueue.opportunity_reports.map((item) => <article className="earning-review-item" key={item.report_id}>
          <div><strong>Opportunity report: {item.opportunity_title}</strong><p>{item.reason} · {item.description}</p></div>
          <div><button className="text-button" disabled={busy} onClick={() => void reviewItem("opportunity_report", item.report_id, "upheld")}>Uphold and suspend</button><button className="text-button danger-text" disabled={busy} onClick={() => void reviewItem("opportunity_report", item.report_id, "dismissed")}>Dismiss report</button></div>
        </article>)}
        {reviewQueue.learning_projects.map((item) => <article className="earning-review-item" key={item.project_id}>
          <div><strong>Learning project: {item.title}</strong><p>{item.course_id} · {item.lesson_id} · {item.description}</p>{item.artifact_url && <a href={item.artifact_url} target="_blank" rel="noreferrer">Open submitted artifact</a>}</div>
          <div><button className="text-button" disabled={busy} onClick={() => void reviewItem("learning_project", item.project_id, "approved")}>Approve skill evidence</button><button className="text-button danger-text" disabled={busy} onClick={() => void reviewItem("learning_project", item.project_id, "rejected")}>Reject</button></div>
        </article>)}
        {reviewQueue.opportunities.map((item) => <article className="earning-review-item" key={item.opportunity_id}>
          <div><strong>Opportunity: {item.title}</strong><p>{item.category} · {item.country_code} · {item.description}</p></div>
          <div><button className="text-button" disabled={busy} onClick={() => void reviewItem("opportunity", item.opportunity_id, "approved")}>Publish to radar</button><button className="text-button danger-text" disabled={busy} onClick={() => void reviewItem("opportunity", item.opportunity_id, "rejected")}>Reject</button></div>
        </article>)}
        {reviewQueue.plugin_submissions.map((item) => <article className="earning-review-item" key={item.submission_id}>
          <div><strong>Plugin: {item.name} · {item.version}</strong><p>{item.description}</p><small>Package ID: {item.manifest.plugin_id} · Requested capabilities: {item.manifest.permissions.join(", ") || "none"} · Organization: {item.organization_id ?? "not linked"}</small></div>
          <div><button className="text-button" disabled={busy} onClick={() => void reviewItem("plugin", item.submission_id, "approved")}>Send to package review</button><button className="text-button danger-text" disabled={busy} onClick={() => void reviewItem("plugin", item.submission_id, "rejected")}>Reject</button></div>
        </article>)}
        {reviewQueue.disputes.map((item) => <article className="earning-review-item" key={item.dispute_id}>
          <div><strong>Order dispute: {item.reason}</strong><p>{item.description}</p></div>
          <div><button className="text-button" disabled={busy} onClick={() => void reviewItem("dispute", item.dispute_id, "resolved_buyer")}>Resolve for buyer</button><button className="text-button" disabled={busy} onClick={() => void reviewItem("dispute", item.dispute_id, "resolved_provider")}>Resolve for provider</button><button className="text-button danger-text" disabled={busy} onClick={() => void reviewItem("dispute", item.dispute_id, "closed_no_action")}>Close</button></div>
        </article>)}
        {!reviewQueue.trust_reviews.length && !reviewQueue.microbusinesses.length && !reviewQueue.plugin_submissions.length && !reviewQueue.opportunities.length && !reviewQueue.learning_projects.length && !reviewQueue.opportunity_reports.length && !reviewQueue.disputes.length && <p className="muted">No pending reviews.</p>}
      </div>}
      <div className="earning-stats">
        <div><span>Skills recorded</span><strong>{skills.length}</strong></div>
        <div><span>Learning paths</span><strong>{learning.length}</strong></div>
        <div><span>Microbusinesses</span><strong>{businesses.length}</strong></div>
        <div><span>Potential matches</span><strong>{matches.length}</strong></div>
      </div>
      <div className="earning-columns">
        <div>
          <div className="subheading">WORLD LEARN</div>
          {courses.map((course) => {
            const progress = learning.find((item) => item.course_id === course.course_id);
            const nextLesson = progress ? course.lessons[progress.completed_lessons] : null;
            return <article className="earning-item" key={course.course_id}>
              <strong>{course.title}</strong><p>{course.description}</p>
              <small>{course.level.toUpperCase()} · {course.lessons.length} lessons · {progress ? `${progress.progress_percent}% complete` : "Not started"}</small>
              {!progress && <button className="text-button" disabled={busy} onClick={() => void enroll(course.course_id)}>Start learning path</button>}
              {progress && nextLesson && <div className="earning-lesson-content">
                <strong>{nextLesson.title}</strong>
                <p>{nextLesson.content}</p>
                <p><strong>Practical task:</strong> {nextLesson.exercise}</p>
                <p><strong>Deliverable:</strong> {nextLesson.deliverable} · {nextLesson.estimated_minutes} min</p>
                <label htmlFor={`lesson-reflection-${course.course_id}`}>What did you complete or learn?</label>
                <textarea id={`lesson-reflection-${course.course_id}`} rows={2} minLength={10} maxLength={2000} value={lessonReflections[course.course_id] ?? ""} onChange={(event) => setLessonReflections((current) => ({ ...current, [course.course_id]: event.target.value }))} placeholder="Summarize your practical work (at least 10 characters)." />
                <button className="text-button" disabled={busy || (lessonReflections[course.course_id] ?? "").trim().length < 10} onClick={() => void completeNextLesson(course.course_id, lessonReflections[course.course_id] ?? "")}>Save reflection and complete lesson</button>
              </div>}
              {progress && <button className="text-button" disabled={busy} onClick={() => void openAssessment(course.course_id)}>Knowledge check</button>}
              {assessmentHistory.filter((attempt) => attempt.course_id === course.course_id).slice(0, 3).map((attempt) => <small key={attempt.attempt_id}>Assessment: {attempt.score_percent}% · {attempt.passed ? "passed" : "not passed"}</small>)}
              {progress && progress.completed_lessons > 0 && <form className="earning-assessment" onSubmit={(event) => { event.preventDefault(); void submitLearningProject(course.course_id); }}>
                <strong>Submit practical project for independent review</strong>
                <select aria-label="Completed lesson for project" value={projectDrafts[course.course_id]?.lesson_id ?? course.lessons[0].lesson_id} onChange={(event) => setProjectDrafts((current) => ({ ...current, [course.course_id]: { lesson_id: event.target.value, title: current[course.course_id]?.title ?? "", description: current[course.course_id]?.description ?? "", artifact_url: current[course.course_id]?.artifact_url ?? "" } }))}>
                  {course.lessons.slice(0, progress.completed_lessons).map((lesson) => <option key={lesson.lesson_id} value={lesson.lesson_id}>{lesson.title}</option>)}
                </select>
                <input aria-label="Project title" minLength={5} maxLength={160} placeholder="Project title" value={projectDrafts[course.course_id]?.title ?? ""} onChange={(event) => setProjectDrafts((current) => ({ ...current, [course.course_id]: { lesson_id: current[course.course_id]?.lesson_id ?? course.lessons[0].lesson_id, title: event.target.value, description: current[course.course_id]?.description ?? "", artifact_url: current[course.course_id]?.artifact_url ?? "" } }))} required />
                <textarea aria-label="Project description" minLength={20} maxLength={3000} rows={2} placeholder="Describe the practical work and result" value={projectDrafts[course.course_id]?.description ?? ""} onChange={(event) => setProjectDrafts((current) => ({ ...current, [course.course_id]: { lesson_id: current[course.course_id]?.lesson_id ?? course.lessons[0].lesson_id, title: current[course.course_id]?.title ?? "", description: event.target.value, artifact_url: current[course.course_id]?.artifact_url ?? "" } }))} required />
                <input aria-label="Project artifact URL" type="url" maxLength={1000} placeholder="Optional portfolio or repository URL" value={projectDrafts[course.course_id]?.artifact_url ?? ""} onChange={(event) => setProjectDrafts((current) => ({ ...current, [course.course_id]: { lesson_id: current[course.course_id]?.lesson_id ?? course.lessons[0].lesson_id, title: current[course.course_id]?.title ?? "", description: current[course.course_id]?.description ?? "", artifact_url: event.target.value } }))} />
                <button className="secondary" type="submit" disabled={busy || (projectDrafts[course.course_id]?.title ?? "").trim().length < 5 || (projectDrafts[course.course_id]?.description ?? "").trim().length < 20}>Submit project</button>
              </form>}
              {learningProjects.filter((project) => project.course_id === course.course_id).slice(0, 5).map((project) => <small key={project.project_id}>Project: {project.title} · {project.status}</small>)}
              {assessmentCourse === course.course_id && <form className="earning-assessment" onSubmit={submitAssessment}>
                {assessmentQuestions.map((question) => <div key={question.question_id}>
                  <label htmlFor={`assessment-${question.question_id}`}>{question.prompt}</label>
                  <select id={`assessment-${question.question_id}`} value={assessmentAnswers[question.question_id] ?? ""} onChange={(event) => setAssessmentAnswers((current) => ({ ...current, [question.question_id]: event.target.value }))} required>
                    <option value="">Choose an answer</option>
                    {question.options.map((option) => <option key={option} value={option}>{option}</option>)}
                  </select>
                </div>)}
                <button className="secondary" type="submit" disabled={busy || assessmentQuestions.some((question) => !assessmentAnswers[question.question_id])}>Submit knowledge check</button>
              </form>}
            </article>;
          })}
        </div>
        <div>
          <div className="subheading">SUBMIT A WORK OPPORTUNITY</div>
          <form className="earning-opportunity-form" onSubmit={createOpportunity}>
            <label htmlFor="earning-opportunity-title">Opportunity title</label>
            <input id="earning-opportunity-title" value={opportunityTitle} onChange={(event) => setOpportunityTitle(event.target.value)} minLength={4} maxLength={180} required />
            <label htmlFor="earning-opportunity-description">Description</label>
            <textarea id="earning-opportunity-description" value={opportunityDescription} onChange={(event) => setOpportunityDescription(event.target.value)} minLength={10} maxLength={5000} rows={3} required />
            <div className="earning-country-row">
              <div><label htmlFor="earning-opportunity-category">Category</label><input id="earning-opportunity-category" value={opportunityCategory} onChange={(event) => setOpportunityCategory(event.target.value)} minLength={2} maxLength={60} required /></div>
              <div><label htmlFor="earning-opportunity-country">Country</label><input id="earning-opportunity-country" value={opportunityCountry} onChange={(event) => setOpportunityCountry(event.target.value.toUpperCase())} minLength={2} maxLength={2} required /></div>
              <div><label htmlFor="earning-opportunity-language">Language</label><input id="earning-opportunity-language" value={opportunityLanguage} onChange={(event) => setOpportunityLanguage(event.target.value.toLowerCase())} minLength={2} maxLength={12} required /></div>
              <div><label htmlFor="earning-opportunity-budget">Budget</label><input id="earning-opportunity-budget" type="number" min="0.01" step="0.01" value={opportunityBudget} onChange={(event) => setOpportunityBudget(event.target.value)} /></div>
              <div><label htmlFor="earning-opportunity-currency">Currency</label><input id="earning-opportunity-currency" value={opportunityCurrency} onChange={(event) => setOpportunityCurrency(event.target.value.toUpperCase())} minLength={3} maxLength={3} required /></div>
            </div>
            <button className="secondary" type="submit" disabled={busy}>Submit opportunity for review</button>
          </form>
          <div className="subheading">MY SUBMITTED OPPORTUNITIES</div>
          {myOpportunities.length ? myOpportunities.slice(0, 5).map((item) => <article className="earning-item" key={item.opportunity_id}>
            <strong>{item.title}</strong><p>{item.category} · {item.country_code} · {item.language} · {item.status}</p>
            {(item.status === "pending_review" || item.status === "open") && <button className="text-button danger-text" disabled={busy} onClick={() => void withdrawOpportunity(item.opportunity_id)}>Withdraw</button>}
          </article>) : <p className="muted">No opportunities submitted yet.</p>}
          <div className="subheading">WORLD OPPORTUNITY RADAR</div>
          <form className="earning-radar-filters" onSubmit={applyRadarFilters}>
            <input aria-label="Country code" placeholder="Country (e.g. CZ)" value={radarCountry} onChange={(event) => setRadarCountry(event.target.value)} maxLength={2} />
            <input aria-label="Language" placeholder="Language (e.g. cs)" value={radarLanguage} onChange={(event) => setRadarLanguage(event.target.value)} maxLength={12} />
            <input aria-label="Category" placeholder="Category (e.g. web-development)" value={radarCategory} onChange={(event) => setRadarCategory(event.target.value)} maxLength={60} />
            <input aria-label="Minimum budget" type="number" min="0" step="0.01" placeholder="Min budget" value={radarMinBudget} onChange={(event) => setRadarMinBudget(event.target.value)} />
            <input aria-label="Maximum budget" type="number" min="0" step="0.01" placeholder="Max budget" value={radarMaxBudget} onChange={(event) => setRadarMaxBudget(event.target.value)} />
            <input aria-label="Budget currency" placeholder="Budget currency (e.g. EUR)" value={radarCurrency} onChange={(event) => setRadarCurrency(event.target.value.toUpperCase())} minLength={3} maxLength={3} />
            <button className="secondary" type="submit" disabled={busy}>Filter opportunities</button>
          </form>
          {matches.length ? matches.slice(0, 5).map((match) => <article className="earning-item" key={match.opportunity.opportunity_id}>
            <strong>{match.opportunity.title}</strong><p>{match.opportunity.category} · {match.opportunity.country_code}</p>
            <small>{match.match_score}% keyword match · not a hiring decision</small>
            <details className="earning-report-form">
              <summary>Report listing</summary>
              <select aria-label="Report reason" value={opportunityReportDrafts[match.opportunity.opportunity_id]?.reason ?? "other"} onChange={(event) => setOpportunityReportDrafts((current) => ({ ...current, [match.opportunity.opportunity_id]: { reason: event.target.value, description: current[match.opportunity.opportunity_id]?.description ?? "" } }))}>
                <option value="spam">Spam</option><option value="misleading">Misleading</option><option value="fraud">Suspected fraud</option><option value="inappropriate">Inappropriate</option><option value="other">Other</option>
              </select>
              <textarea aria-label="Report details" rows={2} minLength={10} maxLength={2000} placeholder="Explain the concern..." value={opportunityReportDrafts[match.opportunity.opportunity_id]?.description ?? ""} onChange={(event) => setOpportunityReportDrafts((current) => ({ ...current, [match.opportunity.opportunity_id]: { reason: current[match.opportunity.opportunity_id]?.reason ?? "other", description: event.target.value } }))} />
              <button className="text-button" disabled={busy || (opportunityReportDrafts[match.opportunity.opportunity_id]?.description ?? "").trim().length < 10} onClick={() => void submitOpportunityReport(match.opportunity.opportunity_id)}>Submit report</button>
            </details>
          </article>) : <p className="muted">No matching opportunity signals yet. Add skill evidence or create demand records.</p>}
        </div>
      </div>
      <div className="earning-columns">
        <div>
          <div className="subheading">WORLD TRUST / SKILLS</div>
          <form className="earning-inline-form" onSubmit={addSkill}>
            <label htmlFor="earning-skill">Add a skill</label>
            <input id="earning-skill" value={skillName} onChange={(event) => setSkillName(event.target.value)} minLength={2} maxLength={100} required placeholder="e.g. web-development" />
            <button className="secondary" type="submit" disabled={busy}>Save evidence</button>
          </form>
          {skills.map((skill) => <div className="list-row" key={skill.evidence_id}><strong>{skill.skill_name}</strong><span>{skill.verification_status} {skill.verification_status === "unverified" && <button className="text-button" disabled={busy} onClick={() => void requestSkillReview(skill.evidence_id)}>Request review</button>}</span></div>)}
        </div>
        <div>
          <div className="subheading">WORLD MICROBUSINESS</div>
          <form className="earning-business-form" onSubmit={addBusiness}>
            <label htmlFor="earning-business-name">Business draft name</label>
            <input id="earning-business-name" value={businessName} onChange={(event) => setBusinessName(event.target.value)} minLength={2} maxLength={160} required />
            <label htmlFor="earning-business-category">Category</label>
            <input id="earning-business-category" value={businessCategory} onChange={(event) => setBusinessCategory(event.target.value)} minLength={2} maxLength={60} required />
            <label htmlFor="earning-business-description">Description</label>
            <textarea id="earning-business-description" value={businessDescription} onChange={(event) => setBusinessDescription(event.target.value)} minLength={10} maxLength={3000} required rows={2} />
            <div className="earning-country-row">
              <div><label htmlFor="earning-business-country">Country code</label><input id="earning-business-country" value={businessCountry} onChange={(event) => setBusinessCountry(event.target.value.toUpperCase())} minLength={2} maxLength={2} required /></div>
              <div><label htmlFor="earning-business-currency">Currency</label><input id="earning-business-currency" value={businessCurrency} onChange={(event) => setBusinessCurrency(event.target.value.toUpperCase())} minLength={3} maxLength={3} required /></div>
            </div>
            <button className="secondary" type="submit" disabled={busy}>{editingBusinessId ? "Save draft changes" : "Create draft"}</button>
            {editingBusinessId && <button className="text-button" type="button" disabled={busy} onClick={() => { setEditingBusinessId(""); setBusinessName(""); setBusinessDescription(""); setBusinessCategory("digital-services"); }}>Cancel edit</button>}
          </form>
          {businesses.map((business) => <div className="list-row" key={business.business_id}><strong>{business.name}</strong><span>{business.status} {business.status === "draft" && <><button className="text-button" disabled={busy} onClick={() => editBusiness(business)}>Edit</button><button className="text-button" disabled={busy} onClick={() => void requestBusinessPublication(business.business_id)}>Request review</button></>}</span></div>)}
          <div className="subheading">APPROVED PUBLIC DIRECTORY</div>
          {publicBusinesses.length ? publicBusinesses.slice(0, 5).map((business) => <article className="earning-item" key={business.business_id}>
            <strong>{business.name}</strong><p>{business.category} · {business.country_code}</p>
            <textarea aria-label={`Inquiry for ${business.name}`} rows={2} minLength={10} maxLength={4000} placeholder="Write a question to this business..." value={inquiryDrafts[business.business_id] ?? ""} onChange={(event) => setInquiryDrafts((current) => ({ ...current, [business.business_id]: event.target.value }))} />
            <button className="text-button" disabled={busy || (inquiryDrafts[business.business_id] ?? "").trim().length < 10} onClick={() => void submitBusinessInquiry(business.business_id)}>Send inquiry</button>
          </article>) : <p className="muted">No approved business directory listings yet.</p>}
          <div className="subheading">BUSINESS INQUIRY INBOX</div>
          {businessInquiries.length ? businessInquiries.slice(0, 10).map((inquiry) => <article className="earning-item" key={inquiry.inquiry_id}>
            <strong>{inquiry.business_name} · {inquiry.status}</strong><p>{inquiry.message}</p>
            {inquiry.status === "open" ? <>
              <textarea aria-label="Reply to inquiry" rows={2} minLength={2} maxLength={4000} placeholder="Write a reply..." value={inquiryReplies[inquiry.inquiry_id] ?? ""} onChange={(event) => setInquiryReplies((current) => ({ ...current, [inquiry.inquiry_id]: event.target.value }))} />
              <button className="text-button" disabled={busy || (inquiryReplies[inquiry.inquiry_id] ?? "").trim().length < 2} onClick={() => void replyBusinessInquiry(inquiry.inquiry_id)}>Reply</button>
            </> : <p>{inquiry.reply}</p>}
          </article>) : <p className="muted">No customer inquiries received.</p>}
          <div className="subheading">MY SENT BUSINESS INQUIRIES</div>
          {sentBusinessInquiries.length ? sentBusinessInquiries.slice(0, 10).map((inquiry) => <article className="earning-item" key={inquiry.inquiry_id}>
            <strong>{inquiry.business_name} · {inquiry.status}</strong><p>{inquiry.message}</p>
            {inquiry.reply && <p><strong>Owner reply:</strong> {inquiry.reply}</p>}
          </article>) : <p className="muted">No sent inquiries yet.</p>}
        </div>
      </div>
      <div className="earning-columns">
        <div>
          <div className="subheading">WORLD PLUGIN / SELLER</div>
          <form className="earning-business-form" onSubmit={addPlugin}>
            <label htmlFor="earning-plugin-name">Plugin or automation name</label>
            <input id="earning-plugin-name" value={pluginName} onChange={(event) => setPluginName(event.target.value)} minLength={3} maxLength={120} required />
            <label htmlFor="earning-plugin-description">Description</label>
            <textarea id="earning-plugin-description" value={pluginDescription} onChange={(event) => setPluginDescription(event.target.value)} minLength={20} maxLength={3000} required rows={2} />
            <label htmlFor="earning-plugin-permissions">Requested capabilities (comma-separated identifiers)</label>
            <input id="earning-plugin-permissions" value={pluginPermissions} onChange={(event) => setPluginPermissions(event.target.value)} maxLength={1000} placeholder="e.g. storage.read, network.fetch" />
            <label htmlFor="earning-plugin-organization">Organization ID (optional; requires admin access)</label>
            <input id="earning-plugin-organization" value={pluginOrganizationId} onChange={(event) => setPluginOrganizationId(event.target.value)} maxLength={100} placeholder="Link package to an organization workspace" />
            <button className="secondary" type="submit" disabled={busy}>Save plugin submission</button>
          </form>
          {pluginSubmissions.map((plugin) => <article className="earning-item" key={plugin.submission_id}>
            <strong>{plugin.name} · {plugin.version}</strong><p>{plugin.status} · {plugin.organization_id ? `Organization ${plugin.organization_id}` : "No organization linked"}</p>
            {plugin.status === "draft" && <button className="text-button" disabled={busy} onClick={() => void requestPluginReview(plugin.submission_id)}>Request review</button>}
            {plugin.status === "approved_for_package_review" && plugin.organization_id && <div className="earning-plugin-upload">
              <label htmlFor={`plugin-package-${plugin.submission_id}`}>Upload ZIP package (max 5 MB)</label>
              <input id={`plugin-package-${plugin.submission_id}`} type="file" accept=".zip,application/zip" onChange={(event) => setPluginPackageFiles((current) => ({ ...current, [plugin.submission_id]: event.target.files?.[0] ?? null }))} />
              <button className="text-button" disabled={busy || !pluginPackageFiles[plugin.submission_id]} onClick={() => void uploadPluginPackage(plugin)}>Upload and validate package</button>
            </div>}
          </article>)}
        </div>
        <div>
          <div className="subheading">WORLD REVENUE / SANDBOX LEDGER</div>
          {revenueSummary.map((item) => <div className="earning-item" key={item.currency}>
            <strong>{item.currency} · Sandbox summary</strong>
            <p>Provider net: {formatMinorUnits(item.provider_net_minor, item.currency)} · Fees: {formatMinorUnits(item.platform_fee_minor, item.currency)}</p>
            <p>Buyer spend: {formatMinorUnits(item.buyer_spend_minor, item.currency)} · Captures: {item.provider_capture_count} · Refunds: {item.provider_refund_count}</p>
          </div>)}
          {ledger.length ? ledger.slice(0, 5).map((entry) => <div className="list-row" key={entry.entry_id}><strong>{entry.entry_type} · {entry.order_id.slice(0, 8)}</strong><span>{formatMinorUnits(entry.net_minor, entry.currency)}</span></div>) : <p className="muted">No signed sandbox payment events have been recorded.</p>}
          <small className="muted">Ledger data reflects signed sandbox events only; no live payment provider, currency conversion or payouts are connected.</small>
        </div>
      </div>
      {growth && <div className="earning-milestones"><div className="subheading">WORLD GROWTH</div>{growth.milestones.map((item) => <span className={item.achieved ? "milestone achieved" : "milestone"} key={item.id}>{item.achieved ? "✓" : "○"} {item.title}</span>)}</div>}
      <p className="earning-disclaimer">Skill evidence is unverified. Course completion is not accreditation. Matches are heuristic only. Business and plugin publication requires review. Payments, escrow and payouts are not integrated. No income is guaranteed.</p>
      <button className="text-button" onClick={() => void refresh(token)} disabled={busy}>Refresh earning workspace</button>
    </section>
  );
}
