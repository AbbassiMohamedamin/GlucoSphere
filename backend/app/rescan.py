"""Re-grade stored eye images with the current preprocessing.

    python -m app.rescan
"""

from __future__ import annotations

from sqlalchemy import select

from app.config import settings
from app.db.session import SessionLocal
from app.graph.driver import graph
from app.graph.repositories import projection
from app.ml.dr_model import retinopathy
from app.models import DRClass, DRScan
from app.services import storage


def main() -> None:
    retinopathy.load()
    graph.connect()
    with SessionLocal() as db:
        for scan in db.scalars(select(DRScan)).all():
            path = storage.absolute(scan.image_path)
            if not path.exists():
                print(f"{scan.id}: image missing, left as is")
                continue
            before = scan.predicted_class.value
            result = retinopathy.predict_sync(path)
            scan.predicted_class = DRClass(result["predicted_class"])
            for key in ("severity", "confidence", "probabilities", "expected_severity",
                        "tta_used"):
                setattr(scan, key, result[key])
            overlay = settings.scans_dir / f"{scan.id.hex}_cam.png"
            retinopathy._gradcam_sync(path, overlay, scan.severity)
            scan.gradcam_path = storage.relative(overlay)
            graph.write("MATCH (s:Scan {id: $id})-[r:INDICATES]->() DELETE r",
                        id=str(scan.id))
            projection.record_scan(str(scan.profile_id), {
                "id": str(scan.id), "dr_class": scan.predicted_class.value,
                "severity": scan.severity, "confidence": scan.confidence,
                "created_at": scan.created_at.isoformat(),
            })
            print(f"{scan.id}: {before} -> {scan.predicted_class.value} "
                  f"({scan.confidence:.2f})")
        db.commit()
    graph.close()


if __name__ == "__main__":
    main()
