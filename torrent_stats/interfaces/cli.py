from __future__ import annotations

import argparse
import logging
import secrets
import sys

from torrent_stats.db.client import CouchDBClient
from torrent_stats.db.models import WorkerKey
from torrent_stats.db.repository import WorkerKeyRepository
from torrent_stats.settings import couchdb_settings

logger = logging.getLogger("torrent_stats.cli")


def cli_main() -> int:
    parser = argparse.ArgumentParser(
        prog="python -m torrent_stats",
        description="Torrent Stats CLI",
    )
    parser.add_argument(
        "--log-level",
        "-l",
        default="INFO",
        help="Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)",
    )
    subparsers = parser.add_subparsers(dest="group", required=True)

    workers_parser = subparsers.add_parser("workers", help="Manage worker keys")
    workers_subparsers = workers_parser.add_subparsers(dest="action", required=True)

    # create
    create_parser = workers_subparsers.add_parser("create", help="Create a worker key")
    create_parser.add_argument(
        "--description", default="", help="Description for the worker key"
    )

    # list
    workers_subparsers.add_parser("list", help="List all worker keys")

    # delete
    delete_parser = workers_subparsers.add_parser("delete", help="Delete a worker key")
    delete_parser.add_argument("id", help="Worker key ID or hash")

    tasks_parser = subparsers.add_parser("tasks", help="Manage task queue")
    tasks_subparsers = tasks_parser.add_subparsers(dest="action", required=True)
    clear_parser = tasks_subparsers.add_parser(
        "clear",
        help="Clear tasks from the queue (all, or only non-completed ones)",
    )
    clear_parser.add_argument(
        "--not-completed",
        action="store_true",
        help=(
            "Delete only tasks whose status is not 'completed' (keeps completed tasks)"
        ),
    )

    args = parser.parse_args()
    log_level_str = getattr(args, "log_level", "INFO").upper()
    numeric_level = getattr(logging, log_level_str, logging.INFO)

    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)
    for h in root_logger.handlers:
        root_logger.removeHandler(h)
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    root_logger.addHandler(handler)

    if args.group == "workers":
        client = CouchDBClient(db_name=couchdb_settings.couchdb_db_name)
        repo = WorkerKeyRepository(client=client)
        if args.action == "create":
            raw_key = secrets.token_hex(32)
            wk = repo.save_key(raw_key, description=args.description)
            logger.info("Worker key created successfully!")
            logger.info("ID/Hash: %s", wk.id)
            logger.info("Description: %s", wk.description)
            logger.warning(
                "Raw Key (save this now, it cannot be recovered): %s", raw_key
            )
            return 0
        elif args.action == "list":
            db = repo.client.get_db()
            docs = [db.get(doc_id) for doc_id in db if not doc_id.startswith("_")]
            keys = [WorkerKey.model_validate(d) for d in docs if d and "key_hash" in d]
            if not keys:
                logger.info("No worker keys found.")
                return 0
            logger.info("%-65s | %-25s | Description", "ID / Hash", "Created At")
            logger.info("-" * 115)
            for k in keys:
                logger.info("%-65s | %-25s | %s", k.id, k.created_at, k.description)
            return 0
        elif args.action == "delete":
            db = repo.client.get_db()
            doc_id = args.id
            if doc_id in db:
                doc = db.get(doc_id)
                db.delete(doc)
                logger.info("Worker key %s deleted successfully.", doc_id)
                return 0
            else:
                logger.error("Error: Worker key %s not found.", doc_id)
                return 1

    if args.group == "tasks" and args.action == "clear":
        client = CouchDBClient(db_name=couchdb_settings.couchdb_tasks_db_name)
        db = client.get_db()
        docs = [db.get(doc_id) for doc_id in db if not doc_id.startswith("_")]
        count = 0
        kept = 0
        for doc in docs:
            if doc:
                if args.not_completed and doc.get("status") == "completed":
                    kept += 1
                    logger.debug("Kept completed task %s", doc.get("_id", "unknown"))
                    continue
                doc_id = doc.get("_id", "unknown")
                db.delete(doc)
                count += 1
                logger.debug("Deleted task %s", doc_id)
                if count % 100 == 0:
                    logger.info("Deleted %d tasks...", count)
        logger.info("Task queue cleared successfully. Total %d task(s) deleted.", count)
        if args.not_completed:
            logger.info("Kept %d completed task(s).", kept)
        return 0

    return 0
