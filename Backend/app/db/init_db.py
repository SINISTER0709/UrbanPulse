import logging
from sqlalchemy import text, inspect
from app.db.session import engine
from app.models.base import Base

logger = logging.getLogger(__name__)


def _ensure_additive_columns(target_engine) -> None:
    """Adds new optional columns to pre-existing SQLite/PostgreSQL tables safely."""
    inspector = inspect(target_engine)
    table_names = set(inspector.get_table_names())
    alter_statements: list[str] = []

    if "reports" in table_names:
        rep_cols = {c["name"] for c in inspector.get_columns("reports")}
        if "presence_mode" not in rep_cols:
            alter_statements.append("ALTER TABLE reports ADD COLUMN presence_mode VARCHAR(32) DEFAULT 'absent'")

    if "image_evidence" in table_names:
        ev_cols = {c["name"] for c in inspector.get_columns("image_evidence")}
        if "image_hash" not in ev_cols:
            alter_statements.append("ALTER TABLE image_evidence ADD COLUMN image_hash VARCHAR(32)")

    if alter_statements:
        with target_engine.begin() as conn:
            for stmt in alter_statements:
                conn.execute(text(stmt))
                logger.info(f"Applied additive schema migration: {stmt}")


def check_postgis(bind_engine=None) -> dict:
    """
    Verifies PostGIS extension availability and retrieves version information.
    """
    target_engine = bind_engine or engine
    try:
        with target_engine.connect() as conn:
            if "postgresql" in target_engine.dialect.name:
                version = conn.execute(text("SELECT PostGIS_Version();")).scalar()
                logger.info(f"PostGIS active. Version: {version}")
                return {"status": "available", "postgis_version": str(version), "spatial": True}
            else:
                return {"status": "available", "dialect": target_engine.dialect.name, "spatial": False}
    except Exception as e:
        logger.warning(f"Database/PostGIS check notification: {e}")
        return {"status": "unavailable", "error": str(e), "spatial": False}


def init_db(bind_engine=None):
    """
    Initializes all database tables and ensures PostGIS extension is enabled if running on PostgreSQL.
    """
    target_engine = bind_engine or engine
    if "postgresql" in target_engine.dialect.name:
        try:
            with target_engine.connect() as conn:
                conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis;"))
                conn.commit()
                logger.info("Ensured PostGIS extension is enabled in PostgreSQL.")
        except Exception as e:
            logger.warning(f"Notice enabling postgis extension (may already exist or need superuser): {e}")

    Base.metadata.create_all(bind=target_engine)
    _ensure_additive_columns(target_engine)
    logger.info("All UrbanPulse schema tables created successfully.")
