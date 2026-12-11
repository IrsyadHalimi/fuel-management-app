from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile

from app.api.deps import get_current_user, require_permission
from app.models.rbac import User
from app.services.meter_ai import meter_ai_service

router = APIRouter(prefix="/meter-ai", tags=["Meter AI (Flowmeter & HM OCR)"])

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


@router.get("/status")
def meter_ai_status(_: User = Depends(get_current_user)):
    """Returns embedded YOLOv8 + CRNN model readiness, file sizes, and runtime device."""
    return meter_ai_service.get_status()


@router.post("/read-flowmeter")
async def read_flowmeter_image(
    file: UploadFile = File(...),
    _: User = Depends(require_permission("fuel:ai_read")),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Uploaded file has no filename")
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Unsupported image format. Use JPG, JPEG, PNG, or WEBP.")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Image exceeds 10 MB limit")

    res = meter_ai_service.read_bytes(content, meter_type="flowmeter", suffix=ext)
    return {"image": file.filename, **res}


@router.post("/read-hm")
async def read_hm_image(
    file: UploadFile = File(...),
    previous_hm: float | None = Query(None),
    _: User = Depends(require_permission("fuel:ai_read")),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Uploaded file has no filename")
    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Unsupported image format. Use JPG, JPEG, PNG, or WEBP.")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Image exceeds 10 MB limit")

    res = meter_ai_service.read_bytes(content, meter_type="hm", suffix=ext, previous_hm=previous_hm)
    return {"image": file.filename, **res}
