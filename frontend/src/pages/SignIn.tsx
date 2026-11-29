import { useState, type FormEvent } from "react";
import { useLocation, useNavigate } from "react-router-dom";

import { useAuth } from "@/app/auth";
import { api } from "@/api/client";
import type { Notification } from "@/api/types";
import { PageStyle } from "@/components/template/PageStyle";
import { SignInCss } from "@/template/css";
import { SignInView } from "@/template/SignIn.view";

const DEMO = [
  ["Patient", "amira@example.com"],
  ["Clinician", "dr.said@example.com"],
  ["Admin", "admin@example.com"],
] as const;

export default function SignIn() {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from;

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [keep, setKeep] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await signIn(email.trim(), password);
      let target = from ?? "/dashboard";
      if (!from) {
        // A newly published question gets the template's alert pop-up first.
        const notes = await api.get<Notification[]>("/profile/notifications?unread_only=true").catch(() => []);
        if (notes.some((n) => n.kind === "new_question")) target = "/question";
      }
      navigate(target, { replace: true });
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Sign-in failed.");
    } finally {
      setBusy(false);
    }
  }

  const v = {
    submit,
    email,
    setEmail: (e: React.ChangeEvent<HTMLInputElement>) => setEmail(e.target.value),
    password,
    setPassword: (e: React.ChangeEvent<HTMLInputElement>) => setPassword(e.target.value),
    keep,
    setKeep: (e: React.ChangeEvent<HTMLInputElement>) => setKeep(e.target.checked),
    busy,
    submitLabel: busy ? "Signing in…" : "Sign in",
    error: error ? (
      <p role="alert" style={{ margin: 0, padding: "12px 14px", borderRadius: 10, background: "#FCEBED", color: "#8E1626", fontSize: 14 }}>
        {error === "Invalid credentials" || /401|incorrect|invalid/i.test(error) ? "That email and password do not match. Please try again." : error}
      </p>
    ) : null,
    demo: import.meta.env.DEV ? (
      <div style={{ borderTop: "1px solid #E6EBF2", paddingTop: 16, fontSize: 13, color: "#4B5B6E" }}>
        <p style={{ margin: "0 0 8px", fontWeight: 600 }}>Demo accounts (password glucose123)</p>
        {DEMO.map(([role, address]) => (
          <div key={address} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
            <span><strong style={{ color: "#0B1F33" }}>{role}</strong> {address}</span>
            <button
              type="button"
              onClick={() => { setEmail(address); setPassword("glucose123"); }}
              style={{ minHeight: 36, border: 0, background: "none", color: "#1657C4", font: "inherit", fontWeight: 600, cursor: "pointer", padding: 0 }}
            >
              Use
            </button>
          </div>
        ))}
      </div>
    ) : null,
  };

  return (
    <>
      <PageStyle css={SignInCss} />
      <SignInView v={v} />
    </>
  );
}
