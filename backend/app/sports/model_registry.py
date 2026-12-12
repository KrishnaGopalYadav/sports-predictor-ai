"""Versioned, auditable model candidates and champion records."""
from datetime import datetime
from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base

class ModelVersion(Base):
    __tablename__ = "model_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    sport: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    model_version: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    feature_set_version: Mapped[str] = mapped_column(String(60), nullable=False)
    classes_json: Mapped[str] = mapped_column(Text, nullable=False)
    test_match_ids_json: Mapped[str] = mapped_column(Text, nullable=False)
    means_json: Mapped[str] = mapped_column(Text, nullable=False)
    scales_json: Mapped[str] = mapped_column(Text, nullable=False)
    coefficients_json: Mapped[str] = mapped_column(Text, nullable=False)
    intercepts_json: Mapped[str] = mapped_column(Text, nullable=False)
    temperature: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    calibration_match_ids_json: Mapped[str | None] = mapped_column(Text)
    calibration_count: Mapped[int | None] = mapped_column(Integer)
    calibration_log_loss: Mapped[float | None] = mapped_column(Float)
    calibration_brier: Mapped[float | None] = mapped_column(Float)
    calibration_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    calibration_cutoff: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    train_count: Mapped[int] = mapped_column(Integer, nullable=False)
    test_count: Mapped[int] = mapped_column(Integer, nullable=False)
    log_loss: Mapped[float] = mapped_column(Float, nullable=False)
    brier_score: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="candidate", index=True)
    train_cutoff: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    test_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ModelMonitoringSnapshot(Base):
    """Rolling evaluation and drift-monitoring snapshots for a model version."""

    __tablename__ = "model_monitoring_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_version_id: Mapped[int] = mapped_column(
        ForeignKey("model_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sport: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    window_days: Mapped[int] = mapped_column(Integer, nullable=False)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    window_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False)
    log_loss: Mapped[float | None] = mapped_column(Float)
    brier_score: Mapped[float | None] = mapped_column(Float)
    accuracy: Mapped[float | None] = mapped_column(Float)
    expected_calibration_error: Mapped[float | None] = mapped_column(Float)
    baseline_log_loss: Mapped[float | None] = mapped_column(Float)
    baseline_brier_score: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    warning_reasons_json: Mapped[str] = mapped_column(
        Text, nullable=False, server_default="[]"
    )
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
