"""Seed the whole stack: schema, question bank, knowledge graph, demo data.

Run with ``make seed`` or ``python -m app.seed``.

Demo patients are **sampled from real NHANES rows** rather than invented. That
matters for two reasons: the cohort queries return a realistic distribution on
day one, and nobody can mistake a hand-tuned demo for evidence that the model
works. Each demo patient's answers are their actual NHANES responses, so their
risk score is a real prediction about a real respondent.
"""

from __future__ import annotations

import argparse
import json
import logging
import random
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import ROOT, settings
from app.core.security import hash_password
from app.db.session import SessionLocal, engine
from app.graph.driver import graph
from app.graph.repositories import personalization
from app.ml.registry import registry
from app.models import (
    AnswerSource,
    Assessment,
    Base,
    ClinicianPatient,
    ForumPost,
    ForumTopic,
    NewsArticle,
    PatientProfile,
    ProfileAnswer,
    QuestionBank,
    QuizQuestion,
    Role,
    Tier,
    User,
)
from app.services import graph_sync
from app.services import questions as question_service
from app.services import risk as risk_service

logging.basicConfig(level=logging.INFO, format="%(levelname)-8s %(message)s")
for noisy in ("neo4j", "neo4j.io", "neo4j.pool"):
    logging.getLogger(noisy).setLevel(logging.WARNING)
logger = logging.getLogger("seed")

sys.path.insert(0, str(ROOT / "ml"))

DEMO_PASSWORD = "glucose123"


# --------------------------------------------------------------------------- #
# Accounts
# --------------------------------------------------------------------------- #


def _user(
    db: Session, email: str, first: str, last: str, role: Role
) -> tuple[User, bool]:
    existing = db.scalar(select(User).where(User.email == email))
    if existing is not None:
        return existing, False
    user = User(
        email=email, password_hash=hash_password(DEMO_PASSWORD),
        first_name=first, last_name=last, role=role,
    )
    db.add(user)
    db.flush()
    if role is Role.patient:
        db.add(PatientProfile(user_id=user.id))
    db.commit()
    db.refresh(user)
    return user, True


def seed_accounts(db: Session) -> dict[str, User]:
    accounts = {
        "patient": _user(db, "amira@example.com", "Amira", "Bennani", Role.patient),
        "clinician": _user(db, "dr.said@example.com", "Said", "Alaoui", Role.clinician),
        "admin": _user(db, "admin@example.com", "Admin", "User", Role.admin),
    }
    for label, (user, created) in accounts.items():
        logger.info("%s %s: %s", "created" if created else "found", label, user.email)
    return {label: user for label, (user, _) in accounts.items()}


# --------------------------------------------------------------------------- #
# Question bank
# --------------------------------------------------------------------------- #


def seed_questions(db: Session) -> int:
    """Generate the bank from the mapping and rank it by SHAP."""
    values = registry.information_values("lifestyle")
    count = question_service.sync_bank(db, values)
    logger.info("question bank: %d questions, %d SHAP values", count, len(values))

    if graph.available:
        question_service.push_bank_to_graph(db)
        updated = question_service.graph_questions.update_information_values(
            values, source=registry.version("lifestyle")
        )
        logger.info("pushed bank to graph (%s)", updated or "no rows")
    return count


# --------------------------------------------------------------------------- #
# Demo patients from real NHANES rows
# --------------------------------------------------------------------------- #


