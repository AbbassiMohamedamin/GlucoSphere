import { useState, type ChangeEvent, type CSSProperties, type DragEvent } from "react";
import { Link } from "react-router-dom";

import {
  useAssessment,
  useNews,
  useReports,
  useSaveReport,
  useTopics,
  useUploadReportPdf,
} from "@/api/hooks";
import { PageStyle } from "@/components/template/PageStyle";
import { TopBar } from "@/components/template/TopBar";
import { BAND_TEXT } from "@/lib/plain";
import { MedicalReportCss } from "@/template/css";
import { MedicalReportView } from "@/template/MedicalReport.view";

const FIELDS = [
  "report_date", "doctor", "diabetes_type", "diagnosis_year", "hba1c", "fasting_glucose",
  "blood_pressure", "weight_kg", "medications", "notes",
  "total_cholesterol", "creatinine", "uric_acid",
] as const;
type Field = (typeof FIELDS)[number];
const NUMERIC: Field[] = ["diagnosis_year", "hba1c", "fasting_glucose", "weight_kg", "total_cholesterol", "creatinine", "uric_acid"];
const MAX_PDF = 12 * 1024 * 1024;

export default function MedicalReport() {
  const { data: reports } = useReports();
  const { data: assessment } = useAssessment();
  const { data: news } = useNews();
  const { data: topics } = useTopics();
  const save = useSaveReport();
  const uploadPdf = useUploadReportPdf();

  const [mode, setMode] = useState<"pdf" | "form">("form");
  const [form, setForm] = useState<Record<Field, string>>(
    () => Object.fromEntries(FIELDS.map((f) => [f, f === "diabetes_type" ? "Not diagnosed" : ""])) as Record<Field, string>,
  );
  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const set = Object.fromEntries(
    FIELDS.map((f) => [
      f,
      (e: ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => {
        setSaved(false);
        setForm((all) => ({ ...all, [f]: e.target.value }));
      },
    ]),
  );

  function takeFile(chosen: File | undefined) {
    if (!chosen) return;
    if (chosen.type !== "application/pdf" && !chosen.name.toLowerCase().endsWith(".pdf")) {
      setFile(null);
      setFileError("type");
      return;
    }
    if (chosen.size > MAX_PDF) {
      setFile(null);
      setFileError("size");
      return;
    }
    setFileError(null);
    setFile(chosen);
    uploadPdf.mutate(chosen, { onError: () => setFileError("upload") });
  }

  const latest = reports?.[0];
  const clinical = assessment?.clinical;
  const hasReport = Boolean(latest);

  const bpOk = !form.blood_pressure || /^\s*\d{2,3}\s*\/\s*\d{2,3}\s*$/.test(form.blood_pressure);

  const v = {
    header: <TopBar />,
    modes: (["pdf", "form"] as const).map((m) => {
      const on = mode === m;
      return {
        key: m,
        name: m === "pdf" ? "Upload a PDF" : "Fill in the form",
        on,
        pick: () => setMode(m),
        bg: on ? "#FFFFFF" : "transparent",
        fg: on ? "#0B1F33" : "#4B5B6E",
        sh: on ? "0 1px 3px rgba(11,31,51,0.12)" : "none",
      };
    }),
    pdfMode: mode === "pdf",
    formMode: mode === "form",
    dragOver: (e: DragEvent) => e.preventDefault(),
    drop: (e: DragEvent) => {
      e.preventDefault();
      takeFile(e.dataTransfer.files?.[0]);
    },
    pickFile: (e: ChangeEvent<HTMLInputElement>) => {
      takeFile(e.target.files?.[0]);
      e.target.value = "";
    },
    hasFile: Boolean(file),
    fileName: file?.name,
    fileMeta: file
      ? `${(file.size / 1024 / 1024).toFixed(1)} MB · ${uploadPdf.isPending ? "Uploading…" : uploadPdf.isError ? "Upload failed" : "Saved"}`
      : "",
    fileError: Boolean(fileError),
    removeFile: () => {
      setFile(null);
      setFileError(null);
    },
    f: form,
    set,
    moreLabs: <MoreLabs form={form} set={set} />,
    saveForm: (e: React.FormEvent) => {
      e.preventDefault();
      if (!bpOk) return;
      const body: Record<string, unknown> = {};
      for (const f of FIELDS) {
        const value = form[f].trim();
        if (!value) continue;
        body[f] = NUMERIC.includes(f) ? Number(value) : value;
      }
      save.mutate(body, { onSuccess: () => setSaved(true) });
    },
    saveError: !bpOk ? (
      <p role="alert" style={errorStyle}>Write blood pressure as two numbers, like 120/80.</p>
    ) : save.error ? (
      <p role="alert" style={errorStyle}>Not saved: {save.error.message}</p>
    ) : null,
    formSaved: saved,
    clinical: <ClinicalCard clinical={clinical ?? null} hint={assessment?.clinical_unlock_hint} />,
    status: hasReport
      ? {
          dot: "#0F766E",
          label: `Report on file${latest!.report_date ? ` from ${new Date(latest!.report_date).toLocaleDateString()}` : ""}`,
          detail: latest!.hba1c != null ? `HbA1c ${latest!.hba1c}% is used for your clinical score.` : "Add an HbA1c value to unlock your clinical score.",
        }
      : { dot: "#8493A6", label: "No report yet", detail: "Upload a PDF or fill in the form." },
    noReport: !hasReport,
    hasReport,
    sug: {
      article: news?.[0]?.title ?? "Browse the latest news",
      articleHref: news?.[0] ? `/news/${news[0].slug}` : "/news",
      topic: topics?.[0]?.title ?? "Join the community",
      topicHref: topics?.[0] ? `/forums/${topics[0].id}` : "/forums",
    },
  };

  return (
    <>
      <PageStyle css={MedicalReportCss} />
      <MedicalReportView v={v} />
    </>
  );
}

function MoreLabs({ form, set }: { form: Record<Field, string>; set: Record<string, (e: ChangeEvent<HTMLInputElement>) => void> }) {
  const labs: Array<[Field, string, string]> = [
    ["total_cholesterol", "Total cholesterol", "mg/dL"],
    ["creatinine", "Creatinine", "mg/dL"],
    ["uric_acid", "Uric acid", "mg/dL"],
  ];
  return (
    <details style={{ gridColumn: "1 / -1", fontSize: 14 }}>
      <summary style={{ cursor: "pointer", minHeight: 40, fontWeight: 600, color: "#1657C4" }}>More lab results (optional)</summary>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 14, marginTop: 10 }}>
        {labs.map(([key, label, unit]) => (
          <label key={key} style={{ display: "flex", flexDirection: "column", gap: 8, fontWeight: 600 }}>
            {label} ({unit})
            <input type="number" step="0.01" inputMode="decimal" value={form[key]} onChange={set[key]} style={inputStyle} />
          </label>
        ))}
      </div>
    </details>
  );
}

