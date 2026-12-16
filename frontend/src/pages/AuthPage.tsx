import { FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";
import { login, signup } from "../api";

const s: Record<string, React.CSSProperties> = {
  page: { minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center" },
  card: {
    background: "#fff", borderRadius: 12, padding: 40, width: 380,
    boxShadow: "0 4px 24px #0001",
  },
  h1: { margin: "0 0 24px", fontSize: 24, fontWeight: 700, textAlign: "center" },
  tabs: { display: "flex", marginBottom: 24, borderBottom: "2px solid #e2e8f0" },
  tab: (active: boolean): React.CSSProperties => ({
    flex: 1, padding: "10px 0", border: "none", background: "none", cursor: "pointer",
    fontWeight: active ? 700 : 400, color: active ? "#6366f1" : "#64748b",
    borderBottom: active ? "2px solid #6366f1" : "2px solid transparent",
    marginBottom: -2,
  }),
  label: { display: "block", marginBottom: 6, fontSize: 14, fontWeight: 500 },
  input: {
    display: "block", width: "100%", padding: "10px 12px", marginBottom: 16,
    border: "1px solid #cbd5e1", borderRadius: 8, fontSize: 15,
  },
  btn: {
    display: "block", width: "100%", padding: "12px 0", background: "#6366f1",
    color: "#fff", border: "none", borderRadius: 8, fontSize: 16, fontWeight: 600,
    cursor: "pointer",
  },
  err: { color: "#ef4444", fontSize: 14, marginTop: 12, textAlign: "center" },
};

export default function AuthPage() {
  const nav = useNavigate();
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      let tokens;
      if (mode === "login") {
        tokens = await login(email, password);
      } else {
        tokens = await signup(email, password, fullName, companyName);
      }
      localStorage.setItem("access_token", tokens.access_token);
      localStorage.setItem("refresh_token", tokens.refresh_token);
      nav("/upload");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div style={s.page}>
      <div style={s.card}>
        <h1 style={s.h1}>RFPilot</h1>
        <div style={s.tabs}>
          <button style={s.tab(mode === "login")} onClick={() => setMode("login")}>
            Sign In
          </button>
          <button style={s.tab(mode === "signup")} onClick={() => setMode("signup")}>
            Sign Up
          </button>
        </div>
        <form onSubmit={handleSubmit}>
          {mode === "signup" && (
            <>
              <label style={s.label}>Full Name</label>
              <input
                style={s.input} value={fullName} required
                onChange={(e) => setFullName(e.target.value)}
              />
              <label style={s.label}>Company</label>
              <input
                style={s.input} value={companyName} required
                onChange={(e) => setCompanyName(e.target.value)}
              />
            </>
          )}
          <label style={s.label}>Email</label>
          <input
            style={s.input} type="email" value={email} required
            onChange={(e) => setEmail(e.target.value)}
          />
          <label style={s.label}>Password</label>
          <input
            style={s.input} type="password" value={password} required
            onChange={(e) => setPassword(e.target.value)}
          />
          <button style={s.btn} type="submit" disabled={loading}>
            {loading ? "Please wait…" : mode === "login" ? "Sign In" : "Create Account"}
          </button>
        </form>
        {error && <p style={s.err}>{error}</p>}
      </div>
    </div>
  );
}