def seed_demo_patients(db: Session, count: int = 60) -> int:
    """Create demo patients whose answers are real NHANES responses."""
    import build_dataset
    import nhanes_mapping as nm

    try:
        frame = build_dataset.build("lifestyle", nm.MIN_AGE)
    except FileNotFoundError:
        logger.warning("NHANES CSVs not found; skipping demo patients")
        return 0

    bank = {
        question.code: question
        for question in db.scalars(select(QuestionBank)).all()
    }
    existing = db.scalar(
        select(func.count(User.id)).where(User.email.like("demo%@example.com"))
    ) or 0
    if existing >= count:
        logger.info("demo patients already present (%d)", existing)
        return 0

    sample = frame.sample(count, random_state=7).reset_index(drop=True)
    now = datetime.now(UTC)
    created = 0

    for index, row in sample.iterrows():
        email = f"demo{index + 1:03d}@example.com"
        if db.scalar(select(User.id).where(User.email == email)):
            continue

        user = User(
            email=email,
            password_hash=hash_password(DEMO_PASSWORD),
            first_name=f"Demo{index + 1:03d}",
            last_name="Patient",
            role=Role.patient,
        )
        db.add(user)
        db.flush()
        profile = PatientProfile(user_id=user.id)
        db.add(profile)
        db.flush()

        # Spread answers over the past weeks so the timeline has shape and the
        # staleness logic has something real to act on.
        answered = 0
        for feature, question in (
            (q.feature, q) for q in bank.values() if q.feature
        ):
            if feature not in sample.columns:
                continue
            value = row[feature]
            if value is None or (isinstance(value, float) and value != value):
                continue
            offset = timedelta(days=random.randint(0, 45))
            db.add(ProfileAnswer(
                profile_id=profile.id,
                question_code=question.code,
                feature=feature,
                value_raw=str(value),
                value_norm=float(value),
                source=AnswerSource.seed,
                answered_at=now - offset,
            ))
            answered += 1
        db.commit()

        # A real prediction about a real respondent.
        risk_service.run_assessment(db, profile, trigger="seed", explain=False)
        created += 1
        if created % 10 == 0:
            logger.info("  %d/%d demo patients", created, count)

    logger.info("demo patients: %d created (%d answers each, approx)",
                created, answered if created else 0)
    return created


def seed_primary_patient(db: Session, user: User) -> None:
    """Give the demo patient account a partly-filled profile and a trend.

    Deliberately partial: the point of the product is that answering the
    remaining questions moves the score, so the demo should start with that
    still to do.
    """
    profile = db.scalar(
        select(PatientProfile).where(PatientProfile.user_id == user.id)
    )
    if profile is None:
        profile = PatientProfile(user_id=user.id)
        db.add(profile)
        db.commit()
        db.refresh(profile)

    if db.scalar(
        select(func.count(ProfileAnswer.id)).where(
            ProfileAnswer.profile_id == profile.id
        )
    ):
        logger.info("primary patient already has answers")
        return

    answers = {
        "age": 52.0, "gender": 2.0, "ethnicity": 3.0,
        "bmi": 29.4, "waist_cm": 97.0,
        "has_hypertension": 1.0, "systolic_bp": 134.0, "diastolic_bp": 84.0,
        "family_diabetes": 1.0, "ever_smoked": 2.0,
        "sleep_trouble": 1.0,
        # Diet, activity and labs are intentionally left unanswered.
    }
    bank = {
        q.code: q for q in db.scalars(select(QuestionBank)).all()
    }
    now = datetime.now(UTC)
    for offset, (code, value) in enumerate(answers.items()):
        question = bank.get(code)
        if question is None:
            continue
        db.add(ProfileAnswer(
            profile_id=profile.id,
            question_code=code,
            feature=question.feature,
            value_raw=str(value),
            value_norm=value,
            source=AnswerSource.seed,
            # Oldest first, so the trend reads left to right.
            answered_at=now - timedelta(days=30 - offset * 3),
        ))
    profile.diabetes_type = "prediabetes"
    profile.monitoring = "meter"
    profile.treatment = "lifestyle"
    db.commit()

    # Replay as a sequence so the dashboard chart has a real history rather than
    # one point: each step is the score as it was after that answer.
    _replay_trend(db, profile)
    logger.info("primary patient seeded with %d answers and a trend", len(answers))


