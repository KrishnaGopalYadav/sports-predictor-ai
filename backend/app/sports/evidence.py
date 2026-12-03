"""Evidence ingestion, conflict detection and as-of filtering."""
from __future__ import annotations
import hashlib
import json
from datetime import datetime, timedelta, timezone
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import Match
from app.sports.evidence_models import MatchEvidence


def _aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _timestamp(value, field: str, required: bool = False):
    if value is None:
        if required:
            raise ValueError(f"{field} is required")
        return None
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError(f"{field} must include a timezone")
    return parsed.astimezone(timezone.utc)


def serialize_evidence(row: MatchEvidence) -> dict:
    return {
        "id": row.id, "match_id": row.match_id, "sport": row.sport,
        "evidence_type": row.evidence_type, "subject_type": row.subject_type,
        "subject_key": row.subject_key, "value": json.loads(row.value),
        "source_name": row.source_name, "source_url": row.source_url,
        "source_external_id": row.source_external_id,
        "published_at": row.published_at, "observed_at": row.observed_at,
        "expires_at": row.expires_at, "confidence": row.confidence,
        "status": row.status, "verified_at": row.verified_at, "verified_by": row.verified_by, "content_hash": row.content_hash,
    }


def ingest_evidence(db: Session, payload: dict) -> dict:
    match_id = int(payload["match_id"])
    match = db.get(Match, match_id)
    if match is None:
        raise LookupError("match not found")
    evidence_type = str(payload.get("evidence_type", "")).strip().lower()
    subject_type = str(payload.get("subject_type", "match")).strip().lower()
    source_name = str(payload.get("source_name", "")).strip()
    if not evidence_type or not source_name:
        raise ValueError("evidence_type and source_name are required")
    if subject_type not in {"match", "team", "player", "venue"}:
        raise ValueError("subject_type must be match, team, player or venue")
    confidence = float(payload.get("confidence", 0.5))
    if not 0.0 <= confidence <= 1.0:
        raise ValueError("confidence must be between 0 and 1")
    observed_at = _timestamp(payload.get("observed_at"), "observed_at", required=True)
    published_at = _timestamp(payload.get("published_at"), "published_at")
    expires_at = _timestamp(payload.get("expires_at"), "expires_at")
    if published_at is not None and published_at > observed_at:
        raise ValueError("published_at cannot be later than observed_at")
    if expires_at is not None and expires_at <= observed_at:
        raise ValueError("expires_at must be later than observed_at")
    value_json = json.dumps(payload.get("value"), sort_keys=True, separators=(",", ":"), default=str)
    subject_key = str(payload["subject_key"]) if payload.get("subject_key") is not None else None
    fingerprint = {
        "match_id": match_id, "evidence_type": evidence_type,
        "subject_type": subject_type, "subject_key": subject_key,
        "value": value_json, "source_name": source_name,
        "source_external_id": payload.get("source_external_id"),
        "published_at": published_at.isoformat() if published_at else None,
        "observed_at": observed_at.isoformat(),
    }
    content_hash = hashlib.sha256(json.dumps(fingerprint, sort_keys=True).encode()).hexdigest()
    existing_hash = db.scalar(select(MatchEvidence).where(MatchEvidence.content_hash == content_hash))
    if existing_hash is not None:
        return {**serialize_evidence(existing_hash), "duplicate": True}

    candidates = db.scalars(select(MatchEvidence).where(
        MatchEvidence.match_id == match_id,
        MatchEvidence.evidence_type == evidence_type,
        MatchEvidence.subject_type == subject_type,
        MatchEvidence.subject_key == subject_key,
        MatchEvidence.status.in_(["pending", "verified", "conflicted"]),
    )).all()
    conflicts = []
    for candidate in candidates:
        if candidate.value == value_json:
            continue
        if abs((_aware_utc(candidate.observed_at) - observed_at).total_seconds()) <= 86400:
            candidate.status = "conflicted"
            conflicts.append(candidate.id)

    row = MatchEvidence(
        match_id=match_id, sport=match.sport.value,
        evidence_type=evidence_type, subject_type=subject_type,
        subject_key=subject_key, value=value_json,
        source_name=source_name, source_url=payload.get("source_url"),
        source_external_id=payload.get("source_external_id"),
        published_at=published_at, observed_at=observed_at,
        expires_at=expires_at, confidence=confidence,
        status="conflicted" if conflicts else "pending",
        content_hash=content_hash,
    )
    db.add(row)
    db.flush()
    return {**serialize_evidence(row), "duplicate": False, "conflicting_evidence_ids": conflicts}


