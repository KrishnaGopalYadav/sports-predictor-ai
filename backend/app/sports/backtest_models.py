"""Persisted walk-forward backtest runs and per-match predictions."""
from datetime import datetime
from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class BacktestRun(Base):
    __tablename__ = "backtest_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    sport: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    model_version: Mapped[str] = mapped_column(String(80), nullable=False)
    parameters: Mapped[str] = mapped_column(Text, nullable=False)
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    log_loss: Mapped[float | None] = mapped_column(Float)
    brier_score: Mapped[float | None] = mapped_column(Float)
    ratings_after: Mapped[str] = mapped_column(Text, nullable=False)
    source_cutoff_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)


class BacktestPrediction(Base):
    __tablename__ = "backtest_predictions"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("backtest_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id", ondelete="CASCADE"), nullable=False)
    actual_result: Mapped[str] = mapped_column(String(20), nullable=False)
    probabilities: Mapped[str] = mapped_column(Text, nullable=False)
    home_rating_before: Mapped[float] = mapped_column(Float, nullable=False)
    away_rating_before: Mapped[float] = mapped_column(Float, nullable=False)
    __table_args__ = (UniqueConstraint("run_id", "match_id", name="uq_backtest_prediction_run_match"),)
