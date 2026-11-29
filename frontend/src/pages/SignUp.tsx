import { useState, type ChangeEvent, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";

import { useAuth } from "@/app/auth";
import { PageStyle } from "@/components/template/PageStyle";
import { SignUpCss } from "@/template/css";
import { SignUpView } from "@/template/SignUp.view";

const TEXT = ["first_name", "last_name", "email", "password", "confirm"] as const;

export default function SignUp() {
  const { signUp } = useAuth();
  const navigate = useNavigate();
  const [f, setF] = useState({ first_name: "", last_name: "", email: "", password: "", confirm: "", terms: false });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const strong = f.password.length >= 8 && /\d/.test(f.password);
  const set: Record<string, (e: ChangeEvent<HTMLInputElement>) => void> = Object.fromEntries(
    TEXT.map((key) => [key, (e: ChangeEvent<HTMLInputElement>) => setF((all) => ({ ...all, [key]: e.target.value }))]),
  );
  set.terms = (e) => setF((all) => ({ ...all, terms: e.target.checked }));

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!strong) return setError("Your password needs at least 8 characters, including a number.");
    if (f.password !== f.confirm) return setError("The two passwords do not match.");
    if (!f.terms) return setError("Please accept the terms to continue.");
    setBusy(true);
    setError(null);
    try {
      await signUp({
        email: f.email.trim(), password: f.password,
        first_name: f.first_name.trim(), last_name: f.last_name.trim(), accepted_terms: true,
      });
      // New accounts start with the profile bot, which builds the first risk score.
      navigate("/profile-bot", { replace: true });
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "We could not create your account.");
    } finally {
      setBusy(false);
    }
  }

  const v = {
    f,
    set,
    submit,
    busy,
    submitLabel: busy ? "Creating your account…" : "Create account",
    hintColor: f.password && !strong ? "#8E1626" : "#4B5B6E",
    error: error ? (
      <p role="alert" style={{ margin: 0, padding: "12px 14px", borderRadius: 10, background: "#FCEBED", color: "#8E1626", fontSize: 14 }}>{error}</p>
    ) : null,
  };

  return (
    <>
      <PageStyle css={SignUpCss} />
      <SignUpView v={v} />
    </>
  );
}
