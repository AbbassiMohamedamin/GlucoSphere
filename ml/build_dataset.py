"""Build a modelling frame from the raw NHANES CSVs.

The lifestyle tier deliberately excludes every ``labs.csv`` column: its whole
purpose is to produce a score from what a user can actually tell us, so that
answering profile questions moves the number. See docs/MODELS.md.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import nhanes_mapping as nm
import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "nhanes"
#: labs are the one source the lifestyle tier may never read
LAB_SOURCES = {"labs", "medications"}


def _read(source: str, codes: list[str]) -> pd.DataFrame:
    path = DATA_DIR / f"{source}.csv"
    if not path.exists():
        raise FileNotFoundError(
            f"{path} is missing. See README.md for where to obtain the NHANES CSVs."
        )
    wanted = {"SEQN", *codes}
    try:
        frame = pd.read_csv(path, usecols=lambda c: c in wanted, low_memory=False)
    except UnicodeDecodeError:
        # Some NHANES exports carry Latin-1 bytes in free-text drug names.
        frame = pd.read_csv(
            path, usecols=lambda c: c in wanted, low_memory=False,
            encoding="latin-1",
        )
    absent = wanted - set(frame.columns) - {"SEQN"}
    if absent:
        raise KeyError(f"{path.name} is missing expected columns: {sorted(absent)}")
    return frame


def build(tier: nm.Tier = "lifestyle", min_age: int | None = None) -> pd.DataFrame:
    """Return a frame of feature columns plus ``target``, one row per respondent."""
    sources = nm.source_columns(tier)
    if tier == "lifestyle":
        leaked = LAB_SOURCES & sources.keys()
        if leaked:
            raise AssertionError(
                f"lifestyle tier must not read {sorted(leaked)} - check the mapping"
            )

    # medications.csv holds many rows per respondent, so merging it would
    # duplicate rows. Its only feature is on_diabetes_med, which is dead in both
    # fitted pickles (the encoder only ever saw 0.0), so we never read the file.
    sources.pop("medications", None)

    # demographic is the spine: every respondent appears exactly once
    frame = _read("demographic", sources.pop("demographic"))
    for source, codes in sources.items():
        # inner join on the questionnaire (it carries the target), left elsewhere
        how = "inner" if source == nm.TARGET_SOURCE else "left"
        frame = frame.merge(_read(source, codes), on="SEQN", how=how)

    frame = frame.rename(columns=nm.rename_map(tier))
    frame = frame.rename(columns={nm.TARGET_CODE: "diabetes_raw"})

    # Target: definite yes/no only. 3 = borderline and 7/9 = refused/unknown go,
    # which is why the label means "told by a doctor", not "hyperglycaemic".
    frame = frame[frame["diabetes_raw"].isin(nm.TARGET_KEEP)].copy()
    frame[nm.TARGET_NAME] = (
        frame["diabetes_raw"] == nm.TARGET_POSITIVE
    ).astype(int)
    frame = frame.drop(columns=["diabetes_raw"])

    if min_age is not None:
        # The questionnaire items are age-gated; including minors would inject
        # ~30% structural missingness into exactly the features we rely on.
        frame = frame[frame["age"] >= min_age].copy()

    frame = nm.clean_missing_codes(frame)
    frame = nm.add_engineered(frame, tier)
    frame = nm.coerce_dtypes(frame, tier)

    num, cat = nm.numeric_features(tier), nm.categorical_features(tier)
    if "on_diabetes_med" in cat:
        # Dead feature, and we never read medications.csv: pin it to the only
        # value the fitted encoder has ever seen.
        frame["on_diabetes_med"] = 0.0
    return frame[["SEQN", *num, *cat, nm.TARGET_NAME]]


def summarise(frame: pd.DataFrame) -> str:
    target = frame[nm.TARGET_NAME]
    missing = (
        frame.drop(columns=["SEQN", nm.TARGET_NAME])
        .isna().mean().mul(100).round(1).sort_values(ascending=False)
    )
    worst = ", ".join(f"{k} {v}%" for k, v in missing.head(5).items())
    return (
        f"rows={len(frame)}  positives={int(target.sum())} "
        f"({target.mean():.1%})  cols={frame.shape[1] - 2}\n"
        f"highest missingness: {worst}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tier", choices=["lifestyle", "clinical"],
                        default="lifestyle")
    parser.add_argument("--min-age", type=int, default=nm.MIN_AGE)
    parser.add_argument("--out", type=Path, default=None,
                        help="optional parquet/csv path to write")
    args = parser.parse_args()

    frame = build(args.tier, args.min_age)
    print(f"[{args.tier}] {summarise(frame)}")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        if args.out.suffix == ".parquet":
            frame.to_parquet(args.out, index=False)
        else:
            frame.to_csv(args.out, index=False)
        print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