def _replay_trend(db: Session, profile: PatientProfile) -> None:
    """Build the timeline by scoring the profile as it looked at each step."""
    rows = db.scalars(
        select(ProfileAnswer)
        .where(ProfileAnswer.profile_id == profile.id)
        .order_by(ProfileAnswer.answered_at)
    ).all()

    accumulated: dict[str, float] = {}
    for row in rows:
        if row.feature and row.value_norm is not None:
            accumulated[row.feature] = row.value_norm
        result = risk_service.score_tier(accumulated, "lifestyle", explain=False)
        if result is None:
            continue
        db.add(Assessment(
            profile_id=profile.id,
            tier=Tier.lifestyle,
            probability=result["probability"],
            threshold=result["threshold"],
            label=result["label"],
            band=risk_service._band(result["band"]),
            drivers=[],
            missing_features=result["missing_features"],
            profile_completeness=0.0,
            model_version=result.get("model_version"),
            trigger=f"seed:{row.question_code}",
            created_at=row.answered_at,
        ))
        profile.risk_band = result["band"]
    db.commit()

    # Final scoring with attribution, so the "what is driving your risk" panel
    # has data on first load.
    risk_service.run_assessment(db, profile, trigger="seed")


def assign_patients(db: Session, clinician: User, limit: int = 12) -> int:
    patients = db.scalars(
        select(User).where(User.role == Role.patient).limit(limit)
    ).all()
    assigned = 0
    for patient in patients:
        exists = db.scalar(
            select(ClinicianPatient.id).where(
                ClinicianPatient.clinician_id == clinician.id,
                ClinicianPatient.patient_id == patient.id,
            )
        )
        if exists is None:
            db.add(ClinicianPatient(
                clinician_id=clinician.id, patient_id=patient.id
            ))
            assigned += 1
    db.commit()
    logger.info("assigned %d patients to %s", assigned, clinician.email)
    return assigned


# --------------------------------------------------------------------------- #
# Content
# --------------------------------------------------------------------------- #

ARTICLES = [
    {
        "slug": "nutrition-label-carbs",
        "title": "Reading a nutrition label when you count carbs",
        "category": "Nutrition",
        "summary": "The total carbohydrate figure is the one that matters, and "
                   "serving sizes rarely match what you actually pour.",
        "body": "Start with the serving size, because every other number on the "
                "panel is scaled to it. Then read total carbohydrate rather than "
                "'of which sugars': starch raises glucose too, and a label can "
                "show low sugars while still being mostly carbohydrate.\n\n"
                "Fibre is the useful counterweight. Foods with more fibre per "
                "gram of carbohydrate raise glucose more slowly, which is why "
                "wholegrain versions behave differently from white ones even at "
                "the same carbohydrate count.",
        "author": "GlucoSphere editorial team",
    },
    {
        "slug": "active-hot-weather",
        "title": "Staying active safely during hot weather",
        "category": "Daily life",
        "summary": "Heat changes how your body handles both fluid and glucose. "
                   "A few adjustments keep activity safe.",
        "body": "Heat increases blood flow to the skin, which can speed up how "
                "quickly injected insulin is absorbed. If you use insulin, "
                "expect readings to move faster than usual and check more "
                "often.\n\nShift activity to the cooler ends of the day, carry "
                "more water than feels necessary, and treat dizziness as a "
                "reason to stop rather than push through.",
        "author": "GlucoSphere editorial team",
    },
    {
        "slug": "eye-screening",
        "title": "Why diabetic eye screening matters",
        "category": "Complications",
        "summary": "Retinopathy causes no symptoms until it is advanced, which "
                   "is exactly why screening works.",
        "body": "The retina can accumulate significant vessel damage while "
                "vision stays normal. By the time sight changes, the treatable "
                "window has often narrowed.\n\nScreening is a photograph of the "
                "back of the eye, graded for early changes. Caught early, "
                "treatment is effective and vision is usually preserved.",
        "author": "GlucoSphere editorial team",
    },
    {
        "slug": "home-bp",
        "title": "Measuring your blood pressure at home",
        "category": "Daily life",
        "summary": "One reading tells you very little. A week of readings tells "
                   "you a lot.",
        "body": "Sit still for five minutes first, keep your arm supported at "
                "heart height, and take two readings a minute apart. Record both "
                "rather than the better one.\n\nWhat your clinician wants is the "
                "pattern across a week, at consistent times. A single high "
                "reading in a waiting room is the least informative measurement "
                "there is.",
        "author": "GlucoSphere editorial team",
    },
    {
        "slug": "fibre-targets",
        "title": "Hitting 30 g of fibre without supplements",
        "category": "Nutrition",
        "summary": "Pulses do more work than any powder, and they are cheaper.",
        "body": "A tin of chickpeas carries around 12 g of fibre. Adding one to "
                "a meal closes most of the gap between a typical intake and the "
                "30 g target.\n\nBuild up gradually and increase water at the "
                "same time, or the first week is uncomfortable enough that most "
                "people stop.",
        "author": "GlucoSphere editorial team",
    },
    {
        "slug": "sleep-and-glucose",
        "title": "How sleep affects your glucose",
        "category": "Research",
        "summary": "Short sleep measurably reduces insulin sensitivity, within "
                   "days rather than years.",
        "body": "Studies restricting healthy adults to four or five hours of "
                "sleep show reduced insulin sensitivity after less than a "
                "week.\n\nIf you snore heavily and wake unrefreshed, ask about "
                "sleep apnoea. It is common alongside raised body weight, it "
                "worsens glucose control, and it is treatable.",
        "author": "GlucoSphere editorial team",
    },
]

