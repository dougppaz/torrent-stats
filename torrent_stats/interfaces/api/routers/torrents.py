from __future__ import annotations

from typing import Annotated, TypeAlias

from fastapi import APIRouter, Depends, Query, status
from torrent_stats.controllers.torrents import TorrentController
from torrent_stats.interfaces.api.depends import (
    HitCounterServiceDepends,
    StorageManagerDepends,
    TaskQueueServiceDepends,
    TaskRepositoryDepends,
    TorrentRepositoryDepends,
    TrackerStatsRepositoryDepends,
)
from torrent_stats.schemas import TaskResponse, TorrentDetailResponse, ValidatedInfoHash

router = APIRouter(prefix="/torrents", tags=["torrents"])


def get_torrent_controller(
    torrent_repository: TorrentRepositoryDepends,
    task_repository: TaskRepositoryDepends,
    tracker_stats_repository: TrackerStatsRepositoryDepends,
    hit_counter: HitCounterServiceDepends,
    storage_manager: StorageManagerDepends,
    task_queue_service: TaskQueueServiceDepends,
) -> TorrentController:
    return TorrentController(
        torrent_repository=torrent_repository,
        task_repository=task_repository,
        tracker_stats_repository=tracker_stats_repository,
        hit_counter=hit_counter,
        storage_manager=storage_manager,
        task_queue_service=task_queue_service,
    )


TorrentControllerDepends: TypeAlias = Annotated[
    TorrentController, Depends(get_torrent_controller)
]


@router.get(
    "/{hash}", status_code=status.HTTP_200_OK, response_model=TorrentDetailResponse
)
def get_torrent(
    hash: ValidatedInfoHash,
    controller: TorrentControllerDepends,
    trackers: Annotated[
        list[str] | None, Query(description="Custom tracker URLs")
    ] = None,
    record_hit: Annotated[bool, Query(description="Whether to record a hit")] = True,
):
    return controller.get_torrent(hash, trackers, record_hit=record_hit)


@router.get(
    "/{hash}/tasks", status_code=status.HTTP_200_OK, response_model=list[TaskResponse]
)
def get_torrent_tasks(
    hash: ValidatedInfoHash,
    controller: TorrentControllerDepends,
) -> list[TaskResponse]:
    return controller.get_torrent_tasks(hash)
