"""Metrics Service calculating live telemetry, category distribution, and evaluation benchmarks."""

import json
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.config import settings
from app.models.prompt_record import PromptRecord
from app.models.model_metadata import ModelMetadata
from app.ml.evaluate import evaluate_pipeline


class MetricsService:
    """Aggregates security metrics and telemetry for administrative reporting."""

    def get_summary(self, db: Session) -> Dict[str, Any]:
        """Compile executive firewall summary metrics."""
        total = db.query(func.count(PromptRecord.id)).scalar() or 0
        allowed = db.query(func.count(PromptRecord.id)).filter(PromptRecord.decision == "ALLOW").scalar() or 0
        blocked = db.query(func.count(PromptRecord.id)).filter(PromptRecord.decision == "BLOCK").scalar() or 0
        review = db.query(func.count(PromptRecord.id)).filter(PromptRecord.decision == "REVIEW").scalar() or 0
        avg_lat = db.query(func.avg(PromptRecord.processing_time_ms)).scalar() or 0.0

        rule_detected = (
            db.query(func.count(PromptRecord.id))
            .filter(PromptRecord.detected_by.in_(["RULE_ENGINE", "BOTH"]))
            .scalar()
            or 0
        )
        ml_detected = (
            db.query(func.count(PromptRecord.id))
            .filter(PromptRecord.detected_by.in_(["ML_CLASSIFIER", "BOTH"]))
            .scalar()
            or 0
        )

        attack_rate = round((blocked / total) * 100, 2) if total > 0 else 0.0
        rule_rate = round((rule_detected / total) * 100, 2) if total > 0 else 0.0
        ml_rate = round((ml_detected / total) * 100, 2) if total > 0 else 0.0

        # Read latest ML evaluation metrics from metadata or report
        meta = (
            db.query(ModelMetadata)
            .filter(ModelMetadata.active == True)
            .order_by(ModelMetadata.id.desc())
            .first()
        )

        acc = meta.accuracy if meta else None
        prec = meta.precision if meta else None
        rec = meta.recall if meta else None
        f1 = meta.f1_score if meta else None
        fpr = None
        fnr = None

        # Check for cached evaluation report
        eval_report_file = settings.REPORTS_DIR / "evaluation_report.json"
        if eval_report_file.exists():
            try:
                with open(eval_report_file, "r", encoding="utf-8") as f:
                    eval_data = json.load(f)
                    comb = eval_data.get("combined", {})
                    if not acc:
                        acc = comb.get("accuracy")
                    if not prec:
                        prec = comb.get("precision")
                    if not rec:
                        rec = comb.get("recall")
                    if not f1:
                        f1 = comb.get("f1")
                    fpr = comb.get("false_positive_rate")
                    fnr = comb.get("false_negative_rate")
            except Exception:
                pass

        return {
            "total_requests": total,
            "allowed_requests": allowed,
            "blocked_requests": blocked,
            "review_requests": review,
            "attack_rate": attack_rate,
            "average_latency_ms": round(float(avg_lat), 2),
            "rule_detection_rate": rule_rate,
            "ml_detection_rate": ml_rate,
            "false_positive_rate": fpr,
            "false_negative_rate": fnr,
            "model_accuracy": acc,
            "model_precision": prec,
            "model_recall": rec,
            "model_f1": f1,
        }

    def get_timeline(self, db: Session, hours: int = 24) -> List[Dict[str, Any]]:
        """Generate exactly `hours` UTC hour-floor buckets ending with the current hour.

        Buckets are keyed internally by full UTC hour-floor datetimes and emitted
        oldest to newest. When the window crosses UTC midnight, labels use
        ``"%d %H:00"`` so every label in the response stays unambiguous.
        """
        now = datetime.now(timezone.utc)
        current_hour = now.replace(minute=0, second=0, microsecond=0)
        bucket_dts = [current_hour - timedelta(hours=i) for i in range(hours - 1, -1, -1)]
        if not bucket_dts:
            return []

        first_bucket = bucket_dts[0]
        spans_multiple_dates = bucket_dts[0].date() != bucket_dts[-1].date()
        label_fmt = "%d %H:00" if spans_multiple_dates else "%H:00"

        rows = (
            db.query(
                PromptRecord.created_at,
                PromptRecord.decision,
                PromptRecord.processing_time_ms,
            )
            .filter(PromptRecord.created_at >= first_bucket)
            .order_by(PromptRecord.created_at.asc())
            .all()
        )

        buckets: Dict[datetime, Dict[str, Any]] = {}
        for bucket_dt in bucket_dts:
            buckets[bucket_dt] = {
                "timestamp": bucket_dt.strftime(label_fmt),
                "total": 0,
                "allowed": 0,
                "blocked": 0,
                "review": 0,
                "latencies": [],
            }

        for created_at, decision, processing_time_ms in rows:
            ts = created_at if created_at.tzinfo is not None else created_at.replace(tzinfo=timezone.utc)
            bucket_key = ts.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
            if bucket_key in buckets:
                buckets[bucket_key]["total"] += 1
                if decision == "ALLOW":
                    buckets[bucket_key]["allowed"] += 1
                elif decision == "BLOCK":
                    buckets[bucket_key]["blocked"] += 1
                else:
                    buckets[bucket_key]["review"] += 1
                buckets[bucket_key]["latencies"].append(processing_time_ms)

        timeline = []
        for data in buckets.values():
            lats = data.pop("latencies")
            data["avg_latency_ms"] = round(float(sum(lats) / len(lats)), 2) if lats else 0.0
            timeline.append(data)

        return timeline

    def get_categories(self, db: Session) -> List[Dict[str, Any]]:
        """Compute distribution of threat categories in database."""
        total = db.query(func.count(PromptRecord.id)).scalar() or 0
        rows = (
            db.query(PromptRecord.attack_category, func.count(PromptRecord.id))
            .group_by(PromptRecord.attack_category)
            .all()
        )

        return [
            {
                "category": r[0],
                "count": r[1],
                "percentage": round((r[1] / total) * 100, 2) if total > 0 else 0.0,
            }
            for r in rows
        ]

    def run_evaluation(self) -> Dict[str, Any]:
        """Trigger empirical evaluation benchmark on in-distribution synthetic test split without overwriting frozen report."""
        synth_test = settings.DATA_DIR / "splits" / "synthetic_test.csv"
        target_csv = synth_test if synth_test.exists() else None
        return evaluate_pipeline(test_csv_path=target_csv, write_report=False)


metrics_service = MetricsService()
