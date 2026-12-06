from __future__ import annotations

import logging
from typing import Annotated, TypeAlias

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Response,
    UploadFile,
    status,
)
from pydantic import BaseModel
from torrent_stats.controllers.claim_task import TaskClaimController
from torrent_stats.controllers.submit_tracker_stats import TrackerStatsController
from torrent_stats.controllers.upload_torrent import TorrentUploadController
from torrent_stats.interfaces.api.depends import (
    HitCounterServiceDepends,
    StorageManagerDepends,
    TaskFailureControllerDepends,
    TaskRepositoryDepends,
    TorrentRepositoryDepends,
    TrackerStatsRepositoryDepends,
    WorkerKeyRepositoryDepends,
)
from torrent_stats.schemas import (
    ActionSuccessResponse,
    TaskClaimResponse,
    TaskFailureRequest,
    ValidatedInfoHash,
)
from torrent_stats.settings import worker_settings

router = APIRouter(prefix="/worker", tags=["worker"])
logger = logging.getLogger("torrent_stats.worker")


def verify_worker_key(
    worker_key_repository: WorkerKeyRepositoryDepends,
    x_worker_key: Annotated[str | None, Header(alias="X-Worker-Key")] = None,
) -> str:
    if not x_worker_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-Worker-Key header",
        )
    if worker_settings.worker_allow_any_key:
        return x_worker_key
    worker_key = worker_key_repository.find_by_key_hash(x_worker_key)
    if not worker_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid X-Worker-Key",
        )
    return x_worker_key


def get_task_claim_controller(
    task_repository: TaskRepositoryDepends,
    torrent_repository: TorrentRepositoryDepends,
    tracker_stats_repository: TrackerStatsRepositoryDepends,
    hit_counter: HitCounterServiceDepends,
) -> TaskClaimController:
    return TaskClaimController(
        task_repository=task_repository,
        torrent_repository=torrent_repository,
        tracker_stats_repository=tracker_stats_repository,
        hit_counter=hit_counter,
    )


def get_torrent_upload_controller(
    torrent_repository: TorrentRepositoryDepends,
    task_repository: TaskRepositoryDepends,
    storage_manager: StorageManagerDepends,
) -> TorrentUploadController:
    return TorrentUploadController(
        torrent_repository=torrent_repository,
        task_repository=task_repository,
        storage_manager=storage_manager,
    )


def get_tracker_stats_controller(
    tracker_stats_repository: TrackerStatsRepositoryDepends,
    task_repository: TaskRepositoryDepends,
) -> TrackerStatsController:
    return TrackerStatsController(
        tracker_stats_repository=tracker_stats_repository,
        task_repository=task_repository,
    )


TaskClaimControllerDepends: TypeAlias = Annotated[
    TaskClaimController, Depends(get_task_claim_controller)
]
TorrentUploadControllerDepends: TypeAlias = Annotated[
    TorrentUploadController, Depends(get_torrent_upload_controller)
]
TrackerStatsControllerDepends: TypeAlias = Annotated[
    TrackerStatsController, Depends(get_tracker_stats_controller)
]


@router.post(
    "/tasks/claim",
    status_code=status.HTTP_200_OK,
    response_model=TaskClaimResponse | None,
)
def claim_task(
    response: Response,
    controller: TaskClaimControllerDepends,
    _: str = Depends(verify_worker_key),
):
    res = controller.claim_task()
    if res is None:
        response.status_code = status.HTTP_204_NO_CONTENT
        return None
    return res


@router.post(
    "/tasks/{task_id}/fail",
    status_code=status.HTTP_200_OK,
    response_model=ActionSuccessResponse,
)
def fail_task(
    task_id: str,
    payload: TaskFailureRequest,
    controller: TaskFailureControllerDepends,
    _: str = Depends(verify_worker_key),
):
    res = controller.fail_task(task_id=task_id, error_message=payload.error_message)
    if res is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found",
        )
    return res


@router.post(
    "/torrents",
    status_code=status.HTTP_201_CREATED,
    response_model=ActionSuccessResponse,
)
async def upload_torrent(
    info_hash: Annotated[ValidatedInfoHash, Form()],
    name: Annotated[str, Form()],
    total_size: Annotated[int, Form()],
    controller: TorrentUploadControllerDepends,
    torrent_file: UploadFile = File(...),  # noqa: B008
    storage_profile_key: Annotated[str | None, Form()] = None,
    storage_params: Annotated[str | None, Form()] = None,
    files: Annotated[str | None, Form()] = None,
    task_id: Annotated[str | None, Form()] = None,
    _: str = Depends(verify_worker_key),
):
    return await controller.upload_torrent(
        info_hash=info_hash,
        name=name,
        total_size=total_size,
        torrent_file=torrent_file,
        storage_profile_key=storage_profile_key,
        storage_params=storage_params,
        files=files,
        task_id=task_id,
    )


class TrackerStatsSubmit(BaseModel):
    tracker_url: str
    success: bool
    seeds: int | None = 0
    peers: int | None = 0


@router.post(
    "/torrents/{hash}/stats",
    status_code=status.HTTP_200_OK,
    response_model=ActionSuccessResponse,
)
def submit_tracker_stats(
    hash: ValidatedInfoHash,
    payload: TrackerStatsSubmit,
    controller: TrackerStatsControllerDepends,
    _: str = Depends(verify_worker_key),
):
    return controller.submit_stats(
        hash=hash,
        tracker_url=payload.tracker_url,
        success=payload.success,
        seeds=payload.seeds,
        peers=payload.peers,
    )
