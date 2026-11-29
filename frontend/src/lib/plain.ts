/** Plain-language names for model features and grades, for patient-facing text. */

export const FEATURE_NAMES: Record<string, string> = {
  age: "Your age",
  gender: "Sex",
  ethnicity: "Background",
  family_diabetes: "Family history",
  bmi: "Body mass index",
  waist_cm: "Waist size",
  waist_bmi_ratio: "Waist compared with weight",
  bmi_x_age: "Weight and age together",
  bp_x_age: "Blood pressure and age together",
  has_hypertension: "High blood pressure",
  systolic_bp: "Blood pressure (upper)",
  diastolic_bp: "Blood pressure (lower)",
  calories: "Calories eaten",
  sugar_g: "Sugar eaten",
  sugar_per_cal: "Share of calories from sugar",
  fiber_g: "Fibre eaten",
  vigorous_work: "Active work",
  vigorous_recreation: "Exercise",
  sleep_trouble: "Sleep problems",
  ever_smoked: "Smoking",
  weight_perception: "How you see your weight",
  heart_failure: "Heart failure",
  coronary_disease: "Heart disease",
  poverty_ratio: "Household income",
  hba1c: "HbA1c",
  hba1c_category: "HbA1c range",
  bmi_category: "Weight range",
  age_group: "Age group",
  bp_category: "Blood pressure range",
  total_cholesterol: "Cholesterol",
  creatinine: "Kidney test",
  uric_acid: "Uric acid",
};

export const featureName = (key: string) =>
  FEATURE_NAMES[key] ?? key.replace(/_/g, " ");

export const BAND_TEXT: Record<string, { label: string; say: string; bg: string; fg: string }> = {
  low: {
    label: "Low",
    say: "Keep up your current habits and check again from time to time.",
    bg: "#E3F4F1",
    fg: "#0F766E",
  },
  moderate: {
    label: "Moderate",
    say: "A few changes could bring this down. See what affects it most below.",
    bg: "#FDF0DF",
    fg: "#8A3F06",
  },
  high: {
    label: "High",
    say: "Worth a check-up with your doctor. This is a screening score, not a diagnosis.",
    bg: "#FCEBED",
    fg: "#8E1626",
  },
};

export const GRADE_NAMES: Record<string, string> = {
  No_DR: "No diabetic eye disease seen",
  Mild: "Mild diabetic eye disease",
  Moderate: "Moderate diabetic eye disease",
  Severe: "Severe diabetic eye disease",
  Proliferate_DR: "Advanced (proliferative) diabetic eye disease",
};

export function initials(name: string | null | undefined): string {
  return (name ?? "?")
    .split(/\s+/)
    .map((part) => part[0] ?? "")
    .join("")
    .slice(0, 2)
    .toUpperCase();
}

/** Stable pastel avatar colours, from the template's forum palette. */
const AVATARS = [
  { tint: "#E8F0FC", ink: "#1657C4" },
  { tint: "#FCEBED", ink: "#8E1626" },
  { tint: "#0B1F33", ink: "#FFFFFF" },
  { tint: "#E3F4F1", ink: "#0F766E" },
  { tint: "#1657C4", ink: "#FFFFFF" },
];

export function avatarFor(name: string | null | undefined) {
  let hash = 0;
  for (const ch of name ?? "") hash = (hash * 31 + ch.charCodeAt(0)) | 0;
  return AVATARS[Math.abs(hash) % AVATARS.length];
}

export function ago(iso: string | null | undefined): string {
  if (!iso) return "";
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (minutes < 1) return "Just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  if (days === 1) return "Yesterday";
  if (days < 7) return `${days} days ago`;
  return new Date(iso).toLocaleDateString();
}