def verify_evidence(db: Session, evidence_id: int, verified_by: str = "local_researcher") -> dict:
    row = db.get(MatchEvidence, evidence_id)
    if row is None:
        raise LookupError("evidence not found")
    if row.status != "pending":
        raise ValueError("only pending evidence can be verified directly")
    if row.expires_at is not None and _aware_utc(row.expires_at) <= datetime.now(timezone.utc):
        row.status = "expired"
        db.flush()
        return serialize_evidence(row)
    row.status = "verified"
    row.verified_at = datetime.now(timezone.utc)
    row.verified_by = str(verified_by or "local_researcher")[:120]
    db.flush()
    return {**serialize_evidence(row), "verified_by": verified_by}



def evidence_review_queue(db: Session, status: str = "pending", limit: int = 100) -> list[dict]:
    if status not in {"pending", "conflicted"}:
        raise ValueError("review queue status must be pending or conflicted")
    rows = db.scalars(select(MatchEvidence).where(MatchEvidence.status == status)
        .order_by(MatchEvidence.created_at.asc(), MatchEvidence.id.asc())
        .limit(max(1, min(int(limit), 500)))).all()
    return [serialize_evidence(row) for row in rows]


def resolve_conflicted_evidence(db: Session, evidence_id: int, decision: str,
                                reviewed_by: str = "local_researcher") -> dict:
    row = db.get(MatchEvidence, evidence_id)
    if row is None:
        raise LookupError("evidence not found")
    if row.status != "conflicted":
        raise ValueError("only conflicted evidence can be resolved")
    if decision not in {"accept", "reject"}:
        raise ValueError("decision must be accept or reject")
    siblings = db.scalars(select(MatchEvidence).where(
        MatchEvidence.match_id == row.match_id,
        MatchEvidence.evidence_type == row.evidence_type,
        MatchEvidence.subject_type == row.subject_type,
        MatchEvidence.subject_key == row.subject_key,
        MatchEvidence.status == "conflicted",
    )).all()
    now = datetime.now(timezone.utc)
    if decision == "accept":
        for sibling in siblings:
            if sibling.id != row.id:
                sibling.status = "rejected"
        row.status = "verified"
        row.verified_at = now
        row.verified_by = str(reviewed_by or "local_researcher")[:120]
    else:
        for sibling in siblings:
            sibling.status = "rejected"
    db.flush()
    return serialize_evidence(row)


def evidence_as_of(db: Session, match_id: int, as_of: datetime) -> list[dict]:
    if as_of.tzinfo is None:
        raise ValueError("as_of must include a timezone")
    as_of = _aware_utc(as_of)
    rows = db.scalars(select(MatchEvidence).where(
        MatchEvidence.match_id == match_id,
        MatchEvidence.status == "verified",
        MatchEvidence.verified_at <= as_of,
        MatchEvidence.observed_at <= as_of,
        or_(MatchEvidence.published_at.is_(None), MatchEvidence.published_at <= as_of),
        or_(MatchEvidence.expires_at.is_(None), MatchEvidence.expires_at > as_of),
    ).order_by(MatchEvidence.observed_at.asc(), MatchEvidence.id.asc())).all()
    return [serialize_evidence(row) for row in rows]
