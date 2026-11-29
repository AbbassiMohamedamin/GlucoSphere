import type { CSSProperties, ReactNode } from "react";

import { useModels } from "@/api/hooks";
import { PageStyle } from "@/components/template/PageStyle";
import { AppFrame, Main } from "@/components/template/TopBar";
import {
  INK_MUTED,
  Spinner,
  card,
  h1Style,
  h2Style,
  subStyle,
} from "@/components/template/ui";
import { medicalReport as aboutCss } from "@/styles/pageCss";

/**
 * What each model is, and where it falls short.
 *
 * This page exists because both shipped models come with headline numbers that
 * overstate them. A health product that quotes those numbers without the
 * caveats is misleading its users, so the figures here are the measured ones.
 */
export default function About() {
  const { data: models, isLoading } = useModels();

  return (
    <AppFrame>
      <PageStyle css={aboutCss} />
      <Main>
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <h1 style={h1Style}>How these models work</h1>
          <p style={subStyle}>
            Including what they get wrong. Every number here is measured, not
            claimed.
          </p>
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", gap: 24, alignItems: "flex-start" }}>
          <section style={{ ...card(28), flex: "1 1 420px", display: "flex", flexDirection: "column", gap: 14 }}>
            <Head title="Lifestyle risk score" tone="good" badge="drives your trend" />
            {isLoading ? (
              <Spinner />
            ) : (
              <>
                <Stats
                  rows={[
                    ["ROC AUC", fmt(models?.lifestyle?.roc_auc)],
                    ["Threshold", fmt(models?.lifestyle?.threshold)],
                    ["Inputs", `${models?.lifestyle?.n_features ?? "—"} features`],
                    ["Uses lab values", "No"],
                  ]}
                />
                <Prose>
                  <p>
                    Trained for this platform on NHANES adults aged 20 and over
                    (5,592 people, 12.9% of them diagnosed), using only things
                    you can tell us yourself: demographics, questionnaire
                    answers, diet recall and self-reported measurements.
                  </p>
                  <p>
                    <strong>What it actually predicts.</strong> Whether a person
                    has been <em>told by a doctor</em> that they have diabetes.
                    That is not the same as having it: someone undiagnosed looks
                    negative to this model, so it tends to under-call exactly
                    the people screening is meant to find.
                  </p>
                  <p>
                    <strong>The threshold is deliberate.</strong> It is set to
                    catch about 85% of diagnosed cases, which means roughly two
                    in three people flagged as higher risk will not have
                    diabetes. For a screening tool that is the right trade, but
                    it is why a high score is a prompt to check, not a finding.
                  </p>
                </Prose>
              </>
            )}
          </section>

          <section style={{ ...card(28), flex: "1 1 420px", display: "flex", flexDirection: "column", gap: 14 }}>
            <Head title="Clinically verified score" tone="warn" badge="read the caveat" />
            {isLoading ? (
              <Spinner />
            ) : (
              <>
                <Stats
                  rows={[
                    ["Reported AUC", fmt(models?.clinical?.roc_auc)],
                    ["Threshold", fmt(models?.clinical?.threshold)],
                    ["Inputs", `${models?.clinical?.n_features ?? "—"} features`],
                    ["Uses lab values", "Yes, required"],
                  ]}
                />
                <Prose>
                  <p>
                    <strong style={{ color: "#8E1626" }}>
                      Its headline accuracy is inflated.
                    </strong>{" "}
                    One of its inputs encodes whether your HbA1c is in the
                    diabetic range, while the thing it predicts is a diabetes
                    diagnosis. Those are nearly the same statement, so a large
                    part of that 0.96 is the model reading the answer off its
                    own input rather than predicting anything.
                  </p>
                  <p>
                    We still show it, because with real lab values it is a
                    useful summary of a full clinical picture. We just do not
                    present that number as predictive accuracy, and neither
                    should you.
                  </p>
                  <p>
                    <strong>Why it stays locked.</strong> HbA1c and its
                    categories carry roughly 45% of this model's importance.
                    Without them the missing values are filled with population
                    averages and almost everyone comes out near the base rate,
                    so the score would look precise while meaning nothing. We
                    would rather show you nothing than that.
                  </p>
                </Prose>
              </>
            )}
          </section>
        </div>

        <section style={{ ...card(28), display: "flex", flexDirection: "column", gap: 14 }}>
          <Head title="Retinopathy screening" tone="warn" badge="screening only" />
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))",
              gap: 24,
            }}
          >
            <Prose>
              <p>
                A DenseNet-121 trained on the APTOS 2019 fundus dataset, grading
                images into five stages from no retinopathy to proliferative.
              </p>
              <p>
                <strong>About 82% of grades match the specialist&apos;s grade</strong>{" "}
                on images the model did not train on, with a quadratic kappa of
                0.89. Each photo is filtered to bring out blood vessels, resized
                and checked from three angles, exactly as during training.
              </p>
            </Prose>
            <Prose>
              <p>
                <strong>Where it is weakest.</strong> It often grades mild
                disease as moderate, and advanced disease as moderate. It rarely
                misses disease altogether, but treat the exact grade as a rough
                guide.
              </p>
              <p>
                <strong>What the heat map is.</strong> A Grad-CAM overlay
                showing which regions most influenced the grade. It indicates
                where the model looked, not where damage is. A bright area is
                not a finding.
              </p>
              <p style={{ color: "#0B1F33" }}>
                Use this to decide whether to book a screening appointment
                sooner. Never use it to decide not to.
              </p>
            </Prose>
          </div>
        </section>

        <section style={{ ...card(28), display: "flex", flexDirection: "column", gap: 14 }}>
          <h2 style={h2Style}>How your next question is chosen</h2>
          <Prose>
            <p>
              The question bank lives in a graph database alongside a map of
              risk factors, conditions and things you can do about them. Each
              question carries an information value: how much that answer shifts
              the model's output, measured with SHAP when the model is
              retrained.
            </p>
            <p>
              The next question is scored as{" "}
              <strong>information value × need × a small random factor</strong>.
              Need is 1 for something you have never answered and at most 0.7
              for an answer that has gone stale, so an unanswered question always
              outranks a stale one. The random factor is ±15%: enough to vary the
              order between near-equal questions, never enough to put a trivial
              question ahead of an important one.
            </p>
            <p>
              Answers expire at different rates for good reason. What you ate
              yesterday is stale within a week; your family history never expires
              and is never re-asked.
            </p>
          </Prose>
        </section>

        <p style={{ margin: 0, maxWidth: 820, fontSize: 14, lineHeight: 1.6, color: "#8493A6" }}>
          GlucoSphere is a screening and self-tracking tool built on public
          research datasets. It is not a medical device, has not been clinically
          validated, and must not be used to diagnose, rule out, or decide
          treatment for any condition.
        </p>
      </Main>
    </AppFrame>
  );
}

