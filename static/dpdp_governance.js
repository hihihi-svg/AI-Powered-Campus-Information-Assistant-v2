/* global React */
/**
 * DPDP Privacy & Governance Centre — Integrated React Module
 * Digital Personal Data Protection Act, 2023 — Privacy, Rights and Accountability
 *
 * Mounted directly inside the existing RVCE Campus Information Assistant SPA
 * (static/index.html) without creating a separate application or resetting chat state.
 */
(function () {
  const { useState, useEffect, useCallback } = React;

  const MODULES = [
    { id: "notice", code: "A", label: "Privacy Notice", short: "Notice & Purpose" },
    { id: "consent", code: "B", label: "Consent Management", short: "Affirmative Consent" },
    { id: "inventory", code: "C", label: "Data Inventory", short: "Storage & Retention" },
    { id: "rights", code: "D", label: "Data Principal Rights", short: "Access, Correct, Erase" },
    { id: "children", code: "E", label: "Children's Data Protection", short: "Under-18 Safeguards" },
    { id: "security", code: "F", label: "Data Security", short: "Controls & RBAC" },
    { id: "retention", code: "G", label: "Data Retention & Erasure", short: "Lifecycle & Scope" },
    { id: "breach", code: "H", label: "Breach Management", short: "Simulated Incidents" },
    { id: "grievance", code: "I", label: "Grievance Redressal", short: "Complaints & SLA" },
    { id: "audit", code: "J", label: "Audit & Accountability", short: "Immutable Log" },
  ];

  const DEMO_SEQUENCE = [
    { step: 1, title: "Open Chatbot", desc: "Start in RVCE Campus Assistant chat interface.", module: null },
    { step: 2, title: "Enter DPDP Governance Centre", desc: "Sign in with Demo Student role.", module: "notice" },
    { step: 3, title: "Review Privacy Notice", desc: "Inspect DPDP Section 5 notice v1.0.0.", module: "notice" },
    { step: 4, title: "Record Affirmative Consent", desc: "Acknowledge notice and grant optional consent.", module: "consent" },
    { step: 5, title: "Inspect Data Inventory", desc: "Review Qdrant, SQLite, River, and MLflow categories.", module: "inventory" },
    { step: 6, title: "Submit Access Request", desc: "Compile Section 11 personal data summary.", module: "rights" },
    { step: 7, title: "Submit Correction Request", desc: "Update synthetic student profile fields.", module: "rights" },
    { step: 8, title: "Submit Scoped Erasure Request", desc: "Anonymize personal profile while preserving Qdrant corpus.", module: "rights" },
    { step: 9, title: "Check Request & Retention Status", desc: "Verify request statuses & shared corpus protection.", module: "retention" },
    { step: 10, title: "Inspect Immutable Audit Trail", desc: "Verify SHA-256 hash-chained audit events.", module: "audit" },
  ];

  function StatusBadge({ value }) {
    const v = String(value || "unknown").toLowerCase();
    let cls = "bg-slate-100 text-slate-700 border-slate-200";
    if (["completed", "granted", "verified", "resolved", "implemented", "success", "active", "intact"].some((k) => v.includes(k))) {
      cls = "bg-emerald-50 text-emerald-700 border-emerald-200";
    } else if (["pending", "in_review", "under_review", "investigating", "partially", "contained", "open", "submitted", "medium"].some((k) => v.includes(k))) {
      cls = "bg-amber-50 text-amber-800 border-amber-200";
    } else if (["withdrawn", "rejected", "denied", "error", "failed", "high", "critical", "revoked", "erased"].some((k) => v.includes(k))) {
      cls = "bg-rose-50 text-rose-700 border-rose-200";
    } else if (["low", "simulated"].some((k) => v.includes(k))) {
      cls = "bg-sky-50 text-sky-700 border-sky-200";
    }
    return (
      <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium border ${cls}`}>
        {String(value || "N/A").replace(/_/g, " ")}
      </span>
    );
  }

  function EmptyState({ title, subtitle }) {
    return (
      <div className="text-center py-8 px-4 border border-dashed border-slate-200 rounded-xl bg-slate-50/70">
        <p className="text-sm font-medium text-slate-700">{title}</p>
        {subtitle && <p className="text-xs text-slate-500 mt-1">{subtitle}</p>}
      </div>
    );
  }

  function AuthGate({ onDemoLogin, demoAccounts, busy }) {
    return (
      <div className="bg-white border border-slate-200 rounded-xl p-6 text-center space-y-4 shadow-2xs">
        <div className="w-11 h-11 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-700 mx-auto flex items-center justify-center">
          <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
          </svg>
        </div>
        <div>
          <h3 className="text-sm font-semibold text-slate-900">Authentication Required for This Module</h3>
          <p className="text-xs text-slate-500 mt-1 max-w-md mx-auto">
            Role-based access controls protect personal consent records, rights submissions, grievances, incidents, and audit trails. Select a synthetic academic demo account below to authenticate.
          </p>
        </div>
        <div className="flex flex-wrap justify-center gap-2 pt-1">
          {(demoAccounts || []).map((acc) => (
            <button
              key={acc.username}
              disabled={busy}
              onClick={() => onDemoLogin(acc.username)}
              className="px-3 py-1.5 rounded-lg text-xs font-medium bg-emerald-600 hover:bg-emerald-700 text-white transition-colors disabled:opacity-50"
            >
              Sign in: {acc.display_name} ({acc.role})
            </button>
          ))}
        </div>
      </div>
    );
  }

  function DPDPGovernanceCentre({ onBackToChat }) {
    const [activeModule, setActiveModule] = useState("notice");
    const [showDemoGuide, setShowDemoGuide] = useState(false);

    // Auth state (persisted in sessionStorage so Back-to-Chat preserves login too)
    const [token, setToken] = useState(() => sessionStorage.getItem("dpdp_token") || "");
    const [currentUser, setCurrentUser] = useState(null);
    const [profile, setProfile] = useState(null);
    const [demoAccounts, setDemoAccounts] = useState([]);
    const [showLoginModal, setShowLoginModal] = useState(false);
    const [loginForm, setLoginForm] = useState({ username: "student_demo", password: "" });

    // Data state
    const [statusData, setStatusData] = useState(null);
    const [noticeData, setNoticeData] = useState(null);
    const [inventoryData, setInventoryData] = useState(null);
    const [securityData, setSecurityData] = useState(null);
    const [childrenData, setChildrenData] = useState(null);
    const [consentData, setConsentData] = useState(null);
    const [rightsData, setRightsData] = useState(null);
    const [retentionData, setRetentionData] = useState(null);
    const [incidentsData, setIncidentsData] = useState(null);
    const [grievancesData, setGrievancesData] = useState(null);
    const [auditData, setAuditData] = useState(null);

    // UI feedback state
    const [loading, setLoading] = useState(false);
    const [busyAction, setBusyAction] = useState(false);
    const [toast, setToast] = useState(null);
    const [errorBanner, setErrorBanner] = useState(null);

    // Interactive form states
    const [consentPurpose, setConsentPurpose] = useState("personalized_profile_context");
    const [noticeAck, setNoticeAck] = useState(false);
    const [affirmativeConsent, setAffirmativeConsent] = useState(false);

    const [accessNotes, setAccessNotes] = useState("Requesting full DPDP Section 11 personal data summary.");
    const [lastAccessExport, setLastAccessExport] = useState(null);
    const [correctionForm, setCorrectionForm] = useState({
      display_name: "",
      department: "",
      semester: "",
      preferred_contact: "",
      reason: "Updating academic semester & department metadata",
    });
    const [erasureReason, setErasureReason] = useState("Academic demo: testing scoped erasure of optional profile data.");
    const [erasureConfirm, setErasureConfirm] = useState(false);

    const [grievanceForm, setGrievanceForm] = useState({
      category: "Data Accuracy & Citation",
      subject: "",
      description: "",
    });
    const [parentalForm, setParentalForm] = useState({
      synthetic_minor_ref: "SYNTHETIC-APPLICANT-U18-002",
      age_band: "16-17 (Synthetic Prospective Applicant)",
      verification_method: "Simulated DigiLocker / Guardian Token",
      purpose_scope: "Admissions FAQ & Eligibility Guidance Only",
      confirm_synthetic_only: false,
    });
    const [incidentForm, setIncidentForm] = useState({
      category: "Access Control Drill (Simulated)",
      title: "",
      severity: "low",
      response_actions: "Verified RBAC denial and audit log capture.",
      board_notification_status: "Not Required (Simulated Drill)",
      principal_notification_status: "Not Required (Simulated Drill)",
    });

    const notify = (type, message) => {
      setToast({ type, message });
      setTimeout(() => setToast(null), 5000);
    };

    const apiFetch = useCallback(
      async (url, options = {}, overrideToken = null) => {
        const activeTok = overrideToken !== null ? overrideToken : token;
        const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
        if (activeTok) {
          headers["Authorization"] = `Bearer ${activeTok}`;
        }
        const res = await fetch(url, { ...options, headers });
        const text = await res.text();
        let data = null;
        try {
          data = text ? JSON.parse(text) : null;
        } catch (_) {
          data = { detail: text };
        }
        if (!res.ok) {
          const msg = (data && data.detail) || `HTTP ${res.status} error`;
          throw new Error(msg);
        }
        return data;
      },
      [token]
    );

    // Load public data + overview metrics + demo accounts
    const loadPublicData = useCallback(async () => {
      setLoading(true);
      setErrorBanner(null);
      try {
        const [st, notice, inv, sec, child, demo] = await Promise.all([
          apiFetch("/governance/status", {}, ""),
          apiFetch("/governance/privacy-notice", {}, ""),
          apiFetch("/governance/data-inventory", {}, ""),
          apiFetch("/governance/security", {}, ""),
          apiFetch("/governance/children-protection", {}, ""),
          apiFetch("/governance/auth/demo-accounts", {}, ""),
        ]);
        setStatusData(st);
        setNoticeData(notice);
        setInventoryData(inv);
        setSecurityData(sec);
        setChildrenData(child);
        setDemoAccounts(demo.accounts || []);
      } catch (err) {
        setErrorBanner(`Failed to load governance overview: ${err.message}`);
      } finally {
        setLoading(false);
      }
    }, [apiFetch]);

    // Load authenticated module data
    const loadAuthData = useCallback(
      async (activeTok) => {
        const tok = activeTok !== undefined ? activeTok : token;
        if (!tok) {
          setCurrentUser(null);
          setProfile(null);
          setConsentData(null);
          setRightsData(null);
          setRetentionData(null);
          setIncidentsData(null);
          setGrievancesData(null);
          setAuditData(null);
          return;
        }
        try {
          const me = await apiFetch("/governance/auth/me", {}, tok);
          setCurrentUser(me.user);
          setProfile(me.profile);
          if (me.profile) {
            setCorrectionForm((prev) => ({
              ...prev,
              display_name: me.profile.display_name || "",
              department: me.profile.department || "",
              semester: me.profile.semester || "",
              preferred_contact: me.profile.preferred_contact || "",
            }));
          }
          const [cons, rights, ret, inc, grv, aud, st] = await Promise.all([
            apiFetch("/governance/consent/history", {}, tok),
            apiFetch("/governance/rights/requests", {}, tok),
            apiFetch("/governance/retention", {}, tok),
            apiFetch("/governance/incidents", {}, tok),
            apiFetch("/governance/grievances", {}, tok),
            apiFetch("/governance/audit?limit=100", {}, tok),
            apiFetch("/governance/status", {}, tok),
          ]);
          setConsentData(cons);
          setRightsData(rights);
          setRetentionData(ret);
          setIncidentsData(inc);
          setGrievancesData(grv);
          setAuditData(aud);
          setStatusData(st);
        } catch (err) {
          // Expired or invalid token
          sessionStorage.removeItem("dpdp_token");
          setToken("");
          setCurrentUser(null);
        }
      },
      [apiFetch, token]
    );

    useEffect(() => {
      loadPublicData();
    }, [loadPublicData]);

    useEffect(() => {
      if (token) {
        loadAuthData(token);
      }
    }, [token, loadAuthData]);

    const handleDemoLogin = async (username) => {
      setBusyAction(true);
      setErrorBanner(null);
      try {
        const res = await apiFetch(
          "/governance/auth/demo-login",
          { method: "POST", body: JSON.stringify({ username }) },
          ""
        );
        sessionStorage.setItem("dpdp_token", res.access_token);
        setToken(res.access_token);
        await loadAuthData(res.access_token);
        notify("success", `Signed in as ${res.user.display_name} (${res.user.role}).`);
      } catch (err) {
        setErrorBanner(err.message);
      } finally {
        setBusyAction(false);
      }
    };

    const handlePasswordLogin = async (e) => {
      e.preventDefault();
      setBusyAction(true);
      setErrorBanner(null);
      try {
        const res = await apiFetch(
          "/governance/auth/login",
          { method: "POST", body: JSON.stringify(loginForm) },
          ""
        );
        sessionStorage.setItem("dpdp_token", res.access_token);
        setToken(res.access_token);
        setShowLoginModal(false);
        setLoginForm({ username: "student_demo", password: "" });
        await loadAuthData(res.access_token);
        notify("success", `Authenticated as ${res.user.display_name}.`);
      } catch (err) {
        setErrorBanner(err.message);
      } finally {
        setBusyAction(false);
      }
    };

    const handleLogout = async () => {
      setBusyAction(true);
      try {
        if (token) {
          await apiFetch("/governance/auth/logout", { method: "POST" });
        }
      } catch (_) {}
      sessionStorage.removeItem("dpdp_token");
      setToken("");
      await loadAuthData("");
      await loadPublicData();
      setBusyAction(false);
      notify("success", "Signed out of DPDP Governance Centre.");
    };

    // Action handlers
    const handleGrantConsent = async (e) => {
      e.preventDefault();
      setBusyAction(true);
      setErrorBanner(null);
      try {
        const rec = await apiFetch("/governance/consent", {
          method: "POST",
          body: JSON.stringify({
            purpose_code: consentPurpose,
            notice_version: noticeData?.version || "1.0.0",
            notice_acknowledged: noticeAck,
            affirmative_consent: affirmativeConsent,
          }),
        });
        setNoticeAck(false);
        setAffirmativeConsent(false);
        await loadAuthData();
        notify("success", `Affirmative consent recorded (${rec.consent_id}).`);
      } catch (err) {
        setErrorBanner(err.message);
      } finally {
        setBusyAction(false);
      }
    };

    const handleWithdrawConsent = async (consentId) => {
      setBusyAction(true);
      setErrorBanner(null);
      try {
        await apiFetch("/governance/consent/withdraw", {
          method: "POST",
          body: JSON.stringify({
            consent_id: consentId,
            reason: "Withdrawn by Data Principal via Governance Centre",
          }),
        });
        await loadAuthData();
        notify("success", `Consent ${consentId} withdrawn and logged in audit trail.`);
      } catch (err) {
        setErrorBanner(err.message);
      } finally {
        setBusyAction(false);
      }
    };

    const handleAccessRequest = async (e) => {
      e.preventDefault();
      setBusyAction(true);
      setErrorBanner(null);
      try {
        const res = await apiFetch("/governance/rights/access", {
          method: "POST",
          body: JSON.stringify({ details: accessNotes }),
        });
        setLastAccessExport(res.data_export || null);
        await loadAuthData();
        notify("success", `Access request ${res.request_id} completed.`);
      } catch (err) {
        setErrorBanner(err.message);
      } finally {
        setBusyAction(false);
      }
    };

    const handleCorrectionRequest = async (e) => {
      e.preventDefault();
      setBusyAction(true);
      setErrorBanner(null);
      try {
        const res = await apiFetch("/governance/rights/correction", {
          method: "POST",
          body: JSON.stringify(correctionForm),
        });
        await loadAuthData();
        notify("success", `Correction request ${res.request_id} applied to profile.`);
      } catch (err) {
        setErrorBanner(err.message);
      } finally {
        setBusyAction(false);
      }
    };

    const handleErasureRequest = async (e) => {
      e.preventDefault();
      setBusyAction(true);
      setErrorBanner(null);
      try {
        const res = await apiFetch("/governance/rights/erasure", {
          method: "POST",
          body: JSON.stringify({
            reason: erasureReason,
            confirm_scoped_erasure: erasureConfirm,
          }),
        });
        setErasureConfirm(false);
        await loadAuthData();
        notify("success", `Scoped erasure ${res.request_id} completed. Shared campus corpus preserved.`);
      } catch (err) {
        setErrorBanner(err.message);
      } finally {
        setBusyAction(false);
      }
    };

    const handleSubmitGrievance = async (e) => {
      e.preventDefault();
      setBusyAction(true);
      setErrorBanner(null);
      try {
        const res = await apiFetch("/governance/grievances", {
          method: "POST",
          body: JSON.stringify(grievanceForm),
        });
        setGrievanceForm({ category: "Data Accuracy & Citation", subject: "", description: "" });
        await loadAuthData();
        notify("success", `Grievance submitted — Ref: ${res.grievance_ref}`);
      } catch (err) {
        setErrorBanner(err.message);
      } finally {
        setBusyAction(false);
      }
    };

    const handleResolveGrievance = async (ref) => {
      setBusyAction(true);
      setErrorBanner(null);
      try {
        await apiFetch(`/governance/grievances/${ref}/resolve`, {
          method: "POST",
          body: JSON.stringify({
            status: "resolved",
            resolution_notes: "Reviewed by DPO Officer (Demo); verified privacy safeguards and closed.",
          }),
        });
        await loadAuthData();
        notify("success", `Grievance ${ref} marked resolved.`);
      } catch (err) {
        setErrorBanner(err.message);
      } finally {
        setBusyAction(false);
      }
    };

    const handleParentalConsent = async (e) => {
      e.preventDefault();
      setBusyAction(true);
      setErrorBanner(null);
      try {
        const res = await apiFetch("/governance/children-protection/parental-consent", {
          method: "POST",
          body: JSON.stringify(parentalForm),
        });
        setParentalForm((p) => ({ ...p, confirm_synthetic_only: false }));
        await loadPublicData();
        await loadAuthData();
        notify("success", `Simulated verifiable parental consent recorded (${res.record_id}).`);
      } catch (err) {
        setErrorBanner(err.message);
      } finally {
        setBusyAction(false);
      }
    };

    const handleCreateIncident = async (e) => {
      e.preventDefault();
      setBusyAction(true);
      setErrorBanner(null);
      try {
        const res = await apiFetch("/governance/incidents", {
          method: "POST",
          body: JSON.stringify(incidentForm),
        });
        setIncidentForm((prev) => ({ ...prev, title: "" }));
        await loadAuthData();
        notify("success", `Synthetic incident drill logged (${res.incident_id}).`);
      } catch (err) {
        setErrorBanner(err.message);
      } finally {
        setBusyAction(false);
      }
    };

    const handleAdvanceIncident = async (incId, nextStatus) => {
      setBusyAction(true);
      setErrorBanner(null);
      try {
        await apiFetch(`/governance/incidents/${incId}`, {
          method: "PATCH",
          body: JSON.stringify({ investigation_status: nextStatus }),
        });
        await loadAuthData();
        notify("success", `Incident ${incId} updated to '${nextStatus}'.`);
      } catch (err) {
        setErrorBanner(err.message);
      } finally {
        setBusyAction(false);
      }
    };

    // Format overview stat (distinguishes unavailable/null from real 0)
    const fmtMetric = (val) => (val === null || val === undefined ? "Unavailable" : val);

    const kpiCards = [
      { label: "Total Rights Requests", value: fmtMetric(statusData?.total_rights_requests), sub: "Access, Correction, Erasure" },
      { label: "Pending Requests", value: fmtMetric(statusData?.pending_requests), sub: "Submitted / In Review" },
      { label: "Completed Requests", value: fmtMetric(statusData?.completed_requests), sub: "Fulfilled workflows" },
      { label: "Consent Records", value: fmtMetric(statusData?.consent_records), sub: statusData ? `${statusData.active_consents} active / ${statusData.withdrawn_consents} withdrawn` : "Unavailable" },
      { label: "Erasure Requests", value: fmtMetric(statusData?.erasure_requests), sub: "Scoped personal erasure" },
      { label: "Grievances", value: fmtMetric(statusData?.grievances), sub: statusData ? `${statusData.open_grievances} open / ${statusData.resolved_grievances} resolved` : "Unavailable" },
      { label: "Security Incidents", value: fmtMetric(statusData?.security_incidents), sub: "Synthetic drills only" },
      { label: "Governance Controls", value: statusData ? `${statusData.controls_implemented}/${statusData.controls_total}` : "Unavailable", sub: statusData ? `${statusData.controls_partial} partial • Audit ${statusData.audit_chain_intact ? "Intact" : "Check"}` : "Unavailable" },
    ];

    const isOfficer = currentUser && ["dpo", "security_admin"].includes(currentUser.role);

    return (
      <div className="h-full flex flex-col bg-slate-50 text-slate-800 overflow-hidden">
        {/* Institutional Header */}
        <header className="bg-white border-b border-slate-200 px-4 sm:px-6 py-3 shrink-0 z-20 shadow-2xs">
          <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <button
                onClick={onBackToChat}
                className="px-3 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-100 text-slate-700 text-xs font-semibold flex items-center gap-1.5 transition-colors"
                title="Return to Campus Assistant Chat (preserves conversation)"
              >
                <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M15 19l-7-7 7-7" />
                </svg>
                <span>Back to Chat</span>
              </button>
              <div className="w-9 h-9 rounded-xl bg-gradient-to-tr from-emerald-600 to-teal-500 text-white flex items-center justify-center shadow-sm shrink-0">
                <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
                </svg>
              </div>
              <div>
                <h1 className="text-sm sm:text-base font-bold text-slate-900 leading-tight">
                  DPDP Privacy &amp; Governance Centre
                </h1>
                <p className="text-[11px] sm:text-xs text-slate-500">
                  Digital Personal Data Protection Act, 2023 — Privacy, Rights and Accountability
                </p>
              </div>
            </div>

            {/* Identity & Demo Controls */}
            <div className="flex flex-wrap items-center gap-2">
              <button
                onClick={() => setShowDemoGuide((s) => !s)}
                className={`px-2.5 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                  showDemoGuide
                    ? "bg-emerald-600 text-white border-emerald-600"
                    : "bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100"
                }`}
              >
                Demo Walkthrough (10 Steps)
              </button>

              {currentUser ? (
                <div className="flex items-center gap-2 bg-slate-100 border border-slate-200 rounded-lg px-2.5 py-1">
                  <div className="text-right">
                    <div className="text-xs font-semibold text-slate-800 leading-tight">{currentUser.display_name}</div>
                    <div className="text-[10px] text-emerald-700 font-medium uppercase tracking-wide">{currentUser.role.replace("_", " ")}</div>
                  </div>
                  <button
                    onClick={handleLogout}
                    disabled={busyAction}
                    className="px-2 py-1 rounded bg-white hover:bg-rose-50 text-slate-600 hover:text-rose-700 border border-slate-200 text-[11px] font-medium"
                  >
                    Sign Out
                  </button>
                </div>
              ) : (
                <div className="flex items-center gap-1.5">
                  <button
                    onClick={() => handleDemoLogin("student_demo")}
                    disabled={busyAction}
                    className="px-2.5 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium transition-colors"
                  >
                    Demo Student Login
                  </button>
                  <button
                    onClick={() => setShowLoginModal(true)}
                    className="px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-medium"
                  >
                    Switch Role / Login
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        {/* Scrollable Body */}
        <div className="flex-1 overflow-y-auto">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 py-5 space-y-5">
            {/* Academic Simulation Banner */}
            <div className="bg-sky-50 border border-sky-200 rounded-xl px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-sky-900">
              <div>
                <span className="font-semibold">Academic Demonstration Mode:</span> Uses synthetic demo accounts &amp; simulated incident drills. Accounts for phased commencement of the DPDP Act, 2023 and Rules — does not represent legal certification.
              </div>
              {currentUser && (
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-[11px] text-sky-700 font-medium">Switch Demo Role:</span>
                  {demoAccounts.map((acc) => (
                    <button
                      key={acc.username}
                      disabled={busyAction || acc.username === currentUser.username}
                      onClick={() => handleDemoLogin(acc.username)}
                      className={`px-2 py-0.5 rounded text-[11px] font-medium border transition-colors ${
                        acc.username === currentUser.username
                          ? "bg-sky-700 text-white border-sky-700"
                          : "bg-white text-sky-800 border-sky-200 hover:bg-sky-100"
                      }`}
                    >
                      {acc.role.replace("_", " ")}
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* Toast & Error Alerts */}
            {toast && (
              <div className={`px-4 py-2.5 rounded-xl text-xs font-medium border flex items-center justify-between ${
                toast.type === "success" ? "bg-emerald-50 border-emerald-200 text-emerald-800" : "bg-rose-50 border-rose-200 text-rose-800"
              }`}>
                <span>{toast.message}</span>
                <button onClick={() => setToast(null)} className="font-bold ml-3">&times;</button>
              </div>
            )}
            {errorBanner && (
              <div className="px-4 py-2.5 rounded-xl text-xs font-medium bg-rose-50 border border-rose-200 text-rose-800 flex items-center justify-between">
                <span>Error: {errorBanner}</span>
                <button onClick={() => setErrorBanner(null)} className="font-bold ml-3">&times;</button>
              </div>
            )}

            {/* Collapsible 10-Step Guided Demo Walkthrough */}
            {showDemoGuide && (
              <div className="bg-white border border-emerald-200 rounded-xl p-4 shadow-2xs space-y-3">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-semibold text-emerald-900">Guided 10-Step DPDP Demonstration Sequence</h2>
                  <button onClick={() => setShowDemoGuide(false)} className="text-xs text-slate-500 hover:text-slate-800">Close</button>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2">
                  {DEMO_SEQUENCE.map((item) => (
                    <button
                      key={item.step}
                      onClick={() => item.module && setActiveModule(item.module)}
                      className="text-left p-2.5 rounded-lg border border-slate-200 hover:border-emerald-300 hover:bg-emerald-50/40 transition-colors"
                    >
                      <div className="text-[11px] font-bold text-emerald-700">Step {item.step}: {item.title}</div>
                      <div className="text-[11px] text-slate-500 mt-0.5">{item.desc}</div>
                    </button>
                  ))}
                </div>
              </div>
            )}

            {/* Governance Overview KPI Strip */}
            <section aria-label="Governance Overview">
              <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2.5">
                {kpiCards.map((c) => (
                  <div key={c.label} className="bg-white border border-slate-200 rounded-xl p-3 shadow-2xs">
                    <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-500 leading-tight">{c.label}</div>
                    <div className="text-lg font-bold text-slate-900 mt-1">{loading && !statusData ? "…" : c.value}</div>
                    <div className="text-[10px] text-slate-400 mt-0.5 truncate" title={c.sub}>{c.sub}</div>
                  </div>
                ))}
              </div>
            </section>

            {/* Main Workspace: Sidebar Nav + Active Module Panel */}
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
              {/* Navigation Sidebar (horizontal scroll on mobile, vertical on desktop) */}
              <nav className="lg:col-span-3 bg-white border border-slate-200 rounded-xl p-2 shadow-2xs flex lg:flex-col gap-1 overflow-x-auto lg:overflow-visible">
                {MODULES.map((m) => {
                  const active = activeModule === m.id;
                  return (
                    <button
                      key={m.id}
                      onClick={() => setActiveModule(m.id)}
                      className={`text-left px-3 py-2 rounded-lg transition-colors flex items-center gap-2.5 shrink-0 lg:w-full ${
                        active
                          ? "bg-emerald-600 text-white shadow-2xs"
                          : "text-slate-700 hover:bg-slate-100"
                      }`}
                    >
                      <span className={`w-6 h-6 rounded-md text-xs font-bold flex items-center justify-center shrink-0 ${
                        active ? "bg-white/20 text-white" : "bg-slate-100 text-slate-600"
                      }`}>
                        {m.code}
                      </span>
                      <div className="min-w-0">
                        <div className="text-xs font-semibold truncate">{m.label}</div>
                        <div className={`text-[10px] truncate hidden lg:block ${active ? "text-emerald-100" : "text-slate-400"}`}>
                          {m.short}
                        </div>
                      </div>
                    </button>
                  );
                })}
              </nav>

              {/* Module Content Area */}
              <main className="lg:col-span-9 space-y-4 min-w-0">
                {/* MODULE A: Privacy Notice */}
                {activeModule === "notice" && (
                  <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-2xs space-y-4">
                    <div className="flex flex-wrap items-start justify-between gap-2 border-b border-slate-100 pb-3">
                      <div>
                        <h2 className="text-base font-bold text-slate-900">A. Privacy Notice (DPDP Section 5)</h2>
                        <p className="text-xs text-slate-500 mt-0.5">{noticeData?.statutory_basis}</p>
                      </div>
                      <div className="flex items-center gap-2">
                        <StatusBadge value={`Version ${noticeData?.version || "1.0.0"}`} />
                        <span className="text-[11px] text-slate-400">Effective: {noticeData?.effective_date || "—"}</span>
                      </div>
                    </div>

                    {!noticeData ? (
                      <EmptyState title="Loading privacy notice..." />
                    ) : (
                      <div className="space-y-4 text-xs">
                        <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-amber-900">
                          <strong>Notice Scope:</strong> {noticeData.disclaimer}
                        </div>

                        <div>
                          <h3 className="font-semibold text-slate-800 mb-2">1. What Personal Data Is Collected</h3>
                          <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
                            {noticeData.personal_data_collected.map((item, idx) => (
                              <div key={idx} className="p-3 rounded-lg bg-slate-50 border border-slate-200 space-y-1">
                                <div className="font-semibold text-slate-800">{item.category}</div>
                                <div className="text-slate-600">{item.examples}</div>
                                <div className="text-[11px] text-slate-500 pt-1 border-t border-slate-200/70">{item.required}</div>
                              </div>
                            ))}
                          </div>
                        </div>

                        <div>
                          <h3 className="font-semibold text-slate-800 mb-2">2. Why It Is Collected &amp; Applicable Legal Basis</h3>
                          <div className="overflow-x-auto border border-slate-200 rounded-lg">
                            <table className="w-full text-left border-collapse">
                              <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                                <tr>
                                  <th className="p-2.5 font-semibold">Processing Purpose</th>
                                  <th className="p-2.5 font-semibold">Legal Basis</th>
                                  <th className="p-2.5 font-semibold">Consent Required?</th>
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-slate-100">
                                {noticeData.processing_purposes.map((p) => (
                                  <tr key={p.purpose_code}>
                                    <td className="p-2.5 font-medium text-slate-800">{p.label}</td>
                                    <td className="p-2.5 text-slate-600">{p.legal_basis}</td>
                                    <td className="p-2.5">
                                      <StatusBadge value={p.consent_required ? "Yes — Affirmative Consent" : "No — Non-Consent Basis"} />
                                    </td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        </div>

                        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                          <div className="p-3.5 rounded-lg border border-slate-200 bg-slate-50/70 space-y-1.5">
                            <h3 className="font-semibold text-slate-800">3. How It Is Processed &amp; Where Stored</h3>
                            <p><strong>Inference:</strong> {noticeData.processing_and_storage.inference_mode}</p>
                            <p><strong>Vector DB:</strong> {noticeData.processing_and_storage.vector_database}</p>
                            <p><strong>Governance DB:</strong> {noticeData.processing_and_storage.governance_database}</p>
                            <p><strong>Observability:</strong> {noticeData.processing_and_storage.observability_privacy}</p>
                          </div>
                          <div className="p-3.5 rounded-lg border border-slate-200 bg-slate-50/70 space-y-1.5">
                            <h3 className="font-semibold text-slate-800">4. Retention &amp; Grievance Contact</h3>
                            <ul className="list-disc pl-4 space-y-1 text-slate-600">
                              {noticeData.retention_summary.map((r, i) => <li key={i}>{r}</li>)}
                            </ul>
                            <div className="pt-2 mt-2 border-t border-slate-200">
                              <div className="font-semibold text-slate-800">{noticeData.data_fiduciary.grievance_officer}</div>
                              <div className="text-slate-600">Email: <code className="bg-white px-1 rounded">{noticeData.data_fiduciary.contact_email}</code></div>
                              <div className="text-slate-500 text-[11px]">{noticeData.data_fiduciary.response_sla}</div>
                            </div>
                          </div>
                        </div>

                        <div className="flex justify-end pt-1">
                          <button
                            onClick={() => setActiveModule("consent")}
                            className="px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-semibold text-xs"
                          >
                            Proceed to Consent Management &rarr;
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {/* MODULE B: Consent Management */}
                {activeModule === "consent" && (
                  <div className="space-y-4">
                    {!currentUser ? (
                      <AuthGate onDemoLogin={handleDemoLogin} demoAccounts={demoAccounts} busy={busyAction} />
                    ) : (
                      <>
                        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-2xs space-y-4">
                          <div className="border-b border-slate-100 pb-3">
                            <h2 className="text-base font-bold text-slate-900">B. Consent Management (DPDP Section 6)</h2>
                            <p className="text-xs text-slate-500 mt-0.5">
                              Record affirmative consent only where consent is the applicable legal basis. Public campus Q&amp;A and statutory rights processing do not rely on consent.
                            </p>
                          </div>

                          <form onSubmit={handleGrantConsent} className="space-y-3 text-xs">
                            <div>
                              <label className="block font-semibold text-slate-700 mb-1">Select Optional Consent-Based Purpose</label>
                              <select
                                value={consentPurpose}
                                onChange={(e) => setConsentPurpose(e.target.value)}
                                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs bg-white"
                              >
                                <option value="personalized_profile_context">Optional Student Profile &amp; Department Preferences (DPDP Sec. 6)</option>
                                <option value="quality_feedback_logging">Optional RAG Response Quality Feedback &amp; Evaluation (DPDP Sec. 6)</option>
                              </select>
                            </div>

                            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 space-y-2">
                              <label className="flex items-start gap-2 cursor-pointer">
                                <input
                                  type="checkbox"
                                  checked={noticeAck}
                                  onChange={(e) => setNoticeAck(e.target.checked)}
                                  className="mt-0.5 rounded text-emerald-600"
                                />
                                <span>
                                  <strong>Step 1 (Privacy Notice v{noticeData?.version || "1.0.0"}):</strong> I have reviewed the DPDP Privacy Notice explaining what personal data is processed, retention rules, and withdrawal rights.
                                </span>
                              </label>
                              <label className="flex items-start gap-2 cursor-pointer">
                                <input
                                  type="checkbox"
                                  checked={affirmativeConsent}
                                  onChange={(e) => setAffirmativeConsent(e.target.checked)}
                                  className="mt-0.5 rounded text-emerald-600"
                                />
                                <span>
                                  <strong>Step 2 (Clear Affirmative Action):</strong> I freely and specifically consent to the selected optional processing purpose. I understand I may withdraw consent at any time.
                                </span>
                              </label>
                            </div>

                            <button
                              type="submit"
                              disabled={busyAction || !noticeAck || !affirmativeConsent}
                              className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-semibold disabled:opacity-50"
                            >
                              Record Affirmative Consent
                            </button>
                          </form>
                        </div>

                        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-2xs space-y-3">
                          <h3 className="text-sm font-bold text-slate-900">Consent History Ledger ({consentData?.records?.length || 0})</h3>
                          {!consentData?.records?.length ? (
                            <EmptyState title="No consent records yet" subtitle="Grant optional consent above to record a timestamped, versioned consent artifact." />
                          ) : (
                            <div className="overflow-x-auto border border-slate-200 rounded-lg">
                              <table className="w-full text-left text-xs border-collapse">
                                <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                                  <tr>
                                    <th className="p-2.5">Consent ID</th>
                                    <th className="p-2.5">Purpose</th>
                                    <th className="p-2.5">Notice Ver.</th>
                                    <th className="p-2.5">Status</th>
                                    <th className="p-2.5">Granted At (UTC)</th>
                                    <th className="p-2.5">Action</th>
                                  </tr>
                                </thead>
                                <tbody className="divide-y divide-slate-100">
                                  {consentData.records.map((rec) => (
                                    <tr key={rec.consent_id}>
                                      <td className="p-2.5 font-mono text-[11px]">{rec.consent_id}</td>
                                      <td className="p-2.5 font-medium text-slate-800">{rec.purpose_label}</td>
                                      <td className="p-2.5">v{rec.notice_version}</td>
                                      <td className="p-2.5"><StatusBadge value={rec.status} /></td>
                                      <td className="p-2.5 text-slate-500">{rec.granted_at}</td>
                                      <td className="p-2.5">
                                        {rec.status === "granted" ? (
                                          <button
                                            onClick={() => handleWithdrawConsent(rec.consent_id)}
                                            disabled={busyAction}
                                            className="px-2.5 py-1 rounded bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 text-[11px] font-medium"
                                          >
                                            Withdraw
                                          </button>
                                        ) : (
                                          <span className="text-[11px] text-slate-400">Withdrawn {rec.withdrawn_at}</span>
                                        )}
                                      </td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          )}
                        </div>
                      </>
                    )}
                  </div>
                )}

                {/* MODULE C: Data Inventory */}
                {activeModule === "inventory" && (
                  <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-2xs space-y-4">
                    <div className="border-b border-slate-100 pb-3">
                      <h2 className="text-base font-bold text-slate-900">C. Data Inventory — Actual Project Architecture</h2>
                      <p className="text-xs text-slate-500 mt-0.5">{inventoryData?.architecture_summary}</p>
                    </div>
                    <div className="overflow-x-auto border border-slate-200 rounded-lg">
                      <table className="w-full text-left text-xs border-collapse">
                        <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                          <tr>
                            <th className="p-2.5">Data Category</th>
                            <th className="p-2.5">Processing Purpose</th>
                            <th className="p-2.5">Storage Location</th>
                            <th className="p-2.5">Classification</th>
                            <th className="p-2.5">Retention Policy</th>
                            <th className="p-2.5">Access Permissions</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {(inventoryData?.items || []).map((item, idx) => (
                            <tr key={idx} className="align-top">
                              <td className="p-2.5 font-semibold text-slate-800">
                                {item.category}
                                <div className="mt-1">
                                  <StatusBadge value={item.personal_data ? "Personal Data" : "Non-Personal / Institutional"} />
                                </div>
                              </td>
                              <td className="p-2.5 text-slate-600">{item.processing_purpose}</td>
                              <td className="p-2.5 font-mono text-[11px] text-slate-600">{item.storage_location}</td>
                              <td className="p-2.5 text-slate-700">{item.classification}</td>
                              <td className="p-2.5 text-slate-600">{item.retention_policy}</td>
                              <td className="p-2.5 text-slate-600">{item.access_permissions}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                {/* MODULE D: Data Principal Rights */}
                {activeModule === "rights" && (
                  <div className="space-y-4">
                    {!currentUser ? (
                      <AuthGate onDemoLogin={handleDemoLogin} demoAccounts={demoAccounts} busy={busyAction} />
                    ) : (
                      <>
                        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                          {/* Access Request Card */}
                          <form onSubmit={handleAccessRequest} className="bg-white border border-slate-200 rounded-xl p-4 shadow-2xs flex flex-col justify-between space-y-3 text-xs">
                            <div className="space-y-2">
                              <h3 className="text-sm font-bold text-slate-900">1. Access Request (Sec. 11)</h3>
                              <p className="text-slate-500">Retrieve a structured summary of your synthetic profile, consent ledger, and grievances.</p>
                              <textarea
                                rows={2}
                                value={accessNotes}
                                onChange={(e) => setAccessNotes(e.target.value)}
                                className="w-full rounded-lg border border-slate-300 p-2 text-xs"
                              />
                            </div>
                            <button
                              type="submit"
                              disabled={busyAction}
                              className="w-full py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-semibold disabled:opacity-50"
                            >
                              Submit Access Request
                            </button>
                          </form>

                          {/* Correction Request Card */}
                          <form onSubmit={handleCorrectionRequest} className="bg-white border border-slate-200 rounded-xl p-4 shadow-2xs flex flex-col justify-between space-y-2.5 text-xs">
                            <div className="space-y-2">
                              <h3 className="text-sm font-bold text-slate-900">2. Correction Request (Sec. 12)</h3>
                              <input
                                type="text"
                                placeholder="Display Name"
                                value={correctionForm.display_name}
                                onChange={(e) => setCorrectionForm({ ...correctionForm, display_name: e.target.value })}
                                className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                              />
                              <input
                                type="text"
                                placeholder="Department"
                                value={correctionForm.department}
                                onChange={(e) => setCorrectionForm({ ...correctionForm, department: e.target.value })}
                                className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                              />
                              <input
                                type="text"
                                placeholder="Semester"
                                value={correctionForm.semester}
                                onChange={(e) => setCorrectionForm({ ...correctionForm, semester: e.target.value })}
                                className="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                              />
                            </div>
                            <button
                              type="submit"
                              disabled={busyAction}
                              className="w-full py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white font-semibold disabled:opacity-50"
                            >
                              Submit Correction Request
                            </button>
                          </form>

                          {/* Erasure Request Card */}
                          <form onSubmit={handleErasureRequest} className="bg-white border border-rose-200 rounded-xl p-4 shadow-2xs flex flex-col justify-between space-y-2.5 text-xs">
                            <div className="space-y-2">
                              <h3 className="text-sm font-bold text-rose-900">3. Scoped Erasure (Sec. 12)</h3>
                              <p className="text-slate-600">Anonymizes your demo profile &amp; withdraws optional consents. Shared Qdrant campus chunks (10,009) &amp; immutable audit logs remain protected.</p>
                              <textarea
                                rows={2}
                                value={erasureReason}
                                onChange={(e) => setErasureReason(e.target.value)}
                                className="w-full rounded-lg border border-slate-300 p-2 text-xs"
                              />
                              <label className="flex items-start gap-2 cursor-pointer text-[11px] text-slate-700">
                                <input
                                  type="checkbox"
                                  checked={erasureConfirm}
                                  onChange={(e) => setErasureConfirm(e.target.checked)}
                                  className="mt-0.5 rounded text-rose-600"
                                />
                                <span>Confirm scoped erasure of my personal demo profile</span>
                              </label>
                            </div>
                            <button
                              type="submit"
                              disabled={busyAction || !erasureConfirm}
                              className="w-full py-2 rounded-lg bg-rose-600 hover:bg-rose-700 text-white font-semibold disabled:opacity-50"
                            >
                              Submit Erasure Request
                            </button>
                          </form>
                        </div>

                        {lastAccessExport && (
                          <div className="bg-slate-900 text-emerald-100 rounded-xl p-4 text-xs space-y-2">
                            <div className="flex items-center justify-between">
                              <span className="font-semibold text-white">Compiled DPDP Section 11 Personal Data Export</span>
                              <button onClick={() => setLastAccessExport(null)} className="text-slate-400 hover:text-white">Hide</button>
                            </div>
                            <pre className="overflow-x-auto max-h-56 text-[11px] font-mono">{JSON.stringify(lastAccessExport, null, 2)}</pre>
                          </div>
                        )}

                        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-2xs space-y-3">
                          <div className="flex items-center justify-between">
                            <h3 className="text-sm font-bold text-slate-900">Data Principal Rights Request Tracker ({rightsData?.requests?.length || 0})</h3>
                            <span className="text-[11px] text-slate-500">Scope: {rightsData?.scope}</span>
                          </div>
                          {!rightsData?.requests?.length ? (
                            <EmptyState title="No rights requests submitted yet" subtitle="Use the Access, Correction, or Erasure forms above to initiate a persisted workflow." />
                          ) : (
                            <div className="overflow-x-auto border border-slate-200 rounded-lg">
                              <table className="w-full text-left text-xs border-collapse">
                                <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                                  <tr>
                                    <th className="p-2.5">Request ID</th>
                                    <th className="p-2.5">Type</th>
                                    <th className="p-2.5">Status</th>
                                    <th className="p-2.5">Submitted (UTC)</th>
                                    <th className="p-2.5">Resolution Details</th>
                                  </tr>
                                </thead>
                                <tbody className="divide-y divide-slate-100">
                                  {rightsData.requests.map((r) => (
                                    <tr key={r.request_id} className="align-top">
                                      <td className="p-2.5 font-mono text-[11px]">{r.request_id}</td>
                                      <td className="p-2.5 uppercase font-semibold text-slate-700">{r.request_type}</td>
                                      <td className="p-2.5"><StatusBadge value={r.status} /></td>
                                      <td className="p-2.5 text-slate-500 whitespace-nowrap">{r.created_at}</td>
                                      <td className="p-2.5 text-slate-600">
                                        <div>{r.resolution_notes || r.summary}</div>
                                        {r.erasure_scope_result && (
                                          <div className="mt-1 p-1.5 rounded bg-slate-50 border border-slate-200 text-[11px] font-mono text-slate-700">
                                            {r.erasure_scope_result}
                                          </div>
                                        )}
                                      </td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          )}
                        </div>
                      </>
                    )}
                  </div>
                )}

                {/* MODULE E: Children's Data Protection */}
                {activeModule === "children" && (
                  <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-2xs space-y-4 text-xs">
                    <div className="border-b border-slate-100 pb-3">
                      <h2 className="text-base font-bold text-slate-900">E. Children's Data Protection (DPDP Section 9)</h2>
                      <p className="text-slate-500 mt-0.5">{childrenData?.statutory_reference}</p>
                    </div>

                    <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-900">
                      <strong>Academic Safety Guardrail:</strong> {childrenData?.academic_demo_guardrail}
                    </div>

                    <p className="text-slate-700 leading-relaxed">{childrenData?.under_18_definition}</p>

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      {(childrenData?.age_appropriate_safeguards || []).map((s, idx) => (
                        <div key={idx} className="p-3.5 rounded-lg border border-slate-200 bg-slate-50/70 space-y-1">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-slate-800">{s.control}</span>
                            <StatusBadge value={s.status} />
                          </div>
                          <p className="text-slate-600">{s.detail}</p>
                        </div>
                      ))}
                    </div>

                    <div className="border-t border-slate-200 pt-4 space-y-3">
                      <h3 className="text-sm font-bold text-slate-900">Verifiable Parental Consent Workflow (Synthetic Demo Only)</h3>
                      {currentUser && ["parent_guardian", "dpo"].includes(currentUser.role) ? (
                        <form onSubmit={handleParentalConsent} className="grid grid-cols-1 md:grid-cols-2 gap-3 bg-slate-50 p-3.5 rounded-lg border border-slate-200">
                          <input
                            type="text"
                            value={parentalForm.synthetic_minor_ref}
                            onChange={(e) => setParentalForm({ ...parentalForm, synthetic_minor_ref: e.target.value })}
                            placeholder="Synthetic Minor Reference"
                            className="rounded-lg border border-slate-300 px-2.5 py-1.5 bg-white"
                          />
                          <input
                            type="text"
                            value={parentalForm.verification_method}
                            onChange={(e) => setParentalForm({ ...parentalForm, verification_method: e.target.value })}
                            placeholder="Verification Method"
                            className="rounded-lg border border-slate-300 px-2.5 py-1.5 bg-white"
                          />
                          <label className="md:col-span-2 flex items-center gap-2 cursor-pointer">
                            <input
                              type="checkbox"
                              checked={parentalForm.confirm_synthetic_only}
                              onChange={(e) => setParentalForm({ ...parentalForm, confirm_synthetic_only: e.target.checked })}
                            />
                            <span>I confirm this entry uses strictly synthetic placeholder data and collects ZERO real children's personal data.</span>
                          </label>
                          <div className="md:col-span-2">
                            <button
                              type="submit"
                              disabled={busyAction || !parentalForm.confirm_synthetic_only}
                              className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-semibold disabled:opacity-50"
                            >
                              Record Synthetic Verifiable Parental Consent
                            </button>
                          </div>
                        </form>
                      ) : (
                        <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-slate-600 flex flex-wrap items-center justify-between gap-2">
                          <span>Switch to the <strong>Parent/Guardian</strong> or <strong>DPO</strong> demo role to submit a simulated Verifiable Parental Consent record.</span>
                          <button
                            onClick={() => handleDemoLogin("guardian_demo")}
                            className="px-2.5 py-1 rounded bg-emerald-600 text-white font-medium"
                          >
                            Switch to Parent/Guardian Demo
                          </button>
                        </div>
                      )}

                      <div className="overflow-x-auto border border-slate-200 rounded-lg">
                        <table className="w-full text-left border-collapse">
                          <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                            <tr>
                              <th className="p-2.5">Record ID</th>
                              <th className="p-2.5">Synthetic Reference</th>
                              <th className="p-2.5">Verification Method</th>
                              <th className="p-2.5">Status</th>
                              <th className="p-2.5">Verified At</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100">
                            {(childrenData?.parental_consent_records || []).map((rec) => (
                              <tr key={rec.record_id}>
                                <td className="p-2.5 font-mono text-[11px]">{rec.record_id}</td>
                                <td className="p-2.5 font-medium">{rec.synthetic_minor_ref}</td>
                                <td className="p-2.5 text-slate-600">{rec.verification_method}</td>
                                <td className="p-2.5"><StatusBadge value={rec.status} /></td>
                                <td className="p-2.5 text-slate-500">{rec.verified_at || "—"}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  </div>
                )}

                {/* MODULE F: Data Security */}
                {activeModule === "security" && (
                  <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-2xs space-y-4 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                      <div>
                        <h2 className="text-base font-bold text-slate-900">F. Data Security Controls (DPDP Section 8(5))</h2>
                        <p className="text-slate-500 mt-0.5">Actual runtime security safeguards implemented in RVCE Campus Assistant (credentials/secrets are never exposed).</p>
                      </div>
                      <StatusBadge value={securityData?.audit_chain_verification?.intact ? "Hash Chain Intact" : "Check Required"} />
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      {(securityData?.controls || []).map((c, idx) => (
                        <div key={idx} className="p-3.5 rounded-lg border border-slate-200 bg-slate-50/70 space-y-1.5">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-slate-900">{c.control}</span>
                            <StatusBadge value={c.status} />
                          </div>
                          <p className="text-slate-700">{c.implementation}</p>
                          <p className="text-[11px] text-slate-500">{c.notes}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* MODULE G: Data Retention & Erasure */}
                {activeModule === "retention" && (
                  <div className="space-y-4">
                    {!currentUser ? (
                      <AuthGate onDemoLogin={handleDemoLogin} demoAccounts={demoAccounts} busy={busyAction} />
                    ) : (
                      <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-2xs space-y-4 text-xs">
                        <div className="border-b border-slate-100 pb-3">
                          <h2 className="text-base font-bold text-slate-900">G. Data Retention &amp; Scoped Erasure (DPDP Section 8(7) &amp; 12(3))</h2>
                          <p className="text-slate-500 mt-0.5">Personal profile data is erased upon request, while shared RVCE campus documents (10,009 Qdrant chunks) and immutable audit trails are protected.</p>
                        </div>
                        <div className="overflow-x-auto border border-slate-200 rounded-lg">
                          <table className="w-full text-left border-collapse">
                            <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                              <tr>
                                <th className="p-2.5">Data Category</th>
                                <th className="p-2.5">Retention Rule</th>
                                <th className="p-2.5">Retention Status</th>
                                <th className="p-2.5">Deletion Request Status</th>
                                <th className="p-2.5">Erasure Workflow Result</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100">
                              {(retentionData?.retention_matrix || []).map((row, idx) => (
                                <tr key={idx} className="align-top">
                                  <td className="p-2.5 font-semibold text-slate-800">{row.data_category}</td>
                                  <td className="p-2.5 text-slate-600">{row.retention_rule}</td>
                                  <td className="p-2.5 text-slate-700">{row.retention_status}</td>
                                  <td className="p-2.5"><StatusBadge value={row.deletion_request_status} /></td>
                                  <td className="p-2.5 text-slate-600">{row.erasure_workflow_result}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {/* MODULE H: Breach Management */}
                {activeModule === "breach" && (
                  <div className="space-y-4">
                    {!currentUser ? (
                      <AuthGate onDemoLogin={handleDemoLogin} demoAccounts={demoAccounts} busy={busyAction} />
                    ) : (
                      <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-2xs space-y-4 text-xs">
                        <div className="border-b border-slate-100 pb-3">
                          <h2 className="text-base font-bold text-slate-900">H. Breach &amp; Incident Management (DPDP Section 8(6) — Simulated)</h2>
                          <p className="text-slate-500 mt-0.5">{incidentsData?.simulation_notice}</p>
                        </div>

                        {isOfficer ? (
                          <form onSubmit={handleCreateIncident} className="grid grid-cols-1 md:grid-cols-3 gap-2.5 bg-slate-50 p-3.5 rounded-lg border border-slate-200">
                            <input
                              type="text"
                              required
                              placeholder="Incident Title (auto-prefixed [SIMULATED])"
                              value={incidentForm.title}
                              onChange={(e) => setIncidentForm({ ...incidentForm, title: e.target.value })}
                              className="md:col-span-2 rounded-lg border border-slate-300 px-2.5 py-1.5 bg-white"
                            />
                            <select
                              value={incidentForm.severity}
                              onChange={(e) => setIncidentForm({ ...incidentForm, severity: e.target.value })}
                              className="rounded-lg border border-slate-300 px-2.5 py-1.5 bg-white"
                            >
                              <option value="low">Severity: Low</option>
                              <option value="medium">Severity: Medium</option>
                              <option value="high">Severity: High</option>
                              <option value="critical">Severity: Critical</option>
                            </select>
                            <input
                              type="text"
                              required
                              placeholder="Response Actions Taken"
                              value={incidentForm.response_actions}
                              onChange={(e) => setIncidentForm({ ...incidentForm, response_actions: e.target.value })}
                              className="md:col-span-2 rounded-lg border border-slate-300 px-2.5 py-1.5 bg-white"
                            />
                            <button
                              type="submit"
                              disabled={busyAction}
                              className="px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white font-semibold"
                            >
                              Log Simulated Drill
                            </button>
                          </form>
                        ) : (
                          <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-slate-600 flex flex-wrap items-center justify-between gap-2">
                            <span>Incident creation &amp; containment updates require <strong>Security Admin</strong> or <strong>DPO</strong> role (RBAC enforced).</span>
                            <button onClick={() => handleDemoLogin("secadmin_demo")} className="px-2.5 py-1 rounded bg-slate-900 text-white font-medium">
                              Switch to Security Admin
                            </button>
                          </div>
                        )}

                        <div className="overflow-x-auto border border-slate-200 rounded-lg">
                          <table className="w-full text-left border-collapse">
                            <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                              <tr>
                                <th className="p-2.5">Incident ID</th>
                                <th className="p-2.5">Category &amp; Summary</th>
                                <th className="p-2.5">Severity</th>
                                <th className="p-2.5">Investigation</th>
                                <th className="p-2.5">Board / Principal Notification</th>
                                {isOfficer && <th className="p-2.5">Update</th>}
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100">
                              {(incidentsData?.incidents || []).map((inc) => (
                                <tr key={inc.incident_id} className="align-top">
                                  <td className="p-2.5 font-mono text-[11px]">
                                    <div>{inc.incident_id}</div>
                                    <div className="text-[10px] text-slate-400">{inc.detected_at}</div>
                                  </td>
                                  <td className="p-2.5">
                                    <div className="font-semibold text-slate-800">{inc.title}</div>
                                    <div className="text-[11px] text-slate-500 mt-0.5">{inc.category} — {inc.response_actions}</div>
                                  </td>
                                  <td className="p-2.5"><StatusBadge value={inc.severity} /></td>
                                  <td className="p-2.5"><StatusBadge value={inc.investigation_status} /></td>
                                  <td className="p-2.5 text-[11px] text-slate-600">
                                    <div><strong>Board:</strong> {inc.board_notification_status}</div>
                                    <div><strong>Principal:</strong> {inc.principal_notification_status}</div>
                                  </td>
                                  {isOfficer && (
                                    <td className="p-2.5">
                                      {inc.investigation_status !== "resolved" ? (
                                        <button
                                          onClick={() => handleAdvanceIncident(inc.incident_id, "resolved")}
                                          className="px-2 py-1 rounded bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border border-emerald-200 text-[11px] font-medium"
                                        >
                                          Mark Resolved
                                        </button>
                                      ) : (
                                        <span className="text-[11px] text-slate-400">Closed</span>
                                      )}
                                    </td>
                                  )}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {/* MODULE I: Grievance Redressal */}
                {activeModule === "grievance" && (
                  <div className="space-y-4">
                    {!currentUser ? (
                      <AuthGate onDemoLogin={handleDemoLogin} demoAccounts={demoAccounts} busy={busyAction} />
                    ) : (
                      <>
                        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-2xs space-y-4 text-xs">
                          <div className="border-b border-slate-100 pb-3">
                            <h2 className="text-base font-bold text-slate-900">I. Grievance Redressal (DPDP Section 13)</h2>
                            <p className="text-slate-500 mt-0.5">
                              {grievancesData?.grievance_contact?.officer} • Contact: <code>{grievancesData?.grievance_contact?.email}</code>
                            </p>
                          </div>

                          <form onSubmit={handleSubmitGrievance} className="grid grid-cols-1 md:grid-cols-2 gap-3">
                            <div>
                              <label className="block font-semibold text-slate-700 mb-1">Category</label>
                              <select
                                value={grievanceForm.category}
                                onChange={(e) => setGrievanceForm({ ...grievanceForm, category: e.target.value })}
                                className="w-full rounded-lg border border-slate-300 px-2.5 py-2 bg-white"
                              >
                                <option>Data Accuracy &amp; Citation</option>
                                <option>Consent &amp; Notice Clarification</option>
                                <option>Rights Request Delay</option>
                                <option>Privacy &amp; Security Concern</option>
                              </select>
                            </div>
                            <div>
                              <label className="block font-semibold text-slate-700 mb-1">Subject</label>
                              <input
                                type="text"
                                required
                                placeholder="Concise grievance subject"
                                value={grievanceForm.subject}
                                onChange={(e) => setGrievanceForm({ ...grievanceForm, subject: e.target.value })}
                                className="w-full rounded-lg border border-slate-300 px-2.5 py-2"
                              />
                            </div>
                            <div className="md:col-span-2">
                              <label className="block font-semibold text-slate-700 mb-1">Description</label>
                              <textarea
                                rows={3}
                                required
                                placeholder="Describe the privacy or governance concern..."
                                value={grievanceForm.description}
                                onChange={(e) => setGrievanceForm({ ...grievanceForm, description: e.target.value })}
                                className="w-full rounded-lg border border-slate-300 p-2.5"
                              />
                            </div>
                            <div className="md:col-span-2 flex items-center justify-between gap-2">
                              <span className="text-[11px] text-slate-500">{grievancesData?.grievance_contact?.escalation_note}</span>
                              <button
                                type="submit"
                                disabled={busyAction}
                                className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-semibold shrink-0"
                              >
                                Submit Grievance
                              </button>
                            </div>
                          </form>
                        </div>

                        <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-2xs space-y-3 text-xs">
                          <h3 className="text-sm font-bold text-slate-900">Grievance Register ({grievancesData?.grievances?.length || 0})</h3>
                          {!grievancesData?.grievances?.length ? (
                            <EmptyState title="No grievances logged" subtitle="Submitted grievances receive a tracked reference number and officer resolution notes." />
                          ) : (
                            <div className="overflow-x-auto border border-slate-200 rounded-lg">
                              <table className="w-full text-left border-collapse">
                                <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                                  <tr>
                                    <th className="p-2.5">Reference #</th>
                                    <th className="p-2.5">Category &amp; Subject</th>
                                    <th className="p-2.5">Status</th>
                                    <th className="p-2.5">Resolution Notes</th>
                                    {isOfficer && <th className="p-2.5">Officer Action</th>}
                                  </tr>
                                </thead>
                                <tbody className="divide-y divide-slate-100">
                                  {grievancesData.grievances.map((g) => (
                                    <tr key={g.grievance_ref} className="align-top">
                                      <td className="p-2.5 font-mono text-[11px]">{g.grievance_ref}</td>
                                      <td className="p-2.5">
                                        <div className="font-semibold text-slate-800">{g.subject}</div>
                                        <div className="text-[11px] text-slate-500">{g.category} • {g.created_at}</div>
                                      </td>
                                      <td className="p-2.5"><StatusBadge value={g.status} /></td>
                                      <td className="p-2.5 text-slate-600">{g.resolution_notes}</td>
                                      {isOfficer && (
                                        <td className="p-2.5">
                                          {g.status !== "resolved" ? (
                                            <button
                                              onClick={() => handleResolveGrievance(g.grievance_ref)}
                                              className="px-2.5 py-1 rounded bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border border-emerald-200 text-[11px] font-medium"
                                            >
                                              Resolve
                                            </button>
                                          ) : (
                                            <span className="text-[11px] text-slate-400">Closed</span>
                                          )}
                                        </td>
                                      )}
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          )}
                        </div>
                      </>
                    )}
                  </div>
                )}

                {/* MODULE J: Audit & Accountability */}
                {activeModule === "audit" && (
                  <div className="space-y-4">
                    {!currentUser ? (
                      <AuthGate onDemoLogin={handleDemoLogin} demoAccounts={demoAccounts} busy={busyAction} />
                    ) : (
                      <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-2xs space-y-4 text-xs">
                        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                          <div>
                            <h2 className="text-base font-bold text-slate-900">J. Immutable Audit &amp; Accountability Trail</h2>
                            <p className="text-slate-500 mt-0.5">
                              Protected by SQLite UPDATE/DELETE abort triggers &amp; SHA-256 hash chaining ({auditData?.scope?.replace(/_/g, " ")}).
                            </p>
                          </div>
                          <div className="flex items-center gap-2">
                            <StatusBadge value={auditData?.chain_verification?.intact ? "Hash Chain Verified Intact" : "Chain Mismatch"} />
                            <StatusBadge value={auditData?.chain_verification?.immutability_triggers_active ? "Triggers Active" : "Check Triggers"} />
                          </div>
                        </div>

                        {!auditData?.events?.length ? (
                          <EmptyState title="No audit events recorded for this scope" />
                        ) : (
                          <div className="overflow-x-auto border border-slate-200 rounded-lg">
                            <table className="w-full text-left border-collapse">
                              <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                                <tr>
                                  <th className="p-2.5">Timestamp (UTC)</th>
                                  <th className="p-2.5">Actor &amp; Role</th>
                                  <th className="p-2.5">Action</th>
                                  <th className="p-2.5">Target Ref</th>
                                  <th className="p-2.5">Result</th>
                                  <th className="p-2.5">Related Req / Hash</th>
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-slate-100">
                                {auditData.events.map((ev) => (
                                  <tr key={ev.audit_id} className="align-top">
                                    <td className="p-2.5 text-slate-500 whitespace-nowrap font-mono text-[11px]">{ev.timestamp}</td>
                                    <td className="p-2.5">
                                      <div className="font-medium text-slate-800">{ev.actor_id}</div>
                                      <div className="text-[10px] text-slate-400 uppercase">{ev.actor_role}</div>
                                    </td>
                                    <td className="p-2.5">
                                      <div className="font-semibold text-slate-800">{ev.action}</div>
                                      {ev.details_sanitized && <div className="text-[11px] text-slate-500">{ev.details_sanitized}</div>}
                                    </td>
                                    <td className="p-2.5 font-mono text-[11px] text-slate-600">{ev.target_record_ref}</td>
                                    <td className="p-2.5"><StatusBadge value={ev.result} /></td>
                                    <td className="p-2.5 font-mono text-[10px] text-slate-500">
                                      <div>{ev.related_request_id || "—"}</div>
                                      <div title={ev.record_hash}>#{String(ev.record_hash || "").slice(0, 12)}</div>
                                    </td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                )}
              </main>
            </div>
          </div>
        </div>

        {/* Manual / Role Login Modal */}
        {showLoginModal && (
          <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-xs flex items-center justify-center z-50 p-4">
            <div className="bg-white rounded-2xl border border-slate-200 max-w-md w-full p-5 shadow-xl space-y-4 text-xs">
              <div className="flex items-center justify-between border-b border-slate-100 pb-2.5">
                <h3 className="text-sm font-bold text-slate-900">Sign In — DPDP Governance Centre</h3>
                <button onClick={() => setShowLoginModal(false)} className="text-slate-400 hover:text-slate-700 text-base">&times;</button>
              </div>
              <div className="space-y-2">
                <div className="font-semibold text-slate-700">Quick Synthetic Demo Roles</div>
                <div className="grid grid-cols-1 gap-1.5">
                  {demoAccounts.map((acc) => (
                    <button
                      key={acc.username}
                      onClick={() => { setShowLoginModal(false); handleDemoLogin(acc.username); }}
                      className="text-left p-2.5 rounded-lg border border-slate-200 hover:border-emerald-400 hover:bg-emerald-50/50 transition-colors flex items-center justify-between"
                    >
                      <div>
                        <div className="font-semibold text-slate-800">{acc.display_name}</div>
                        <div className="text-[11px] text-slate-500">{acc.department}</div>
                      </div>
                      <StatusBadge value={acc.role} />
                    </button>
                  ))}
                </div>
              </div>
              <form onSubmit={handlePasswordLogin} className="space-y-2.5 border-t border-slate-100 pt-3">
                <div className="font-semibold text-slate-700">Or Sign In with Credentials</div>
                <input
                  type="text"
                  required
                  placeholder="Username"
                  value={loginForm.username}
                  onChange={(e) => setLoginForm({ ...loginForm, username: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2"
                />
                <input
                  type="password"
                  required
                  placeholder="Password"
                  value={loginForm.password}
                  onChange={(e) => setLoginForm({ ...loginForm, password: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2"
                />
                <button
                  type="submit"
                  disabled={busyAction}
                  className="w-full py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white font-semibold"
                >
                  Authenticate
                </button>
              </form>
            </div>
          </div>
        )}
      </div>
    );
  }

  window.DPDPGovernanceCentre = DPDPGovernanceCentre;
})();
