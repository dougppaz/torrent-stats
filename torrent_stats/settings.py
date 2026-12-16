from __future__ import annotations

import os
from typing import Any

from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings


class AppSettings(BaseSettings):
    app_name: str = "torrent-stats API"
    debug: bool = False
    log_level: str = "INFO"

    model_config = {"env_file": ".env", "extra": "ignore"}


class CouchDBSettings(BaseSettings):
    couchdb_url: str = "http://admin:admin@localhost:5984/"
    couchdb_db_name: str = "torrent_stats"
    couchdb_tasks_db_name: str = "torrent_stats_tasks"
    couchdb_trackers_db_name: str = "torrent_trackers_stats"

    model_config = {"env_file": ".env", "extra": "ignore"}


class RedisSettings(BaseSettings):
    redis_url: str = "redis://localhost:6379/0"

    model_config = {"env_file": ".env", "extra": "ignore"}


class QueueSettings(BaseSettings):
    queue_poll_interval_seconds: float = 1.0
    queue_error_backoff_seconds: float = 2.0
    queue_zset_key: str = "torrent:queue:zset"
    queue_redis_url: str = "redis://localhost:6379/0"

    model_config = {"env_file": ".env", "extra": "ignore"}


class TaskSettings(BaseSettings):
    tasks_scrape_stats_failure_cooldown_seconds: int = 3 * 3600
    tasks_scrape_torrent_failure_cooldown_seconds: int = 3600
    tasks_scrape_stats_cooldown_seconds: int = 30 * 60
    tasks_lease_seconds: int = 300
    tasks_claim_window_size: int = 200
    tasks_claim_max_pages: int = 0

    model_config = {"env_file": ".env", "extra": "ignore"}


class WorkerSettings(BaseSettings):
    worker_key_salt: str = "change-this-salt-in-production"
    worker_allow_any_key: bool = False

    model_config = {"env_file": ".env", "extra": "ignore"}


class TrackersSettings(BaseSettings):
    default_trackers: list[str] | str = []

    @field_validator("default_trackers", mode="before")
    @classmethod
    def parse_trackers(cls, v: Any) -> list[str]:
        if isinstance(v, list):
            return [str(item) for item in v]
        if isinstance(v, str):
            v = v.strip()
            if not v:
                return []
            import json

            try:
                parsed = json.loads(v)
                if isinstance(parsed, list):
                    return [str(item) for item in parsed]
            except (json.JSONDecodeError, TypeError):
                pass
            if "," in v:
                return [t.strip() for t in v.split(",") if t.strip()]
            return [t.strip() for t in v.split() if t.strip()]
        return []

    model_config = {"env_file": ".env", "extra": "ignore"}


class StorageProfileConfig(BaseModel):
    type: str = "local"
    config: dict[str, Any] = Field(default_factory=dict)


class StorageProfilesSettings(BaseSettings):
    current_storage_profile: str = "default"
    profiles: dict[str, StorageProfileConfig] = {}

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.current_storage_profile = os.getenv("CURRENT_STORAGE_PROFILE", "default")
        profiles_dict: dict[str, dict[str, Any]] = {}
        for key, value in os.environ.items():
            if key.startswith("STORAGE_PROFILE_"):
                parts = key[len("STORAGE_PROFILE_") :].lower().split("_", 1)
                if len(parts) == 2:
                    profile_key, param = parts
                    if profile_key not in profiles_dict:
                        profiles_dict[profile_key] = {
                            "type": "local",
                            "config": {},
                        }

                    if param == "type":
                        profiles_dict[profile_key]["type"] = value
                    else:
                        profiles_dict[profile_key]["config"][param] = value

        if not profiles_dict:
            profiles_dict["default"] = {
                "type": "local",
                "config": {},
            }

        self.profiles = {
            k: StorageProfileConfig.model_validate(v) for k, v in profiles_dict.items()
        }

    model_config = {"env_file": ".env", "extra": "ignore"}


app_settings = AppSettings()
couchdb_settings = CouchDBSettings()
redis_settings = RedisSettings()
worker_settings = WorkerSettings()
task_settings = TaskSettings()
queue_settings = QueueSettings()
trackers_settings = TrackersSettings()
storage_profiles_settings = StorageProfilesSettings()
