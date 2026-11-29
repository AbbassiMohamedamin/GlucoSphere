// Intervention graph: what a patient can actually do about a modifiable factor.
//
// Every MITIGATED_BY edge carries:
//   expected_effect  0-1, how much acting on this plausibly moves the factor
//   evidence_level   A strong trial/guideline, B consistent observational, C consensus
//
// The recommendation query ranks by the patient's own SHAP attribution x
// expected_effect x an effort discount, so these two properties decide ordering.
// Only modifiable factors appear here by construction - see knowledge.cypher.
//
// General health information for a screening tool. Not a care plan, and not a
// substitute for advice from the patient's own clinician.

UNWIND [
  {code: 'walk_30min',          name: 'Walk briskly for 30 minutes a day',
   category: 'activity',  effort: 'low',
   description: 'Moderate activity on most days helps muscles take up glucose. It can be split into shorter walks.'},
  {code: 'strength_twice',      name: 'Add two short strength sessions a week',
   category: 'activity',  effort: 'medium',
   description: 'Building muscle increases the tissue available to store glucose.'},
  {code: 'break_up_sitting',    name: 'Break up long periods of sitting',
   category: 'activity',  effort: 'low',
   description: 'Standing or walking for a few minutes every half hour improves glucose handling after meals.'},
  {code: 'swap_sugary_drinks',  name: 'Swap sugary drinks for water or unsweetened drinks',
   category: 'diet',      effort: 'low',
   description: 'Sugary drinks raise glucose quickly and add energy without making you feel full.'},
  {code: 'raise_fibre',         name: 'Aim for 30 g of fibre a day',
   category: 'diet',      effort: 'medium',
   description: 'Wholegrains, pulses, vegetables and fruit slow how fast glucose enters the blood.'},
  {code: 'pair_carbs',          name: 'Pair carbohydrates with protein or fibre',
   category: 'diet',      effort: 'low',
   description: 'Eating carbohydrate alongside protein or fibre blunts the rise in glucose afterwards.'},
  {code: 'portion_plate',       name: 'Use the half-plate vegetable rule',
   category: 'diet',      effort: 'low',
   description: 'Filling half the plate with vegetables lowers the energy density of a meal without counting anything.'},
  {code: 'weight_5pct',         name: 'Work towards losing 5% of your body weight',
   category: 'diet',      effort: 'high',
   description: 'Losing even 5% measurably improves insulin sensitivity and blood pressure.'},
  {code: 'sleep_routine',       name: 'Keep a consistent sleep schedule',
   category: 'sleep',     effort: 'medium',
   description: 'Regular, sufficient sleep restores insulin sensitivity.'},
  {code: 'sleep_apnoea_check',  name: 'Ask about a sleep apnoea assessment',
   category: 'clinical',  effort: 'medium',
   description: 'Untreated sleep apnoea is common with raised body weight and worsens glucose control.'},
  {code: 'quit_smoking',        name: 'Get support to stop smoking',
   category: 'smoking',   effort: 'high',
   description: 'Stopping improves insulin sensitivity and cuts vascular complication risk. Structured support roughly doubles success rates.'},
  {code: 'bp_monitor',          name: 'Check your blood pressure regularly',
   category: 'screening', effort: 'low',
   description: 'Knowing your usual readings is what makes raised blood pressure treatable early.'},
  {code: 'bp_review',           name: 'Book a blood pressure review',
   category: 'clinical',  effort: 'medium',
   description: 'Persistently raised readings usually need a clinical plan, not only lifestyle change.'},
  {code: 'reduce_salt',         name: 'Cut back on salt',
   category: 'diet',      effort: 'low',
   description: 'Less salt lowers blood pressure, most of which comes from processed food rather than the salt cellar.'},
  {code: 'hba1c_test',          name: 'Ask for an HbA1c blood test',
   category: 'screening', effort: 'low',
   description: 'HbA1c shows your average glucose over two to three months. It is also what unlocks the clinical risk score here.'},
  {code: 'eye_screening',       name: 'Book diabetic eye screening',
   category: 'screening', effort: 'low',
   description: 'Retinopathy is treatable when caught early and causes no symptoms until it is advanced.'},
  {code: 'foot_check',          name: 'Check your feet daily',
   category: 'screening', effort: 'low',
   description: 'Daily checks catch the small injuries that nerve damage would otherwise hide.'},
  {code: 'lipid_panel',         name: 'Ask for a cholesterol check',
   category: 'screening', effort: 'low',
   description: 'A lipid panel completes the vascular risk picture alongside glucose and blood pressure.'},
  {code: 'kidney_check',        name: 'Ask for a kidney function check',
   category: 'screening', effort: 'low',
   description: 'A urine albumin test detects kidney involvement early, while it is still reversible.'}
] AS row
MERGE (i:Intervention {code: row.code})
SET i.name = row.name,
    i.category = row.category,
    i.effort = row.effort,
    i.description = row.description,
    i.evidence_level = 'B'
;

// --- risk factor -> intervention ------------------------------------------- //