function Head({
  title,
  badge,
  tone,
}: {
  title: string;
  badge: string;
  tone: "good" | "warn";
}) {
  const colors =
    tone === "good"
      ? { bg: "#E3F4F1", fg: "#0F766E" }
      : { bg: "#FDF0DF", fg: "#8A3F06" };
  return (
    <div
      style={{
        display: "flex",
        flexWrap: "wrap",
        alignItems: "center",
        justifyContent: "space-between",
        gap: 12,
      }}
    >
      <h2 style={h2Style}>{title}</h2>
      <span
        style={{
          padding: "3px 10px",
          borderRadius: 999,
          background: colors.bg,
          color: colors.fg,
          fontSize: 13,
          fontWeight: 600,
        }}
      >
        {badge}
      </span>
    </div>
  );
}

function Stats({ rows }: { rows: Array<[string, string]> }) {
  return (
    <dl
      style={{
        margin: 0,
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(130px, 1fr))",
        gap: 10,
      }}
    >
      {rows.map(([label, value]) => (
        <div
          key={label}
          style={{ padding: "10px 12px", borderRadius: 10, background: "#F5F7FA" }}
        >
          <dt style={{ fontSize: 13, color: INK_MUTED }}>{label}</dt>
          <dd style={{ margin: "2px 0 0", fontSize: 16, fontWeight: 700 }}>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

const proseStyle: CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: 12,
  fontSize: 15,
  lineHeight: 1.6,
  color: INK_MUTED,
};

function Prose({ children }: { children: ReactNode }) {
  return <div style={proseStyle}>{children}</div>;
}

function fmt(value: number | undefined | null): string {
  return value == null ? "—" : value.toFixed(3);
}
