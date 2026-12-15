from sqlalchemy import create_engine, inspect

from app.scripts import certify_database


def test_certification_is_read_only_and_reports_missing_schema(monkeypatch):
    test_engine = create_engine("sqlite+pysqlite:///:memory:")
    monkeypatch.setattr(certify_database, "engine", test_engine)

    report = certify_database.certify()

    assert report["connection"] == "ok"
    assert report["read_only"] is True
    assert "matches" in report["missing_expected_tables"]
    assert "alembic_version" in report["missing_expected_tables"]
    assert report["certification"] == "review_required"
    assert inspect(test_engine).get_table_names() == []

    test_engine.dispose()
