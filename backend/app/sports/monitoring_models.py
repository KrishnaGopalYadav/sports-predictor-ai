"""Compatibility import for the canonical model-monitoring ORM mapping.

The table is declared once in model_registry so Alembic metadata and runtime
queries share the exact same SQLAlchemy Table object.
"""

from app.sports.model_registry import ModelMonitoringSnapshot

__all__ = ["ModelMonitoringSnapshot"]
