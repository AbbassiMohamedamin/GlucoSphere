// GlucoSphere graph schema: constraints and indexes.
// Idempotent - safe to run on every startup.
//
// One graph covers four concerns, deliberately interlocked rather than kept as
// four disconnected subgraphs. The spine is:
//
//   Patient -> Answer -> Question -> Feature -> RiskFactor -> {Condition, Intervention}
//
// which is what makes the parts work together: the same Feature node a question
// fills is the node a model attributes risk to, the node that evidences a risk
// factor, and therefore the node a recommendation path starts from.
//
// Answer, Assessment and Scan all additionally carry the :Event label, so one
// MATCH (p)-[:RECORDED]->(e:Event) returns a patient's whole history in order
// whatever its kind.

// --- identity -------------------------------------------------------------- //

CREATE CONSTRAINT patient_id IF NOT EXISTS
FOR (n:Patient) REQUIRE n.id IS UNIQUE;

CREATE CONSTRAINT question_code IF NOT EXISTS
FOR (n:Question) REQUIRE n.code IS UNIQUE;

CREATE CONSTRAINT feature_name IF NOT EXISTS
FOR (n:Feature) REQUIRE n.name IS UNIQUE;

CREATE CONSTRAINT answer_id IF NOT EXISTS
FOR (n:Answer) REQUIRE n.id IS UNIQUE;

CREATE CONSTRAINT assessment_id IF NOT EXISTS
FOR (n:Assessment) REQUIRE n.id IS UNIQUE;

CREATE CONSTRAINT scan_id IF NOT EXISTS
FOR (n:Scan) REQUIRE n.id IS UNIQUE;

// --- knowledge graph ------------------------------------------------------- //

CREATE CONSTRAINT riskfactor_code IF NOT EXISTS
FOR (n:RiskFactor) REQUIRE n.code IS UNIQUE;

CREATE CONSTRAINT condition_code IF NOT EXISTS
FOR (n:Condition) REQUIRE n.code IS UNIQUE;

CREATE CONSTRAINT complication_code IF NOT EXISTS
FOR (n:Complication) REQUIRE n.code IS UNIQUE;

CREATE CONSTRAINT symptom_code IF NOT EXISTS
FOR (n:Symptom) REQUIRE n.code IS UNIQUE;

CREATE CONSTRAINT medication_code IF NOT EXISTS
FOR (n:Medication) REQUIRE n.code IS UNIQUE;

CREATE CONSTRAINT intervention_code IF NOT EXISTS
FOR (n:Intervention) REQUIRE n.code IS UNIQUE;

CREATE CONSTRAINT content_id IF NOT EXISTS
FOR (n:Content) REQUIRE n.id IS UNIQUE;

// --- traversal indexes ----------------------------------------------------- //

// The question selector filters on these two before it scores anything.
CREATE INDEX question_active IF NOT EXISTS
FOR (n:Question) ON (n.is_active, n.tier);

CREATE INDEX question_value IF NOT EXISTS
FOR (n:Question) ON (n.information_value);

CREATE INDEX event_created IF NOT EXISTS
FOR (n:Event) ON (n.created_at);

CREATE INDEX answer_time IF NOT EXISTS
FOR (n:Answer) ON (n.answered_at);

CREATE INDEX assessment_tier_time IF NOT EXISTS
FOR (n:Assessment) ON (n.tier, n.created_at);

// Cohort building buckets on these before computing any similarity.
CREATE INDEX patient_bucket IF NOT EXISTS
FOR (n:Patient) ON (n.age_group, n.gender);

CREATE INDEX patient_band IF NOT EXISTS
FOR (n:Patient) ON (n.risk_band);

CREATE INDEX riskfactor_modifiable IF NOT EXISTS
FOR (n:RiskFactor) ON (n.modifiable);
