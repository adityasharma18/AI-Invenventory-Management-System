import { useState, useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { motion, AnimatePresence } from "framer-motion";
import { Mail, Lock, Eye, EyeOff, ArrowRight, ShieldCheck, UserPlus, MailCheck,
         BarChart2, Zap, RefreshCw, BellOff } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { loginUser, registerUser, verifyEmail, resendVerification,
         forgotPassword, verifyOtp, resetPassword, pingServer } from "../services/productAPI";
import Turnstile from "../components/Turnstile";

const turnstileEnabled = Boolean(import.meta.env.VITE_TURNSTILE_SITE_KEY);

/* ── Error helpers ── */
// no response at all (asleep / unreachable / timeout) or a gateway error while the server boots
const isServerWaking = (err) => !err?.response || [502, 503, 504].includes(err.response.status);

function friendlyError(err, fallback = "Something went wrong. Please try again.") {
  if (isServerWaking(err)) {
    return "Can't reach the server right now. It may be waking up — please try again in a few seconds.";
  }
  const { status, data } = err.response;
  const detail = typeof data?.detail === "string" ? data.detail : null;
  if (status === 429) return "Too many attempts. Please wait a few minutes and try again.";
  if (status >= 500)  return "Something went wrong on the server. Please try again in a moment.";
  if (status === 422) return "Please check what you entered — something isn't in the right format.";
  return detail || fallback;
}

const isUnverified = (err) => err?.response?.status === 403 && err.response.data?.detail === "EMAIL_NOT_VERIFIED";

function loginErrorMessage(err) {
  if (isServerWaking(err)) return friendlyError(err);
  const status = err.response.status;
  if (status === 401) return "Invalid email or password. Please try again.";
  if (status === 403 && isUnverified(err)) return "Please verify your email before signing in.";
  if (status === 403) return "This account has been disabled. Please contact your admin.";
  if (status === 400 || status === 422) return "Please enter both your email and password.";
  return friendlyError(err);
}

// retry while the server is starting up (Render free tier sleeps), up to maxMs
async function withWakeRetry(fn, setWaking, maxMs = 75000) {
  const start = Date.now();
  const slow  = setTimeout(() => setWaking(true), 4000);  // first request is slow → probably waking
  try {
    for (;;) {
      try {
        return await fn();
      } catch (err) {
        if (!isServerWaking(err) || Date.now() - start > maxMs) throw err;
        setWaking(true);
        await new Promise(r => setTimeout(r, 4000));
      }
    }
  } finally {
    clearTimeout(slow);
    setWaking(false);
  }
}

const GLOBAL_CSS = `
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

  .login-root {
    min-height: 100vh;
    display: flex;
    background: #060912;
    font-family: 'Inter', sans-serif;
    color: #e8eaf0;
    overflow: hidden;
  }

  /* LEFT */
  .lp {
    position: relative;
    width: 52%;
    display: none;
    flex-direction: column;
    justify-content: center;
    padding: 56px 60px;
    overflow: hidden;
    border-right: 0.5px solid rgba(255,255,255,0.06);
  }
  @media (min-width: 1024px) { .lp { display: flex; } }

  /* RIGHT */
  .rp {
    flex: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    position: relative;
    padding: 32px 24px;
    background: #080b14;
    overflow: hidden;
  }

  /* FORM */
  .form-card {
    position: relative;
    width: 100%;
    max-width: 420px;
    background: rgba(255,255,255,0.03);
    border: 0.5px solid rgba(255,255,255,0.08);
    border-radius: 20px;
    padding: 44px 40px;
    backdrop-filter: blur(24px);
    z-index: 2;
  }

  /* INPUTS */
  .field-wrap { position: relative; }
  .field-icon {
    position: absolute; left: 14px; top: 50%;
    transform: translateY(-50%);
    color: rgba(148,163,184,0.4);
    pointer-events: none;
    display: flex; align-items: center;
  }
  .field-input {
    width: 100%;
    padding: 13px 14px 13px 42px;
    background: rgba(0,0,0,0.35);
    border: 0.5px solid rgba(255,255,255,0.08);
    border-radius: 10px;
    color: #e8eaf0;
    font-family: 'Inter', sans-serif;
    font-size: 14px;
    outline: none;
    transition: border-color 0.2s, background 0.2s;
    box-sizing: border-box;
  }
  .field-input::placeholder { color: rgba(148,163,184,0.3); }
  .field-input:focus {
    border-color: rgba(14,165,233,0.5);
    background: rgba(14,165,233,0.04);
  }
  .field-input-pr { padding-right: 42px; }

  /* BUTTON */
  .btn-submit {
    width: 100%;
    padding: 14px;
    background: linear-gradient(135deg, #0ea5e9, #6366f1);
    border: none;
    border-radius: 10px;
    color: #fff;
    font-family: 'Inter', sans-serif;
    font-size: 15px;
    font-weight: 600;
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    letter-spacing: 0.02em;
    box-shadow: 0 0 28px rgba(14,165,233,0.25);
    transition: box-shadow 0.25s, opacity 0.2s;
  }
  .btn-submit:hover { box-shadow: 0 0 40px rgba(14,165,233,0.4); }
  .btn-submit:disabled { opacity: 0.5; cursor: not-allowed; }

  /* FEATURE ITEMS */
  .feature-item {
    display: flex;
    align-items: flex-start;
    gap: 14px;
    padding: 18px 20px;
    background: rgba(255,255,255,0.025);
    border: 0.5px solid rgba(255,255,255,0.06);
    border-radius: 12px;
    transition: border-color 0.2s, background 0.2s;
  }
  .feature-item:hover {
    background: rgba(255,255,255,0.04);
    border-color: rgba(14,165,233,0.15);
  }
  .feature-icon {
    width: 36px;
    height: 36px;
    border-radius: 8px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }

  @keyframes spin { to { transform: rotate(360deg); } }
  @keyframes pulse { 0%,100% { opacity: 1; } 50% { opacity: 0.3; } }
`;

/* ── HEX CANVAS ── */
function HexCanvas() {
  const ref = useRef(null);
  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    let raf, t = 0;

    const hexPath = (cx, cy, r) => {
      ctx.beginPath();
      for (let i = 0; i < 6; i++) {
        const a = (Math.PI / 3) * i - Math.PI / 6;
        i === 0 ? ctx.moveTo(cx + r * Math.cos(a), cy + r * Math.sin(a))
                : ctx.lineTo(cx + r * Math.cos(a), cy + r * Math.sin(a));
      }
      ctx.closePath();
    };

    const draw = () => {
      const W = canvas.width  = canvas.offsetWidth;
      const H = canvas.height = canvas.offsetHeight;
      ctx.clearRect(0, 0, W, H);
      const size = 40, colW = size * Math.sqrt(3), rowH = size * 1.5;
      const cols = Math.ceil(W / colW) + 2, rows = Math.ceil(H / rowH) + 2;
      for (let row = -1; row < rows; row++) {
        for (let col = -1; col < cols; col++) {
          const cx = col * colW + (row % 2 === 0 ? 0 : colW / 2);
          const cy = row * rowH;
          const p = Math.sin(t * 0.7 + col * 0.4 + row * 0.6);
          hexPath(cx, cy, size - 2);
          ctx.strokeStyle = `rgba(14,165,233,${Math.max(0, 0.03 + p * 0.02)})`;
          ctx.lineWidth = 0.5;
          ctx.stroke();
          if (p > 0.93) {
            hexPath(cx, cy, size - 2);
            ctx.fillStyle = `rgba(14,165,233,${(p - 0.93) * 0.5})`;
            ctx.fill();
          }
        }
      }
      // diagonal scan
      const sx = (W * 1.4 * ((t * 0.12) % 1)) - W * 0.2;
      const sg = ctx.createLinearGradient(sx - 60, 0, sx + 60, 0);
      sg.addColorStop(0, "rgba(14,165,233,0)");
      sg.addColorStop(0.5, "rgba(14,165,233,0.035)");
      sg.addColorStop(1, "rgba(14,165,233,0)");
      ctx.fillStyle = sg;
      ctx.fillRect(sx - 60, 0, 120, H);
      t += 0.016;
      raf = requestAnimationFrame(draw);
    };
    draw();
    return () => cancelAnimationFrame(raf);
  }, []);
  return (
    <canvas ref={ref} style={{
      position: "absolute", inset: 0,
      width: "100%", height: "100%",
      pointerEvents: "none",
    }} />
  );
}

