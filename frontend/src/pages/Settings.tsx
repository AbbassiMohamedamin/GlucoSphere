import { useState } from "react";

import { useProfile, useUpdateProfile } from "@/api/hooks";
import { useAuth } from "@/app/auth";
import { PageStyle } from "@/components/template/PageStyle";
import { AppFrame, Main } from "@/components/template/TopBar";
import {
  ErrorNote,
  INK_MUTED,
  Spinner,
  card,
  h1Style,
  h2Style,
  subStyle,
} from "@/components/template/ui";
import { medicalReport as settingsCss } from "@/styles/pageCss";

const field: React.CSSProperties = {
  width: "100%",
  minHeight: 46,
  padding: "0 14px",
  borderRadius: 10,
  border: "1px solid #8493A6",
  font: "inherit",
  fontSize: 15,
  boxSizing: "border-box",
};

export default function Settings() {
  const { user, signOut } = useAuth();
  const { data, isLoading, error } = useProfile();
  const update = useUpdateProfile();
  const [saved, setSaved] = useState(false);

  return (
    <AppFrame>
      <PageStyle css={settingsCss} />
      <Main>
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <h1 style={h1Style}>Settings</h1>
          <p style={subStyle}>Your account and profile.</p>
        </div>

        {isLoading && <Spinner />}
        {error ? <ErrorNote error={error} /> : null}

        <div style={{ display: "flex", flexWrap: "wrap", gap: 24, alignItems: "flex-start" }}>
          <section style={{ ...card(24), flex: "1 1 320px", display: "flex", flexDirection: "column", gap: 14 }}>
            <h2 style={h2Style}>Account</h2>
            {[
              ["Name", `${user?.first_name ?? ""} ${user?.last_name ?? ""}`.trim()],
              ["Email", user?.email],
              ["Role", user?.role],
            ].map(([label, value]) => (
              <div key={label} style={{ display: "flex", flexDirection: "column", gap: 2, padding: "10px 0", borderTop: "1px solid #E6EBF2" }}>
                <span style={{ fontSize: 13, color: INK_MUTED }}>{label}</span>
                <span style={{ fontSize: 15, fontWeight: 600 }}>{value}</span>
              </div>
            ))}
            <div>
              <button
                type="button"
                className="btn"
                onClick={signOut}
                style={{
                  minHeight: 46, padding: "0 18px", borderRadius: 10,
                  background: "#FFFFFF", color: "#0B1F33", border: "1px solid #8493A6",
                  font: "inherit", fontSize: 15, fontWeight: 600, cursor: "pointer",
                }}
              >
                Sign out
              </button>
            </div>
          </section>

          <section style={{ ...card(24), flex: "1 1 320px" }}>
            <h2 style={{ ...h2Style, marginBottom: 14 }}>Your diabetes</h2>
            <form
              style={{ display: "flex", flexDirection: "column", gap: 14 }}
              onSubmit={(event) => {
                event.preventDefault();
                const form = new FormData(event.currentTarget);
                update.mutate(Object.fromEntries(form), { onSuccess: () => setSaved(true) });
              }}
            >
              <label style={{ fontSize: 14, fontWeight: 600 }}>
                Type
                <select name="diabetes_type" style={{ ...field, marginTop: 6 }} defaultValue={data?.profile.diabetes_type ?? ""}>
                  <option value="">Prefer not to say</option>
                  <option value="type_1">Type 1</option>
                  <option value="type_2">Type 2</option>
                  <option value="gestational">Gestational</option>
                  <option value="prediabetes">Prediabetes</option>
                  <option value="none">Not diagnosed</option>
                </select>
              </label>
              <label style={{ fontSize: 14, fontWeight: 600 }}>
                How you check your glucose
                <select name="monitoring" style={{ ...field, marginTop: 6 }} defaultValue={data?.profile.monitoring ?? ""}>
                  <option value="">Prefer not to say</option>
                  <option value="meter">Finger-prick meter</option>
                  <option value="cgm">Continuous monitor (CGM)</option>
                  <option value="none">I do not check</option>
                </select>
              </label>
              <label style={{ fontSize: 14, fontWeight: 600 }}>
                Treatment
                <select name="treatment" style={{ ...field, marginTop: 6 }} defaultValue={data?.profile.treatment ?? ""}>
                  <option value="">Prefer not to say</option>
                  <option value="lifestyle">Lifestyle only</option>
                  <option value="tablets">Tablets</option>
                  <option value="insulin">Insulin</option>
                </select>
              </label>
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <button
                  type="submit"
                  className="btn"
                  disabled={update.isPending}
                  style={{
                    minHeight: 46, padding: "0 18px", borderRadius: 10,
                    background: "#1657C4", color: "#FFFFFF", border: "1px solid #1657C4",
                    font: "inherit", fontSize: 15, fontWeight: 600, cursor: "pointer",
                  }}
                >
                  Save
                </button>
                {saved && (
                  <span role="status" style={{ fontSize: 15, fontWeight: 600, color: "#0F766E" }}>
                    Saved
                  </span>
                )}
              </div>
            </form>
          </section>

          <section style={{ ...card(24), flex: "1 1 320px", display: "flex", flexDirection: "column", gap: 10 }}>
            <h2 style={h2Style}>Profile completeness</h2>
            <span style={{ fontSize: 15, color: INK_MUTED }}>{data?.completeness.label}</span>
            <span aria-hidden="true" style={{ display: "block", height: 8, borderRadius: 999, background: "#E6EBF2", overflow: "hidden" }}>
              <span
                style={{
                  display: "block", height: "100%", borderRadius: 999,
                  width: `${(data?.completeness.weighted ?? 0) * 100}%`, background: "#1657C4",
                }}
              />
            </span>
            {data && data.missing_features.length > 0 && (
              <>
                <span style={{ fontSize: 14, fontWeight: 600, color: INK_MUTED, marginTop: 6 }}>
                  Still unanswered
                </span>
                <span style={{ fontSize: 14, color: INK_MUTED, lineHeight: 1.5 }}>
                  {data.missing_features.map((n) => n.replace(/_/g, " ")).join(", ")}
                </span>
              </>
            )}
            <p style={{ margin: "6px 0 0", fontSize: 14, lineHeight: 1.55, color: INK_MUTED }}>
              Your answers are used to compute your own score and, in aggregate
              only, to compare you with similar profiles. They are never shown to
              other users.
            </p>
          </section>
        </div>
      </Main>
    </AppFrame>
  );
}
