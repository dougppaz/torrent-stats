from __future__ import annotations

import logging
from typing import Any

import couchdb
from torrent_stats.settings import couchdb_settings

logger = logging.getLogger("torrent_stats.db")


def _fields_match(listed: Any, expected: list[str]) -> bool:
    """Compare an ``_index`` def.fields listing against the requested specs."""
    if not isinstance(listed, list) or len(listed) != len(expected):
        return False
    for spec, field_name in zip(listed, expected):
        if isinstance(spec, dict) and len(spec) == 1:
            listed_name, direction = next(iter(spec.items()))
            if str(listed_name) != field_name or str(direction).lower() != "asc":
                return False
        elif str(spec) != field_name:
            return False
    return True


class CouchDBClient:
    def __init__(self, db_name: str | None = None) -> None:
        self.server = couchdb.Server(couchdb_settings.couchdb_url)
        self.db_name = db_name or couchdb_settings.couchdb_db_name

    def get_db(self) -> couchdb.Database:
        try:
            return self.server[self.db_name]
        except couchdb.ResourceNotFound:
            return self.server.create(self.db_name)

    def ensure_db_exists(self) -> None:
        self.get_db()

    def get_doc(self, doc_id: str) -> dict[str, Any] | None:
        db = self.get_db()
        doc = db.get(doc_id)
        if doc:
            return dict(doc)
        return None

    def save_doc(self, doc: dict[str, Any], max_retries: int = 3) -> dict[str, Any]:
        db = self.get_db()
        doc_id = doc.get("_id") or doc.get("id")
        if doc_id and "_id" not in doc:
            doc["_id"] = doc_id

        for attempt in range(max_retries):
            try:
                if "_rev" in doc and not doc["_rev"]:
                    del doc["_rev"]

                if doc.get("_id") and doc["_id"] in db:
                    existing = db.get(doc["_id"])
                    if existing and "_rev" in existing:
                        doc["_rev"] = existing["_rev"]
                    doc_id_saved, rev = db.save(doc)
                    return {"id": doc_id_saved, "rev": rev, "ok": True}
                else:
                    doc_id_saved, rev = db.save(doc)
                    return {"id": doc_id_saved, "rev": rev, "ok": True}
            except couchdb.http.ResourceConflict:
                if attempt == max_retries - 1:
                    raise
                continue
        raise couchdb.http.ResourceConflict("Max retries reached for save_doc conflict")

    def find_by_selector(self, selector: dict[str, Any]) -> list[dict[str, Any]]:
        db = self.get_db()
        result = db.find({"selector": selector})
        return [dict(doc) for doc in result]

    def list_by_prefix(
        self, prefix: str, include_docs: bool = True
    ) -> list[dict[str, Any]]:
        """Return every document whose id starts with ``prefix``.

        Uses a ``_all_docs`` index-range scan (``startkey``/``endkey``), which
        has no default row limit and therefore never truncates results (a
        Mango ``_find`` defaults to 25 rows). Documents sharing the prefix
        come back as raw dicts in ``_id`` order.
        """
        db = self.get_db()
        endkey = prefix[:-1] + "." if prefix.endswith("-") else prefix + "\uffff"
        rows = db.view(
            "_all_docs", startkey=prefix, endkey=endkey, include_docs=include_docs
        )
        return [dict(row.doc) for row in rows if row.doc is not None]

    def ensure_json_index(self, ddoc: str, name: str, fields: list[str]) -> None:
        """Create a Mango index on ``fields`` when the database lacks it."""
        try:
            db = self.get_db()
            listing = next(
                (entry for entry in list(db.index()) if entry.get("name") == name),
                None,
            )
            if listing is not None and listing.get("ddoc") == f"_design/{ddoc}":
                if listing.get("type") == "json" and _fields_match(
                    listing.get("def", {}).get("fields"), fields
                ):
                    return
                logger.warning(
                    "Mango index %s in database %s exists with an unexpected "
                    "definition; recreating it",
                    name,
                    self.db_name,
                )
                del db.index()[ddoc, name]
            db.index()[ddoc, name] = fields
        except Exception:
            logger.debug("Failed to ensure Mango index %s exists", name, exc_info=True)