/* ── FEATURES DATA ── */
const FEATURES = [
  {
    icon: <BarChart2 size={17} />,
    color: "#0ea5e9",
    bg: "rgba(14,165,233,0.1)",
    title: "AI Demand Forecasting",
    desc: "Predict stock needs weeks ahead using ML models trained on your sales history.",
  },
  {
    icon: <BellOff size={17} />,
    color: "#f59e0b",
    bg: "rgba(245,158,11,0.1)",
    title: "Smart Low Stock Alerts",
    desc: "Get notified before a stockout happens — not after.",
  },
  {
    icon: <RefreshCw size={17} />,
    color: "#34d399",
    bg: "rgba(52,211,153,0.1)",
    title: "Automated Reorders",
    desc: "Auto-generate purchase orders based on forecast + supplier lead times.",
  },
  {
    icon: <Zap size={17} />,
    color: "#a78bfa",
    bg: "rgba(167,139,250,0.1)",
    title: "Real-time Analytics",
    desc: "Live dashboard with inventory health, turnover rates and category insights.",
  },
];

/* ── LEFT PANEL ── */
function LeftPanel() {
  return (
    <div className="lp">
      {/* radial glow */}
      <div style={{
        position: "absolute", inset: 0, pointerEvents: "none",
        background: "radial-gradient(ellipse 70% 55% at 35% 50%, rgba(14,165,233,0.07) 0%, transparent 70%), radial-gradient(ellipse 45% 40% at 80% 85%, rgba(99,102,241,0.06) 0%, transparent 60%)",
      }} />
      <HexCanvas />

      <div style={{ position: "relative", zIndex: 2, maxWidth: "440px" }}>

        {/* Logo */}
        <motion.div
          initial={{ opacity: 0, x: -16 }}
          animate={{ opacity: 1, x: 0 }}
          transition={{ duration: 0.5 }}
          style={{ display: "flex", alignItems: "center", gap: "13px", marginBottom: "48px" }}
        >
          <div style={{
            width: "44px", height: "44px", borderRadius: "11px",
            background: "linear-gradient(135deg, #0ea5e9, #6366f1)",
            display: "flex", alignItems: "center", justifyContent: "center",
            boxShadow: "0 0 24px rgba(14,165,233,0.4)",
          }}>
            <svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M2 20h20M6 20V10M12 20V4M18 20v-8"/>
            </svg>
          </div>
          <div>
            <div style={{ fontSize: "16px", fontWeight: 700, letterSpacing: "-0.3px", color: "#e8eaf0" }}>
              AI Inventory
            </div>
            <div style={{ fontSize: "10px", color: "rgba(14,165,233,0.6)", letterSpacing: "0.1em", textTransform: "uppercase", marginTop: "1px" }}>
              System · v2.4
            </div>
          </div>
        </motion.div>

        {/* Headline */}
        <motion.div
          initial={{ opacity: 0, y: 18 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.12, duration: 0.55 }}
          style={{ marginBottom: "40px" }}
        >
          <h1 style={{
            fontSize: "38px", fontWeight: 700, lineHeight: 1.12,
            letterSpacing: "-0.5px", color: "#f1f5f9", margin: 0,
          }}>
            Predict demand.<br />
            <span style={{
              background: "linear-gradient(90deg, #0ea5e9, #818cf8)",
              WebkitBackgroundClip: "text",
              WebkitTextFillColor: "transparent",
            }}>
              Never stock out.
            </span>
          </h1>
          <p style={{
            fontSize: "14px", color: "rgba(148,163,184,0.55)",
            marginTop: "14px", lineHeight: 1.7, maxWidth: "360px",
          }}>
            Everything your inventory team needs — forecasting, alerts, and automation — in one intelligent platform.
          </p>
        </motion.div>

        {/* Feature list */}
        <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
          {FEATURES.map((f, i) => (
            <motion.div
              key={f.title}
              className="feature-item"
              initial={{ opacity: 0, x: -16 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: 0.22 + i * 0.08, duration: 0.5 }}
            >
              <div className="feature-icon" style={{ background: f.bg }}>
                <span style={{ color: f.color }}>{f.icon}</span>
              </div>
              <div>
                <div style={{ fontSize: "13px", fontWeight: 600, color: "#e2e8f0", marginBottom: "3px" }}>
                  {f.title}
                </div>
                <div style={{ fontSize: "12px", color: "rgba(148,163,184,0.5)", lineHeight: 1.55 }}>
                  {f.desc}
                </div>
              </div>
            </motion.div>
          ))}
        </div>

      </div>
    </div>
  );
}

