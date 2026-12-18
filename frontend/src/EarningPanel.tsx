import { useCallback, useEffect, useState, type FormEvent } from "react";

type Course = {
  course_id: string;
  title: string;
  description: string;
  skill: string;
  level: string;
  lessons: Array<{ lesson_id: string; title: string }>;
};
type Learning = { course_id: string; title: string; status: string; progress_percent: number };
type Business = { business_id: string; name: string; category: string; status: string };
type Skill = { evidence_id: string; skill_name: string; verification_status: string };
type Match = { opportunity: { opportunity_id: string; title: string; category: string; country_code: string }; match_score: number; matched_skills: string[] };
type ReviewQueue = {
  trust_reviews: Array<{ review_id: string; evidence_id: string; skill_name: string; evidence_type: string; description: string; user_id: string }>;
  microbusinesses: Array<{ business_id: string; name: string; description: string; owner_user_id: string }>;
  plugin_submissions: Array<{ submission_id: string; name: string; version: string; description: string; seller_user_id: string }>;
  disputes: Array<{ dispute_id: string; order_id: string; reason: string; description: string; buyer_user_id: string; provider_user_id: string }>;
};

const apiBase = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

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
  const [businesses, setBusinesses] = useState<Business[]>([]);
  const [skills, setSkills] = useState<Skill[]>([]);
  const [matches, setMatches] = useState<Match[]>([]);
  const [growth, setGrowth] = useState<{ counts: Record<string, number>; milestones: Array<{ id: string; title: string; achieved: boolean }> } | null>(null);
  const [reviewQueue, setReviewQueue] = useState<ReviewQueue | null>(null);
  const [skillName, setSkillName] = useState("");
  const [businessName, setBusinessName] = useState("");
  const [businessDescription, setBusinessDescription] = useState("");

  const refresh = useCallback(async (session: string) => {
    setError("");
    try {
      const [courseResult, learningResult, businessResult, skillResult, matchResult, growthResult] = await Promise.all([
        call<{ items: Course[] }>("/hub/earning/learning/courses", session),
        call<{ items: Learning[] }>("/hub/earning/learning/me", session),
        call<{ items: Business[] }>("/hub/earning/microbusinesses/me", session),
        call<{ items: Skill[] }>("/hub/earning/skills/me", session),
        call<{ items: Match[] }>("/hub/earning/radar/matches", session),
        call<typeof growth>("/hub/earning/growth/me", session)
      ]);
      setCourses(courseResult.items);
      setLearning(learningResult.items);
      setBusinesses(businessResult.items);
      setSkills(skillResult.items);
      setMatches(matchResult.items);
      setGrowth(growthResult);
      let queue: ReviewQueue = { trust_reviews: [], microbusinesses: [], plugin_submissions: [], disputes: [] };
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

  async function addBusiness(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError(""); setNotice("");
    try {
      await call("/hub/earning/microbusinesses", token, {
        method: "POST", body: JSON.stringify({
          name: businessName, category: "digital-services",
          description: businessDescription, country_code: "CZ", currency: "EUR"
        })
      });
      setBusinessName(""); setBusinessDescription("");
      setNotice("Microbusiness draft created. Publication requires review.");
      await refresh(token);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not create microbusiness");
    } finally { setBusy(false); }
  }

  async function reviewItem(kind: "trust" | "business" | "plugin" | "dispute", id: string, decision: string) {
    setBusy(true); setError(""); setNotice("");
    const paths = {
      trust: `/hub/earning/review/trust/${encodeURIComponent(id)}/decision`,
      business: `/hub/earning/review/businesses/${encodeURIComponent(id)}/decision`,
      plugin: `/hub/earning/review/plugins/${encodeURIComponent(id)}/decision`,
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
        {reviewQueue.plugin_submissions.map((item) => <article className="earning-review-item" key={item.submission_id}>
          <div><strong>Plugin: {item.name} · {item.version}</strong><p>{item.description}</p></div>
          <div><button className="text-button" disabled={busy} onClick={() => void reviewItem("plugin", item.submission_id, "approved")}>Send to package review</button><button className="text-button danger-text" disabled={busy} onClick={() => void reviewItem("plugin", item.submission_id, "rejected")}>Reject</button></div>
        </article>)}
        {reviewQueue.disputes.map((item) => <article className="earning-review-item" key={item.dispute_id}>
          <div><strong>Order dispute: {item.reason}</strong><p>{item.description}</p></div>
          <div><button className="text-button" disabled={busy} onClick={() => void reviewItem("dispute", item.dispute_id, "resolved_buyer")}>Resolve for buyer</button><button className="text-button" disabled={busy} onClick={() => void reviewItem("dispute", item.dispute_id, "resolved_provider")}>Resolve for provider</button><button className="text-button danger-text" disabled={busy} onClick={() => void reviewItem("dispute", item.dispute_id, "closed_no_action")}>Close</button></div>
        </article>)}
        {!reviewQueue.trust_reviews.length && !reviewQueue.microbusinesses.length && !reviewQueue.plugin_submissions.length && !reviewQueue.disputes.length && <p className="muted">No pending reviews.</p>}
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
            return <article className="earning-item" key={course.course_id}>
              <strong>{course.title}</strong><p>{course.description}</p>
              <small>{course.level.toUpperCase()} · {course.lessons.length} lessons · {progress ? `${progress.progress_percent}% complete` : "Not started"}</small>
              {!progress && <button className="text-button" disabled={busy} onClick={() => void enroll(course.course_id)}>Start learning path</button>}
            </article>;
          })}
        </div>
        <div>
          <div className="subheading">WORLD OPPORTUNITY RADAR</div>
          {matches.length ? matches.slice(0, 5).map((match) => <article className="earning-item" key={match.opportunity.opportunity_id}>
            <strong>{match.opportunity.title}</strong><p>{match.opportunity.category} · {match.opportunity.country_code}</p>
            <small>{match.match_score}% keyword match · not a hiring decision</small>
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
          {skills.map((skill) => <div className="list-row" key={skill.evidence_id}><strong>{skill.skill_name}</strong><span>{skill.verification_status}</span></div>)}
        </div>
        <div>
          <div className="subheading">WORLD MICROBUSINESS</div>
          <form className="earning-business-form" onSubmit={addBusiness}>
            <label htmlFor="earning-business-name">Business draft name</label>
            <input id="earning-business-name" value={businessName} onChange={(event) => setBusinessName(event.target.value)} minLength={2} maxLength={160} required />
            <label htmlFor="earning-business-description">Description</label>
            <textarea id="earning-business-description" value={businessDescription} onChange={(event) => setBusinessDescription(event.target.value)} minLength={10} maxLength={3000} required rows={2} />
            <button className="secondary" type="submit" disabled={busy}>Create draft</button>
          </form>
          {businesses.map((business) => <div className="list-row" key={business.business_id}><strong>{business.name}</strong><span>{business.status}</span></div>)}
        </div>
      </div>
      {growth && <div className="earning-milestones"><div className="subheading">WORLD GROWTH</div>{growth.milestones.map((item) => <span className={item.achieved ? "milestone achieved" : "milestone"} key={item.id}>{item.achieved ? "✓" : "○"} {item.title}</span>)}</div>}
      <p className="earning-disclaimer">Skill evidence is unverified. Course completion is not accreditation. Matches are heuristic only. Business and plugin publication requires review. Payments, escrow and payouts are not integrated. No income is guaranteed.</p>
      <button className="text-button" onClick={() => void refresh(token)} disabled={busy}>Refresh earning workspace</button>
    </section>
  );
}