UNWIND [
  {rf: 'obesity',             i: 'weight_5pct',        effect: 0.9, evidence: 'A'},
  {rf: 'obesity',             i: 'walk_30min',         effect: 0.6, evidence: 'A'},
  {rf: 'obesity',             i: 'portion_plate',      effect: 0.5, evidence: 'B'},
  {rf: 'obesity',             i: 'swap_sugary_drinks', effect: 0.5, evidence: 'B'},

  {rf: 'central_adiposity',   i: 'walk_30min',         effect: 0.7, evidence: 'A'},
  {rf: 'central_adiposity',   i: 'strength_twice',     effect: 0.6, evidence: 'B'},
  {rf: 'central_adiposity',   i: 'weight_5pct',        effect: 0.8, evidence: 'A'},

  {rf: 'physical_inactivity', i: 'walk_30min',         effect: 0.9, evidence: 'A'},
  {rf: 'physical_inactivity', i: 'break_up_sitting',   effect: 0.6, evidence: 'B'},
  {rf: 'physical_inactivity', i: 'strength_twice',     effect: 0.7, evidence: 'A'},

  {rf: 'high_sugar_diet',     i: 'swap_sugary_drinks', effect: 0.9, evidence: 'A'},
  {rf: 'high_sugar_diet',     i: 'pair_carbs',         effect: 0.5, evidence: 'B'},
  {rf: 'high_sugar_diet',     i: 'portion_plate',      effect: 0.4, evidence: 'C'},

  {rf: 'low_fibre_diet',      i: 'raise_fibre',        effect: 0.9, evidence: 'A'},
  {rf: 'low_fibre_diet',      i: 'pair_carbs',         effect: 0.6, evidence: 'B'},
  {rf: 'low_fibre_diet',      i: 'portion_plate',      effect: 0.5, evidence: 'B'},

  {rf: 'hypertension',        i: 'bp_monitor',         effect: 0.5, evidence: 'A'},
  {rf: 'hypertension',        i: 'bp_review',          effect: 0.8, evidence: 'A'},
  {rf: 'hypertension',        i: 'reduce_salt',        effect: 0.6, evidence: 'A'},
  {rf: 'hypertension',        i: 'walk_30min',         effect: 0.5, evidence: 'A'},

  {rf: 'hyperglycaemia',      i: 'hba1c_test',         effect: 0.6, evidence: 'A'},
  {rf: 'hyperglycaemia',      i: 'eye_screening',      effect: 0.7, evidence: 'A'},
  {rf: 'hyperglycaemia',      i: 'foot_check',         effect: 0.5, evidence: 'A'},
  {rf: 'hyperglycaemia',      i: 'kidney_check',       effect: 0.5, evidence: 'A'},
  {rf: 'hyperglycaemia',      i: 'pair_carbs',         effect: 0.5, evidence: 'B'},

  {rf: 'poor_sleep',          i: 'sleep_routine',      effect: 0.7, evidence: 'B'},
  {rf: 'poor_sleep',          i: 'sleep_apnoea_check', effect: 0.6, evidence: 'B'},

  {rf: 'smoking',             i: 'quit_smoking',       effect: 1.0, evidence: 'A'},

  {rf: 'dyslipidaemia',       i: 'lipid_panel',        effect: 0.6, evidence: 'A'},
  {rf: 'dyslipidaemia',       i: 'raise_fibre',        effect: 0.5, evidence: 'B'},
  {rf: 'dyslipidaemia',       i: 'walk_30min',         effect: 0.4, evidence: 'B'}
] AS row
MATCH (rf:RiskFactor {code: row.rf}), (i:Intervention {code: row.i})
MERGE (rf)-[m:MITIGATED_BY]->(i)
SET m.expected_effect = row.effect, m.evidence_level = row.evidence
;

// --- explanatory content --------------------------------------------------- //
// Content nodes for interventions that have a matching article. The seeder links
// real news articles here too; these placeholders keep the path complete so the
// UI always has something to link to.

UNWIND [
  {id: 'tip-fibre',    kind: 'tip', title: 'Reading a nutrition label when you count carbs', slug: 'nutrition-label-carbs',
   interventions: ['raise_fibre', 'pair_carbs']},
  {id: 'tip-activity', kind: 'tip', title: 'Staying active safely during hot weather', slug: 'active-hot-weather',
   interventions: ['walk_30min', 'break_up_sitting']},
  {id: 'tip-eyes',     kind: 'tip', title: 'Why diabetic eye screening matters', slug: 'eye-screening',
   interventions: ['eye_screening']},
  {id: 'tip-bp',       kind: 'tip', title: 'Measuring your blood pressure at home', slug: 'home-bp',
   interventions: ['bp_monitor', 'reduce_salt']}
] AS row
MERGE (c:Content {id: row.id})
SET c.kind = row.kind, c.title = row.title, c.slug = row.slug
WITH c, row
UNWIND row.interventions AS code
MATCH (i:Intervention {code: code})
MERGE (i)-[:EXPLAINED_BY]->(c)
;