/* ── FORGOT PASSWORD PANEL ── */
function ForgotPanel({ onBack }) {
  const [step,        setStep]        = useState(1); // 1=email, 2=otp, 3=new password
  const [email,       setEmail]       = useState("");
  const [otp,         setOtp]         = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [resetToken,  setResetToken]  = useState("");
  const [loading,     setLoading]     = useState(false);
  const [error,       setError]       = useState("");
  const [success,     setSuccess]     = useState(false);

  // Step 1 — send OTP
  const handleSendOtp = async (e) => {
    e.preventDefault();
    setLoading(true); setError("");
    try {
      await forgotPassword(email);
      setStep(2);
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setLoading(false);
    }
  };

  // Step 2 — verify OTP
  const handleVerifyOtp = async (e) => {
    e.preventDefault();
    setLoading(true); setError("");
    try {
      const res = await verifyOtp(email, otp);
      setResetToken(res.data.reset_token);
      setStep(3);
    } catch (err) {
      setError(friendlyError(err, "Invalid OTP."));
    } finally {
      setLoading(false);
    }
  };

  // Step 3 — reset password
  const handleReset = async (e) => {
    e.preventDefault();
    if (newPassword.length < 6) { setError("Password must be at least 6 characters."); return; }
    setLoading(true); setError("");
    try {
      await resetPassword(resetToken, newPassword);
      setSuccess(true);
    } catch (err) {
      setError(friendlyError(err, "Reset failed. Please start over."));
    } finally {
      setLoading(false);
    }
  };

  return (
    <motion.div className="form-card"
      initial={{ opacity: 0, y: 28, scale: 0.98 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
    >
      <button onClick={onBack} style={{ background: "none", border: "none", cursor: "pointer", color: "rgba(148,163,184,0.5)", fontSize: "12px", marginBottom: "20px", padding: 0, display: "flex", alignItems: "center", gap: "4px" }}>
        ← Back to login
      </button>

      {/* Step indicators */}
      <div style={{ display: "flex", gap: "6px", marginBottom: "24px" }}>
        {[1, 2, 3].map(s => (
          <div key={s} style={{ flex: 1, height: "3px", borderRadius: "99px", background: s <= step ? "linear-gradient(135deg,#0ea5e9,#6366f1)" : "rgba(255,255,255,0.1)", transition: "background 0.3s" }} />
        ))}
      </div>

      {success ? (
        <div style={{ textAlign: "center", padding: "20px 0" }}>
          <div style={{ fontSize: "40px", marginBottom: "16px" }}>✅</div>
          <h3 style={{ fontSize: "18px", fontWeight: 600, color: "#f1f5f9", margin: "0 0 8px" }}>Password reset!</h3>
          <p style={{ fontSize: "13px", color: "rgba(148,163,184,0.5)" }}>You can now sign in with your new password.</p>
          <button onClick={onBack} className="btn-submit" style={{ marginTop: "20px", border: "none", cursor: "pointer" }}>
            Back to login
          </button>
        </div>
      ) : (
        <>
          <div style={{ marginBottom: "24px" }}>
            <h2 style={{ fontSize: "22px", fontWeight: 700, color: "#f1f5f9", margin: 0 }}>
              {step === 1 ? "Forgot password?" : step === 2 ? "Enter OTP" : "New password"}
            </h2>
            <p style={{ fontSize: "13px", color: "rgba(148,163,184,0.5)", marginTop: "6px" }}>
              {step === 1 ? "Enter your email to receive a 6-digit OTP."
               : step === 2 ? `Enter the 6-digit code sent to ${email}`
               : "Choose a new password for your account."}
            </p>
          </div>

          {error && (
            <div style={{ background: "rgba(239,68,68,0.08)", border: "0.5px solid rgba(239,68,68,0.2)", color: "#f87171", borderRadius: "10px", padding: "11px 14px", fontSize: "13px", marginBottom: "16px" }}>
              {error}
            </div>
          )}

          {/* Step 1 — Email */}
          {step === 1 && (
            <form onSubmit={handleSendOtp} style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
              <div className="field-wrap">
                <span className="field-icon"><Mail size={15} /></span>
                <input type="email" className="field-input" placeholder="you@company.com"
                  value={email} onChange={e => setEmail(e.target.value)} required />
              </div>
              <button type="submit" className="btn-submit" disabled={loading} style={{ border: "none", cursor: loading ? "not-allowed" : "pointer" }}>
                {loading ? "Sending OTP..." : "Send OTP"}
              </button>
            </form>
          )}

          {/* Step 2 — OTP */}
          {step === 2 && (
            <form onSubmit={handleVerifyOtp} style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
              <input className="field-input" placeholder="Enter 6-digit OTP" maxLength={6}
                value={otp} onChange={e => setOtp(e.target.value.replace(/\D/g, ""))} required
                style={{ textAlign: "center", fontSize: "22px", letterSpacing: "10px", fontFamily: "monospace", borderColor: "rgba(255,255,255,0.08)" }}
              />
              <button type="submit" className="btn-submit" disabled={loading || otp.length !== 6} style={{ border: "none", cursor: "pointer" }}>
                {loading ? "Verifying..." : "Verify OTP"}
              </button>
              <button type="button" onClick={() => { setStep(1); setOtp(""); setError(""); }}
                style={{ background: "none", border: "none", cursor: "pointer", color: "rgba(14,165,233,0.6)", fontSize: "12px" }}>
                Resend OTP
              </button>
            </form>
          )}

          {/* Step 3 — New Password */}
          {step === 3 && (
            <form onSubmit={handleReset} style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
              <div className="field-wrap">
                <span className="field-icon"><Lock size={15} /></span>
                <input type="password" className="field-input" placeholder="New password (min 6 chars)"
                  value={newPassword} onChange={e => setNewPassword(e.target.value)} required />
              </div>
              <button type="submit" className="btn-submit" disabled={loading} style={{ border: "none", cursor: loading ? "not-allowed" : "pointer" }}>
                {loading ? "Resetting..." : "Reset Password"}
              </button>
            </form>
          )}
        </>
      )}
    </motion.div>
  );
}

/* ── SIGN-UP PANEL (new users → viewer, confirmed by email code) ── */
const labelStyle = { fontSize: "10px", color: "rgba(148,163,184,0.45)", letterSpacing: "0.07em", textTransform: "uppercase", marginBottom: "7px", display: "block" };
const linkBtn    = { background: "none", border: "none", cursor: "pointer", color: "rgba(14,165,233,0.8)", fontSize: "12px", padding: 0 };

function SignupPanel({ onBack, onSignedIn, initialEmail = "", initialPassword = "", startAtCode = false }) {
  const [step,         setStep]         = useState(startAtCode ? "code" : "form");  // form | code
  const [email,        setEmail]        = useState(initialEmail);
  const [password,     setPassword]     = useState(initialPassword);
  const [confirm,      setConfirm]      = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [code,         setCode]         = useState("");
  const [captcha,      setCaptcha]      = useState("");
  const [captchaKey,   setCaptchaKey]   = useState(0);   // bump → fresh widget (tokens are single-use)
  const [cooldown,     setCooldown]     = useState(0);   // seconds until "Resend code" is allowed
  const [loading,      setLoading]      = useState(false);
  const [error,        setError]        = useState("");
  const [info,         setInfo]         = useState("");

  // resend countdown
  useEffect(() => {
    if (cooldown <= 0) return;
    const t = setTimeout(() => setCooldown(c => c - 1), 1000);
    return () => clearTimeout(t);
  }, [cooldown]);

  // arrived from login with an unverified account → send a fresh code straight away
  useEffect(() => {
    if (startAtCode && initialEmail) handleResend();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleSignup = async (e) => {
    e.preventDefault();
    if (password.length < 6) { setError("Password must be at least 6 characters."); return; }
    if (password !== confirm) { setError("Passwords do not match."); return; }
    if (turnstileEnabled && !captcha) { setError("Please complete the CAPTCHA check."); return; }
    setLoading(true); setError(""); setInfo("");
    try {
      const res = await registerUser({ email, password, captcha_token: captcha || null });
      setEmail(res.data.email || email);
      setInfo(`We sent a 6-digit code to ${res.data.email || email}. It expires in ${res.data.expires_in_minutes || 15} minutes.`);
      setCooldown(60);
      setStep("code");
    } catch (err) {
      const status = err?.response?.status;
      setError(
        status === 409 ? "An account with this email already exists. Try signing in."
        : status === 422 ? "Please enter a valid email address."
        : friendlyError(err, "Couldn't create your account. Please try again.")
      );
      setCaptchaKey(k => k + 1);   // the used token can't be reused
    } finally {
      setLoading(false);
    }
  };

  const handleVerify = async (e) => {
    e.preventDefault();
    if (code.length !== 6) { setError("Enter the 6-digit code from your email."); return; }
    setLoading(true); setError("");
    try {
      const res = await verifyEmail(email, code, password);
      onSignedIn(res.data);   // verified → logged in
    } catch (err) {
      setError(friendlyError(err, "That code didn't work. Please try again."));
      setLoading(false);
    }
  };

  async function handleResend() {
    if (cooldown > 0) return;
    setError(""); setInfo("");
    try {
      await resendVerification(email);
      setInfo(`A new code was sent to ${email}. Check your inbox and spam folder.`);
      setCode("");
      setCooldown(60);
    } catch (err) {
      const m = /wait (\d+) seconds/.exec(err?.response?.data?.detail || "");
      if (m) { setCooldown(Number(m[1])); setInfo(`A code was sent recently to ${email}. Check your inbox and spam folder.`); }
      else setError(friendlyError(err, "Couldn't send a new code. Please try again."));
    }
  }

  return (
    <motion.div className="form-card"
      initial={{ opacity: 0, y: 28, scale: 0.98 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: -20 }}
      transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
    >
      <button onClick={onBack} style={{ background: "none", border: "none", cursor: "pointer", color: "rgba(148,163,184,0.5)", fontSize: "12px", marginBottom: "20px", padding: 0, display: "flex", alignItems: "center", gap: "4px" }}>
        ← Back to login
      </button>

      {/* Step indicator */}
      <div style={{ display: "flex", gap: "6px", marginBottom: "24px" }}>
        {["form", "code"].map((s, i) => (
          <div key={s} style={{ flex: 1, height: "3px", borderRadius: "99px", background: i <= (step === "code" ? 1 : 0) ? "linear-gradient(135deg,#0ea5e9,#6366f1)" : "rgba(255,255,255,0.1)", transition: "background 0.3s" }} />
        ))}
      </div>

      <div style={{ marginBottom: "24px" }}>
        <div style={{ display: "inline-flex", alignItems: "center", gap: "6px", background: "rgba(14,165,233,0.07)", border: "0.5px solid rgba(14,165,233,0.15)", borderRadius: "99px", padding: "3px 10px", marginBottom: "14px" }}>
          {step === "form" ? <UserPlus size={11} color="rgba(14,165,233,0.7)" /> : <MailCheck size={11} color="rgba(14,165,233,0.7)" />}
          <span style={{ fontSize: "10px", color: "rgba(14,165,233,0.7)", letterSpacing: "0.07em" }}>{step === "form" ? "NEW ACCOUNT" : "VERIFY EMAIL"}</span>
        </div>
        <h2 style={{ fontSize: "26px", fontWeight: 700, color: "#f1f5f9", letterSpacing: "-0.6px", margin: 0 }}>
          {step === "form" ? "Create your account" : "Check your email"}
        </h2>
        <p style={{ fontSize: "13px", color: "rgba(148,163,184,0.45)", marginTop: "6px" }}>
          {step === "form"
            ? <>New accounts get <strong style={{ color: "rgba(148,163,184,0.75)" }}>viewer</strong> (read-only) access. We'll email you a code to confirm it's really you.</>
            : <>Enter the 6-digit code we sent to <strong style={{ color: "rgba(148,163,184,0.85)" }}>{email}</strong>.</>}
        </p>
      </div>

      {info && !error && (
        <div style={{ background: "rgba(14,165,233,0.07)", border: "0.5px solid rgba(14,165,233,0.2)", color: "rgba(125,211,252,0.95)", borderRadius: "10px", padding: "11px 14px", fontSize: "13px", marginBottom: "16px" }}>
          {info}
        </div>
      )}
      {error && (
        <div style={{ background: "rgba(239,68,68,0.08)", border: "0.5px solid rgba(239,68,68,0.2)", color: "#f87171", borderRadius: "10px", padding: "11px 14px", fontSize: "13px", marginBottom: "16px" }}>
          {error}
        </div>
      )}

      {step === "form" ? (
        <form onSubmit={handleSignup} style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
          <div>
            <label style={labelStyle}>Email address</label>
            <div className="field-wrap">
              <span className="field-icon"><Mail size={15} /></span>
              <input type="email" className="field-input" placeholder="you@company.com" autoComplete="email"
                value={email} onChange={e => { setEmail(e.target.value); setError(""); }} required />
            </div>
          </div>

          <div>
            <label style={labelStyle}>Password</label>
            <div className="field-wrap">
              <span className="field-icon"><Lock size={15} /></span>
              <input type={showPassword ? "text" : "password"} className="field-input field-input-pr" placeholder="At least 6 characters" autoComplete="new-password"
                value={password} onChange={e => { setPassword(e.target.value); setError(""); }} required minLength={6} />
              <button type="button" onClick={() => setShowPassword(p => !p)}
                style={{ position: "absolute", right: "13px", top: "50%", transform: "translateY(-50%)", background: "none", border: "none", cursor: "pointer", color: "rgba(148,163,184,0.4)", display: "flex", padding: 0 }}>
                {showPassword ? <EyeOff size={15}/> : <Eye size={15}/>}
              </button>
            </div>
          </div>

          <div>
            <label style={labelStyle}>Confirm password</label>
            <div className="field-wrap">
              <span className="field-icon"><Lock size={15} /></span>
              <input type={showPassword ? "text" : "password"} className="field-input" placeholder="Repeat your password" autoComplete="new-password"
                value={confirm} onChange={e => { setConfirm(e.target.value); setError(""); }} required />
            </div>
          </div>

          <Turnstile resetKey={captchaKey} onToken={setCaptcha}
            onLoadError={() => setError("The CAPTCHA couldn't load. Check your connection or disable ad-blockers, then reload the page.")} />

          <motion.button type="submit" className="btn-submit" disabled={loading || (turnstileEnabled && !captcha)}
            whileHover={!loading ? { scale: 1.015 } : {}}
            whileTap={!loading ? { scale: 0.975 } : {}}>
            {loading ? "Creating account..." : <>Create account <ArrowRight size={16} /></>}
          </motion.button>
        </form>
      ) : (
        <form onSubmit={handleVerify} style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
          <input className="field-input" placeholder="000000" maxLength={6} inputMode="numeric" autoComplete="one-time-code" autoFocus
            value={code} onChange={e => { setCode(e.target.value.replace(/\D/g, "")); setError(""); }} required
            style={{ textAlign: "center", fontSize: "22px", letterSpacing: "10px", fontFamily: "monospace", paddingLeft: "14px" }}
          />
          <motion.button type="submit" className="btn-submit" disabled={loading || code.length !== 6}
            whileHover={!loading ? { scale: 1.015 } : {}}
            whileTap={!loading ? { scale: 0.975 } : {}}>
            {loading ? "Verifying..." : <>Verify &amp; continue <ArrowRight size={16} /></>}
          </motion.button>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: "12px" }}>
            <button type="button" onClick={handleResend} disabled={cooldown > 0}
              style={{ ...linkBtn, opacity: cooldown > 0 ? 0.45 : 1, cursor: cooldown > 0 ? "default" : "pointer" }}>
              {cooldown > 0 ? `Resend code in ${cooldown}s` : "Resend code"}
            </button>
            <button type="button" onClick={() => { setStep("form"); setError(""); setInfo(""); setCode(""); setCaptchaKey(k => k + 1); }} style={linkBtn}>
              Use a different email
            </button>
          </div>
        </form>
      )}

      <p style={{ textAlign: "center", fontSize: "12px", color: "rgba(148,163,184,0.5)", marginTop: "20px" }}>
        Already have an account?{" "}
        <button type="button" onClick={onBack} style={linkBtn}>Sign in</button>
      </p>
    </motion.div>
  );
}

/* ── RIGHT PANEL ── */
function RightPanel() {
  const [email,        setEmail]        = useState("");
  const [password,     setPassword]     = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe,   setRememberMe]   = useState(false);
  const [loading,      setLoading]      = useState(false);
  const [error,        setError]        = useState("");
  const [focused,      setFocused]      = useState(null);
  const [showForgot,   setShowForgot]   = useState(false);
  const [showSignup,   setShowSignup]   = useState(false);
  const [needsVerify,  setNeedsVerify]  = useState(false);      // login refused: email not verified yet
  const [verifyFor,    setVerifyFor]    = useState(null);       // email to verify when opened from login
  const [waking,       setWaking]       = useState(false);      // login request waiting on a sleeping server
  const [server,       setServer]       = useState("checking"); // checking | waking | ready | offline
  const navigate = useNavigate();
  const { login } = useAuth();

  // wake the backend as soon as the page opens, so it's ready by the time the user submits
  useEffect(() => {
    let done = false;
    const slow = setTimeout(() => { if (!done) setServer("waking"); }, 2500);
    pingServer()
      .then(() => setServer("ready"))
      .catch(err => setServer(err?.response && err.response.status < 500 ? "ready" : "offline"))
      .finally(() => { done = true; clearTimeout(slow); });
    return () => { done = true; clearTimeout(slow); };
  }, []);

  // shared by sign-in and sign-up: store token, save user, go to dashboard
  const finishLogin = (data, remember) => {
    localStorage.removeItem("token");
    sessionStorage.removeItem("token");
    (remember ? localStorage : sessionStorage).setItem("token", data.token);
    login(data);
    navigate("/dashboard");
  };

  // auto-fill if remember_me was set before
  useEffect(() => {
    const saved = localStorage.getItem("remembered_email");
    if (saved) { setEmail(saved); setRememberMe(true); }
  }, []);

  const handleLogin = async (e) => {
    e.preventDefault();
    setLoading(true); setError(""); setNeedsVerify(false);
    try {
      const res = await withWakeRetry(
        () => loginUser({ email, password, remember_me: rememberMe }),
        setWaking,
      );
      setServer("ready");

      // remember email for 7 days
      if (rememberMe) {
        localStorage.setItem("remembered_email", email);
      } else {
        localStorage.removeItem("remembered_email");
      }

      finishLogin(res.data, rememberMe);
    } catch (err) {
      if (isServerWaking(err)) setServer("offline");
      setNeedsVerify(isUnverified(err));
      setError(loginErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="rp">
      <div style={{ position: "absolute", inset: 0, pointerEvents: "none", background: "radial-gradient(ellipse 70% 50% at 75% 30%, rgba(14,165,233,0.05) 0%, transparent 70%), radial-gradient(ellipse 40% 40% at 20% 85%, rgba(99,102,241,0.05) 0%, transparent 60%)" }} />

      <svg style={{ position:"absolute", top:0, right:0, pointerEvents:"none", opacity:0.12 }} width="140" height="140">
        <path d="M140 0 L140 60 M140 0 L80 0" stroke="#0ea5e9" strokeWidth="0.5" fill="none"/>
        <path d="M140 0 L140 30 M140 0 L110 0" stroke="#0ea5e9" strokeWidth="0.5" fill="none"/>
      </svg>
      <svg style={{ position:"absolute", bottom:0, left:0, pointerEvents:"none", opacity:0.12 }} width="140" height="140">
        <path d="M0 140 L0 80 M0 140 L60 140" stroke="#6366f1" strokeWidth="0.5" fill="none"/>
      </svg>

      <AnimatePresence mode="wait">
        {showForgot ? (
          <ForgotPanel key="forgot" onBack={() => setShowForgot(false)} />
        ) : showSignup ? (
          <SignupPanel key={verifyFor ? `verify-${verifyFor}` : "signup"}
            initialEmail={verifyFor || ""} initialPassword={verifyFor ? password : ""} startAtCode={Boolean(verifyFor)}
            onBack={() => { setShowSignup(false); setVerifyFor(null); }}
            onSignedIn={(data) => finishLogin(data, false)} />
        ) : (
          <motion.div
            key="login"
            className="form-card"
            initial={{ opacity: 0, y: 28, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -20 }}
            transition={{ duration: 0.6, ease: [0.22, 1, 0.36, 1] }}
          >
            {/* Heading */}
            <div style={{ marginBottom: "32px" }}>
              <div style={{ display: "inline-flex", alignItems: "center", gap: "6px", background: "rgba(14,165,233,0.07)", border: "0.5px solid rgba(14,165,233,0.15)", borderRadius: "99px", padding: "3px 10px", marginBottom: "14px" }}>
                <ShieldCheck size={11} color="rgba(14,165,233,0.7)" />
                <span style={{ fontSize: "10px", color: "rgba(14,165,233,0.7)", letterSpacing: "0.07em" }}>SECURE ACCESS</span>
              </div>
              <h2 style={{ fontSize: "26px", fontWeight: 700, color: "#f1f5f9", letterSpacing: "-0.6px", margin: 0 }}>Welcome back</h2>
              <p style={{ fontSize: "13px", color: "rgba(148,163,184,0.45)", marginTop: "6px" }}>Sign in to your inventory workspace</p>

              {/* Server status — only shown while it isn't ready */}
              {(server === "waking" || server === "offline") && (
                <div style={{ display: "flex", alignItems: "center", gap: "8px", marginTop: "12px", fontSize: "12px",
                  color: server === "waking" ? "rgba(251,191,36,0.85)" : "rgba(248,113,113,0.9)" }}>
                  <span style={{ width: "7px", height: "7px", borderRadius: "99px", flexShrink: 0,
                    background: server === "waking" ? "#fbbf24" : "#f87171",
                    animation: server === "waking" ? "pulse 1.2s ease-in-out infinite" : "none" }} />
                  {server === "waking"
                    ? "Waking up the server — this can take up to a minute on first visit…"
                    : "Can't reach the server. Check your connection, or try again in a moment."}
                </div>
              )}
            </div>

            {/* Error */}
            <AnimatePresence>
              {error && (
                <motion.div initial={{ opacity: 0, height: 0, marginBottom: 0 }} animate={{ opacity: 1, height: "auto", marginBottom: "20px" }} exit={{ opacity: 0, height: 0, marginBottom: 0 }}
                  style={{ background: "rgba(239,68,68,0.08)", border: "0.5px solid rgba(239,68,68,0.2)", color: "#f87171", borderRadius: "10px", padding: "11px 14px", fontSize: "13px", overflow: "hidden" }}>
                  {error}
                  {needsVerify && (
                    <button type="button"
                      onClick={() => { setVerifyFor(email.trim().toLowerCase()); setShowSignup(true); setError(""); setNeedsVerify(false); }}
                      style={{ display: "block", marginTop: "8px", background: "none", border: "none", padding: 0, cursor: "pointer", color: "rgba(125,211,252,0.95)", fontSize: "13px", fontWeight: 600 }}>
                      Verify email now →
                    </button>
                  )}
                </motion.div>
              )}
            </AnimatePresence>

            <form onSubmit={handleLogin} style={{ display: "flex", flexDirection: "column", gap: "16px" }}>

              {/* Email */}
              <div>
                <label style={{ fontSize: "10px", color: "rgba(148,163,184,0.45)", letterSpacing: "0.07em", textTransform: "uppercase", marginBottom: "7px", display: "block" }}>Email address</label>
                <div className="field-wrap">
                  <span className="field-icon"><Mail size={15} /></span>
                  <input type="email" className="field-input" placeholder="you@company.com"
                    value={email} onChange={e => setEmail(e.target.value)} required
                    onFocus={() => setFocused("email")} onBlur={() => setFocused(null)}
                    style={{ borderColor: focused === "email" ? "rgba(14,165,233,0.45)" : "rgba(255,255,255,0.08)" }}
                  />
                </div>
              </div>

              {/* Password */}
              <div>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "7px" }}>
                  <label style={{ fontSize: "10px", color: "rgba(148,163,184,0.45)", letterSpacing: "0.07em", textTransform: "uppercase" }}>Password</label>
                  <button type="button" onClick={() => setShowForgot(true)}
                    style={{ fontSize: "11px", color: "rgba(14,165,233,0.6)", background: "none", border: "none", cursor: "pointer", padding: 0 }}>
                    Forgot password?
                  </button>
                </div>
                <div className="field-wrap">
                  <span className="field-icon"><Lock size={15} /></span>
                  <input type={showPassword ? "text" : "password"} className="field-input field-input-pr"
                    placeholder="••••••••••••" value={password} onChange={e => setPassword(e.target.value)} required
                    onFocus={() => setFocused("pass")} onBlur={() => setFocused(null)}
                    style={{ borderColor: focused === "pass" ? "rgba(14,165,233,0.45)" : "rgba(255,255,255,0.08)" }}
                  />
                  <button type="button" onClick={() => setShowPassword(p => !p)}
                    style={{ position: "absolute", right: "13px", top: "50%", transform: "translateY(-50%)", background: "none", border: "none", cursor: "pointer", color: "rgba(148,163,184,0.4)", display: "flex", padding: 0 }}>
                    {showPassword ? <EyeOff size={15}/> : <Eye size={15}/>}
                  </button>
                </div>
              </div>

              {/* Remember Me */}
              <label style={{ display: "flex", alignItems: "center", gap: "10px", cursor: "pointer", userSelect: "none" }}>
                <div onClick={() => setRememberMe(r => !r)} style={{
                  width: "18px", height: "18px", borderRadius: "5px", flexShrink: 0,
                  border: rememberMe ? "none" : "0.5px solid rgba(255,255,255,0.2)",
                  background: rememberMe ? "linear-gradient(135deg,#0ea5e9,#6366f1)" : "rgba(0,0,0,0.3)",
                  display: "flex", alignItems: "center", justifyContent: "center", transition: "all 0.15s",
                }}>
                  {rememberMe && (
                    <svg width="10" height="10" viewBox="0 0 12 12" fill="none">
                      <path d="M2 6l3 3 5-5" stroke="white" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"/>
                    </svg>
                  )}
                </div>
                <span style={{ fontSize: "12px", color: "rgba(148,163,184,0.6)" }}>
                  Remember me for 7 days
                </span>
              </label>

              <div style={{ height: "2px" }} />

              {/* Submit */}
              <motion.button type="submit" className="btn-submit" disabled={loading}
                whileHover={!loading ? { scale: 1.015 } : {}}
                whileTap={!loading ? { scale: 0.975 } : {}}>
                {loading ? (
                  <>
                    <svg style={{ animation: "spin 0.8s linear infinite" }} width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="white" strokeWidth="2.5" strokeLinecap="round">
                      <path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83M2 12h4M18 12h4M4.93 19.07l2.83-2.83M16.24 7.76l2.83-2.83"/>
                    </svg>
                    {waking ? "Waking up server… (up to a minute)" : "Authenticating..."}
                  </>
                ) : (
                  <>Sign in to dashboard <ArrowRight size={16} /></>
                )}
              </motion.button>

            </form>

            {/* Sign-up link */}
            <p style={{ textAlign: "center", fontSize: "12px", color: "rgba(148,163,184,0.5)", marginTop: "20px", marginBottom: 0 }}>
              New here?{" "}
              <button type="button" onClick={() => { setVerifyFor(null); setShowSignup(true); setError(""); setNeedsVerify(false); }}
                style={{ background: "none", border: "none", cursor: "pointer", color: "rgba(14,165,233,0.8)", fontSize: "12px", padding: 0, fontWeight: 600 }}>
                Create an account
              </button>
            </p>

            {/* Trust bar */}
            <div style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: "20px", marginTop: "28px", paddingTop: "20px", borderTop: "0.5px solid rgba(255,255,255,0.05)" }}>
              {[{ icon: "🔒", text: "JWT secured" }, { icon: "⚡", text: "99.9% uptime" }].map(item => (
                <div key={item.text} style={{ display: "flex", alignItems: "center", gap: "5px" }}>
                  <span style={{ fontSize: "11px" }}>{item.icon}</span>
                  <span style={{ fontSize: "11px", color: "rgba(148,163,184,0.3)" }}>{item.text}</span>
                </div>
              ))}
            </div>

          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

/* ── ROOT ── */
export default function Login() {
  return (
    <>
      <style>{GLOBAL_CSS}</style>
      <div className="login-root">
        <LeftPanel />
        <RightPanel />
      </div>
    </>
  );
}