TOPICS = [
    {
        "title": "Breakfast ideas that keep you steady until noon",
        "category": "Food and recipes",
        "body": "I keep crashing around eleven. What does breakfast look like "
                "for people who stay level all morning?",
        "replies": [
            "Protein first made the biggest difference for me. Eggs or Greek "
            "yoghurt instead of toast and I stopped getting the mid-morning dip.",
            "Overnight oats with seeds and berries. Same carbohydrate as cereal "
            "but it behaves completely differently for me.",
            "Worth testing with your meter rather than trusting anyone's "
            "answer here, mine included. Breakfast seems to be the most "
            "individual meal of the day.",
        ],
    },
    {
        "title": "First week with a continuous monitor: tips?",
        "category": "Devices",
        "body": "Just started on a CGM and I am staring at it constantly. Does "
                "that settle down?",
        "replies": [
            "It settles. The first fortnight everyone watches every wiggle. "
            "Try to look at the daily pattern rather than each reading.",
            "Remember the trend arrow matters more than the number. A 140 "
            "heading down is a different situation from a 140 heading up.",
            "Do not chase the readings with corrections. That was my big early "
            "mistake and it made everything less stable.",
        ],
    },
    {
        "title": "Walking after meals: does ten minutes really do anything?",
        "category": "Activity",
        "body": "Keep seeing this advice. Seems too easy to matter.",
        "replies": [
            "It genuinely flattens my post-meal rise. Ten minutes after dinner "
            "is the single most reliable thing I do.",
            "Mine shows about a 30 point difference on the same meal with and "
            "without a walk.",
        ],
    },
    {
        "title": "How do you talk to family about food at gatherings?",
        "category": "Living well",
        "body": "Every family event turns into a negotiation about what is on my "
                "plate. How do you handle it without a scene?",
        "replies": [
            "I stopped explaining and started just saying 'this is what works "
            "for me, thank you though'. Repeating it calmly ends it faster than "
            "any explanation.",
            "Bringing one dish I know fits took most of the friction out of it.",
        ],
    },
    {
        "title": "Anyone else find their numbers worse when they are ill?",
        "category": "Living well",
        "body": "Had a cold last week and my readings were all over the place "
                "despite eating less than usual.",
        "replies": [
            "Completely normal. Illness raises glucose through stress hormones "
            "even if you are barely eating.",
            "This is worth asking your clinician about in advance so you have a "
            "plan ready rather than working it out mid-fever.",
        ],
    },
]

