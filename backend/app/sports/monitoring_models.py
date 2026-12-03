"""Persist rolling champion-model quality and drift snapshots."""
from datetime import datetime
from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class ModelMonitoringSnapshot(Base):
    __tablename__ = "model_monitoring_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    model_version_id: Mapped[int] = mapped_column(ForeignKey("model_versions.id", ondelete="CASCADE"), nullable=False, index=True)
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
    warning_reasons_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
