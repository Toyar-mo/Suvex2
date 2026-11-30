"""受管暂存端点（v1.83）。

| 方法 | 路径 | 鉴权 |
| --- | --- | --- |
| POST | `/stage/text` | scan |
| GET | `/stage/s/{token}/{name}` | public（token 即凭据） |
| DELETE | `/stage/{id}` | scan |
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import PlainTextResponse
from pydantic import Field
from sqlalchemy.orm import Session

from app.auth.deps import Identity, require_read, require_scan
from app.core.db import get_db
from app.core.errors import ApiError
from app.core.schemas import StrictModel
from app.stage import service
from app.stage.schemas import StageIn, StageOut


class OobCreateIn(StrictModel):
    label: str = Field(default="oob", max_length=120)
    ttlMinutes: int = Field(default=30, ge=1, le=120)

router = APIRouter(prefix="/stage", tags=["受管暂存"])

ScanDep = Annotated[Identity, Depends(require_scan)]
ReadDep = Annotated[Identity, Depends(require_read)]
DbDep = Annotated[Session, Depends(get_db)]


@router.get("", response_model=list[StageOut], summary="我的活跃暂存")
def list_stage(identity: ReadDep, db: DbDep) -> list[StageOut]:
    return [
        StageOut.from_row(row)
        for row in service.list_active(db, created_by=identity.user_id or "")
    ]


@router.post("/text", response_model=StageOut, status_code=201, summary="投递一段临时文本")
def create_stage(
    payload: StageIn,
    identity: ScanDep,
    db: DbDep,
) -> StageOut:
    row = service.create_text(
        db,
        name=payload.name,
        content=payload.content,
        ttl_minutes=payload.ttlMinutes,
        content_type=payload.contentType,
        created_by=identity.user_id or "",
    )
    return StageOut.from_row(row)


@router.get("/s/{token}/{name}", response_class=PlainTextResponse, summary="按 token 下载（过期即 404）")
def download_stage(token: str, name: str, db: DbDep) -> PlainTextResponse:
    service.purge_expired(db)
    row = service.resolve(db, token=token, name=name)
    if row is None:
        raise ApiError.not_found("暂存不存在或已过期")
    return PlainTextResponse(
        row.content,
        media_type=row.content_type,
        headers={"Content-Disposition": f'attachment; filename="{row.name}"'},
    )


@router.post("/oob", status_code=201, summary="签发 OOB 带外回调探测令牌")
def create_oob_probe(
    payload: OobCreateIn,
    identity: ScanDep,
    db: DbDep,
) -> dict[str, object]:
    row = service.create_oob_token(
        db,
        label=payload.label,
        ttl_minutes=payload.ttlMinutes,
        created_by=identity.user_id or "",
    )
    return {
        "id": row.id,
        "token": row.token,
        "callbackPath": f"/api/v1/stage/oob/{row.token}",
        "expiresAt": row.expires_at.isoformat(),
    }


@router.api_route(
    "/oob/{token}",
    methods=["GET", "POST", "PUT", "HEAD"],
    response_class=PlainTextResponse,
    summary="OOB 带外回调接收端点（公开、按令牌鉴权）",
)
async def receive_oob_callback(token: str, request: Request, db: DbDep) -> PlainTextResponse:
    raw_body = await request.body()
    preview = raw_body[:2000].decode("utf-8", errors="replace") if raw_body else ""
    source_ip = request.client.host if request.client else ""
    hit = service.record_oob_hit(
        db,
        token=token,
        method=request.method,
        source_ip=source_ip,
        path=str(request.url.path) + (f"?{request.url.query}" if request.url.query else ""),
        headers=dict(request.headers),
        body_preview=preview,
    )
    if hit is None:
        raise ApiError.not_found("OOB 令牌不存在或已过期")
    return PlainTextResponse("ok")


@router.get("/oob/{token}/hits", summary="查询 OOB 带外回调命中记录")
def get_oob_hits(token: str, _identity: ReadDep, db: DbDep) -> list[dict[str, object]]:
    rows = service.list_oob_hits(db, token=token)
    return [
        {
            "id": h.id,
            "token": h.token,
            "method": h.method,
            "sourceIp": h.source_ip,
            "path": h.path,
            "headers": h.headers_json,
            "bodyPreview": h.body_preview,
            "receivedAt": h.received_at.isoformat(),
        }
        for h in rows
    ]


@router.delete("/{stage_id}", summary="提前销毁一条暂存")
def delete_stage(stage_id: str, _identity: ScanDep, db: DbDep) -> dict[str, bool]:
    if not service.delete_row(db, stage_id):
        raise ApiError.not_found("暂存不存在")
    return {"deleted": True}