QUIZ = [
    {
        "prompt": "What does HbA1c measure?",
        "options": [
            "Your glucose right now",
            "Your average glucose over about two to three months",
            "How much insulin your pancreas makes",
            "The amount of sugar in your last meal",
        ],
        "correct_index": 1,
        "explanation": "HbA1c reflects how much glucose has attached to "
                       "haemoglobin, which turns over roughly every two to "
                       "three months. That is why it cannot be improved "
                       "overnight, and why one good week does not move it much.",
        "category": "Basics",
    },
    {
        "prompt": "Which of these slows how fast glucose enters your blood?",
        "options": [
            "Eating carbohydrate on its own",
            "Pairing carbohydrate with fibre or protein",
            "Drinking fruit juice with a meal",
            "Eating more quickly",
        ],
        "correct_index": 1,
        "explanation": "Fibre and protein both slow gastric emptying and "
                       "absorption, which blunts the peak after a meal without "
                       "changing what the meal contains.",
        "category": "Nutrition",
    },
    {
        "prompt": "Diabetic retinopathy usually causes symptoms...",
        "options": [
            "As soon as it begins",
            "Only once it is advanced",
            "Never at any stage",
            "Only in people with type 1 diabetes",
        ],
        "correct_index": 1,
        "explanation": "Early retinopathy is typically symptom-free, which is "
                       "the whole argument for screening: by the time vision "
                       "changes, the easily treatable window has often passed.",
        "category": "Complications",
    },
    {
        "prompt": "What is the usual target range for glucose between meals?",
        "options": [
            "20 to 50 mg/dL",
            "70 to 180 mg/dL",
            "200 to 300 mg/dL",
            "There is no useful range",
        ],
        "correct_index": 1,
        "explanation": "70 to 180 mg/dL is the common target band, though your "
                       "own clinician may set something different for you.",
        "category": "Basics",
    },
    {
        "prompt": "Losing roughly 5% of body weight, where weight is raised, "
                  "tends to...",
        "options": [
            "Make no measurable difference",
            "Measurably improve insulin sensitivity",
            "Only help people who use insulin",
            "Raise blood pressure",
        ],
        "correct_index": 1,
        "explanation": "Even modest weight loss improves insulin sensitivity and "
                       "blood pressure. It is one of the best-evidenced changes "
                       "available, which is also why it is worth not "
                       "overshooting into something unsustainable.",
        "category": "Lifestyle",
    },
    {
        "prompt": "Which reading pattern matters most when checking blood "
                  "pressure at home?",
        "options": [
            "The single lowest reading you get",
            "The pattern across a week at consistent times",
            "Whatever the machine shows first",
            "Only readings taken after exercise",
        ],
        "correct_index": 1,
        "explanation": "One reading is noise. The useful measurement is a "
                       "consistent series, which is what lets a clinician tell "
                       "a real trend from a stressful morning.",
        "category": "Daily life",
    },
]


SEED_MEDIA = Path(__file__).parent / "seed_media"
#: forum topic title -> seed photo
TOPIC_PHOTOS = {
    "Walking after meals: does ten minutes really do anything?": "topic-walk",
    "How do you talk to family about food at gatherings?": "topic-family",
    "Anyone else find their numbers worse when they are ill?": "topic-ill",
}


def seed_images(db: Session) -> int:
    """Attach the bundled CC0 photos to seeded articles and topics that lack one."""
    from app.services import media

    credits = json.loads((SEED_MEDIA / "credits.json").read_text(encoding="utf-8"))

    def stored(key: str) -> str | None:
        path = SEED_MEDIA / f"{key}.jpg"
        return media.save_bytes(path.read_bytes()) if path.exists() else None

    added = 0
    missing = select(NewsArticle).where(NewsArticle.image_name.is_(None))
    for article in db.scalars(missing):
        name = stored(article.slug)
        if name:
            c = credits[article.slug]
            article.image_name = name
            article.image_credit = (f"{c.get('title') or 'Photo'}"
                                    f"{' by ' + c['creator'] if c.get('creator') else ''}"
                                    f", {c['license']}, {c['source']}")
            added += 1
    for topic in db.scalars(select(ForumTopic).where(ForumTopic.image_name.is_(None))):
        key = TOPIC_PHOTOS.get(topic.title)
        name = stored(key) if key else None
        if name:
            topic.image_name = name
            added += 1
    db.commit()
    logger.info("images: %d attached", added)
    return added