function ClinicalCard({ clinical, hint }: { clinical: { probability: number; band: string } | null; hint?: string }) {
  const band = clinical ? BAND_TEXT[clinical.band] : null;
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8, padding: 20, borderRadius: 14, background: "#FFFFFF", border: "1px solid #DCE3EC", boxShadow: "0 1px 2px rgba(11,31,51,0.05)" }}>
      <h2 style={{ margin: 0, fontSize: 18, letterSpacing: "-0.01em" }}>Your clinical score</h2>
      {clinical && band ? (
        <>
          <span style={{ fontSize: 32, fontWeight: 800 }}>{Math.round(clinical.probability * 100)}%</span>
          <span style={{ alignSelf: "flex-start", padding: "3px 10px", borderRadius: 999, background: band.bg, color: band.fg, fontSize: 13, fontWeight: 700 }}>{band.label}</span>
          <p style={{ margin: 0, fontSize: 14, color: "#4B5B6E", lineHeight: 1.5 }}>
            Uses your lab results, including HbA1c. Because HbA1c is also how diabetes is diagnosed, this score mostly
            confirms what the lab already shows. <Link to="/about">Learn more</Link>
          </p>
        </>
      ) : (
        <p style={{ margin: 0, fontSize: 14, color: "#4B5B6E", lineHeight: 1.5 }}>
          {hint || "Save a report with an HbA1c value to unlock this score."}
        </p>
      )}
    </div>
  );
}

const errorStyle: CSSProperties = {
  margin: 0, padding: "12px 14px", borderRadius: 10, background: "#FCEBED", color: "#8E1626", fontSize: 14,
};
const inputStyle: CSSProperties = {
  minHeight: 46, padding: "0 12px", borderRadius: 10, border: "1px solid #8493A6", font: "inherit", fontSize: 16, fontWeight: 400,
};