def seed_content(db: Session, *, reference_only: bool = False) -> dict[str, int]:
    counts = {"news": 0, "topics": 0, "quiz": 0}
    now = datetime.now(UTC)

    for index, article in enumerate(ARTICLES):
        if db.scalar(select(NewsArticle.id).where(
            NewsArticle.slug == article["slug"]
        )):
            continue
        db.add(NewsArticle(
            **article,
            published_at=now - timedelta(days=index * 3),
            is_published=True,
        ))
        counts["news"] += 1

    author = None if reference_only else db.scalar(select(User).where(User.role == Role.patient))
    for index, topic_data in enumerate(TOPICS):
        if db.scalar(select(ForumTopic.id).where(
            ForumTopic.title == topic_data["title"]
        )):
            continue
        topic = ForumTopic(
            title=topic_data["title"],
            category=topic_data["category"],
            body=topic_data["body"],
            author_id=author.id if author else None,
            reply_count=len(topic_data["replies"]),
            last_activity_at=now - timedelta(hours=index * 7),
        )
        db.add(topic)
        db.flush()
        for body in topic_data["replies"]:
            db.add(ForumPost(
                topic_id=topic.id,
                author_id=author.id if author else None,
                body=body,
                like_count=random.randint(0, 9),
            ))
        counts["topics"] += 1

    for question in QUIZ:
        if db.scalar(select(QuizQuestion.id).where(
            QuizQuestion.prompt == question["prompt"]
        )):
            continue
        db.add(QuizQuestion(**question, is_active=True))
        counts["quiz"] += 1

    db.commit()
    logger.info("content: %d articles, %d topics, %d quiz questions",
                counts["news"], counts["topics"], counts["quiz"])
    return counts


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo-patients", type=int, default=160,
                        help="how many NHANES-derived demo patients to create")
    parser.add_argument("--create-tables", action="store_true",
                        help="create tables directly instead of using Alembic")
    parser.add_argument("--skip-graph", action="store_true")
    parser.add_argument("--reference-only", action="store_true",
                        help="seed content and knowledge without creating demo accounts")
    args = parser.parse_args()

    if settings.is_production and not args.reference_only:
        parser.error("production seeding requires --reference-only")

    if args.create_tables:
        Base.metadata.create_all(engine)
        logger.info("created tables")

    registry.load()

    if not args.skip_graph:
        graph.connect()
        if graph.available:
            graph.apply_schema()
            logger.info("applied graph schema")
        else:
            logger.warning(
                "graph unavailable: question bank and demo data will still be "
                "seeded, but personalisation will be empty"
            )

    with SessionLocal() as db:
        accounts = {} if args.reference_only else seed_accounts(db)
        seed_questions(db)

        # The question bank must exist in the graph before the knowledge seed
        # runs: its EVIDENCES rules MATCH on Feature nodes created by the bank.
        if graph.available and not args.skip_graph:
            applied = graph.apply_seeds()
            for name, (ok, bad) in applied.items():
                if bad:
                    if settings.neo4j_required:
                        raise RuntimeError(f"{name}: {bad} graph statements failed")
                    logger.error("%s: %d statements FAILED - the knowledge "
                                 "graph is incomplete", name, bad)
                else:
                    logger.info("%s: %d statements applied", name, ok)

        seed_content(db, reference_only=args.reference_only)
        seed_images(db)
        if args.reference_only:
            graph.close()
            logger.info("Reference seed complete")
            return
        seed_primary_patient(db, accounts["patient"])
        seed_demo_patients(db, args.demo_patients)
        assign_patients(db, accounts["clinician"])

    if graph.available and not args.skip_graph:
        # Project answers and risk factors before building similarity: cohorts
        # are computed from shared HAS_FACTOR edges, so without this every
        # patient looks unrelated to every other and the graph builds 0 edges.
        with SessionLocal() as db:
            totals = graph_sync.project_all(db)
        logger.info("projected to graph: %s", graph_sync.summarise(totals))

        edges = personalization.rebuild_similarity()
        logger.info("similarity graph: %d edges", edges)
        graph.close()

    logger.info("")
    logger.info("Seed complete. Sign in with:")
    logger.info("  patient    amira@example.com    / %s", DEMO_PASSWORD)
    logger.info("  clinician  dr.said@example.com  / %s", DEMO_PASSWORD)
    logger.info("  admin      admin@example.com    / %s", DEMO_PASSWORD)


if __name__ == "__main__":
    main()
