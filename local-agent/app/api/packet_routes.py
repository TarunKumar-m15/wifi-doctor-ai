from __future__ import annotations

import os
import re
import tempfile
import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi import Path as ApiPath

from app.core.config import LocalAgentSettings, get_settings
from app.models.packet import (
    AnalyzeCaptureRequest,
    PacketAnalysisReport,
    PacketCaptureResultResponse,
    PacketCaptureStartRequest,
    PacketCaptureStatusResponse,
    PacketInterfacesResponse,
    TSharkStatusInfo,
)
from app.packet.capture_service import (
    CaptureBusyError,
    CaptureNotFoundError,
    CaptureValidationError,
    PacketCaptureManager,
)
from app.packet.pcap_analyzer import (
    InvalidCaptureFileError,
    PacketAnalysisExecutionError,
    PcapAnalyzer,
)
from app.packet.tshark_detector import TSharkDetector

router = APIRouter(prefix="/api/v1/packet", tags=["packet-analysis"])

_CAPTURE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{4,64}$")
_ALLOWED_UPLOAD_EXTENSIONS = {".pcap", ".pcapng"}

_capture_manager: PacketCaptureManager | None = None


def get_tshark_detector(
    settings: Annotated[LocalAgentSettings, Depends(get_settings)],
) -> TSharkDetector:
    return TSharkDetector(configured_path=settings.tshark_path)


def get_capture_manager(
    settings: Annotated[LocalAgentSettings, Depends(get_settings)],
) -> PacketCaptureManager:
    global _capture_manager
    if _capture_manager is None:
        _capture_manager = PacketCaptureManager(settings=settings)
    return _capture_manager


def get_pcap_analyzer(
    settings: Annotated[LocalAgentSettings, Depends(get_settings)],
) -> PcapAnalyzer:
    return PcapAnalyzer(
        configured_tshark_path=settings.tshark_path,
        max_file_bytes=settings.packet_max_file_mb * 1024 * 1024,
    )


@router.get("/tshark/version", response_model=TSharkStatusInfo)
def get_tshark_version(
    detector: Annotated[TSharkDetector, Depends(get_tshark_detector)],
) -> TSharkStatusInfo:
    return detector.get_tshark_status()


@router.get("/interfaces", response_model=PacketInterfacesResponse)
def list_capture_interfaces(
    detector: Annotated[TSharkDetector, Depends(get_tshark_detector)],
) -> PacketInterfacesResponse:
    return detector.list_interfaces()


@router.get("/status", response_model=PacketCaptureStatusResponse)
def get_capture_status(
    manager: Annotated[PacketCaptureManager, Depends(get_capture_manager)],
) -> PacketCaptureStatusResponse:
    return manager.get_status()


@router.post("/capture/start", response_model=PacketCaptureStatusResponse)
def start_packet_capture(
    payload: PacketCaptureStartRequest,
    manager: Annotated[PacketCaptureManager, Depends(get_capture_manager)],
) -> PacketCaptureStatusResponse:
    try:
        return manager.start_capture(payload)
    except CaptureValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except CaptureBusyError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.post("/capture/stop", response_model=PacketCaptureStatusResponse)
def stop_packet_capture(
    manager: Annotated[PacketCaptureManager, Depends(get_capture_manager)],
) -> PacketCaptureStatusResponse:
    return manager.stop_capture()


@router.get("/capture/result/{capture_id}", response_model=PacketCaptureResultResponse)
def get_capture_result(
    capture_id: Annotated[str, ApiPath(min_length=4, max_length=64)],
    manager: Annotated[PacketCaptureManager, Depends(get_capture_manager)],
) -> PacketCaptureResultResponse:
    if not _CAPTURE_ID_RE.match(capture_id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid capture_id.")
    try:
        cap_status, analysis = manager.get_capture_result(capture_id)
    except CaptureNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return PacketCaptureResultResponse(status=cap_status, analysis=analysis)


@router.post("/analyze", response_model=PacketAnalysisReport)
def analyze_managed_capture(
    payload: AnalyzeCaptureRequest,
    manager: Annotated[PacketCaptureManager, Depends(get_capture_manager)],
    analyzer: Annotated[PcapAnalyzer, Depends(get_pcap_analyzer)],
) -> PacketAnalysisReport:
    try:
        rec = manager.get_capture_record(payload.capture_id)
    except CaptureNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    cap_status, existing = manager.get_capture_result(payload.capture_id)
    if cap_status.state in {"STARTING", "CAPTURING", "STOPPING"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Capture is still in progress. Stop or wait for capture completion before analyzing.",
        )
    if existing is not None:
        return existing

    try:
        report = analyzer.analyze_file(
            rec.file_path,
            source_type="live_capture",
            display_filename=rec.file_path.name,
            capture_id=rec.capture_id,
        )
    except InvalidCaptureFileError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except PacketAnalysisExecutionError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc

    manager.store_analysis(payload.capture_id, report)
    return report


@router.post("/analyze/upload", response_model=PacketAnalysisReport)
async def analyze_uploaded_capture(
    settings: Annotated[LocalAgentSettings, Depends(get_settings)],
    analyzer: Annotated[PcapAnalyzer, Depends(get_pcap_analyzer)],
    file: Annotated[UploadFile, File(...)],
) -> PacketAnalysisReport:
    safe_name = os.path.basename(file.filename or "capture.pcapng")
    ext = Path(safe_name).suffix.lower()
    if ext not in _ALLOWED_UPLOAD_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Upload a .pcap or .pcapng capture file.",
        )

    max_bytes = settings.packet_max_upload_mb * 1024 * 1024
    upload_dir = Path(tempfile.gettempdir()) / "wifi_doctor_uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    temp_path = (upload_dir / f"upload-{uuid.uuid4().hex[:12]}{ext}").resolve()

    written = 0
    try:
        with temp_path.open("wb") as out:
            while True:
                chunk = await file.read(65_536)
                if not chunk:
                    break
                written += len(chunk)
                if written > max_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"Uploaded file exceeds {settings.packet_max_upload_mb} MB limit.",
                    )
                out.write(chunk)

        return analyzer.analyze_file(
            temp_path,
            source_type="uploaded_file",
            display_filename=safe_name,
            capture_id=None,
        )
    except InvalidCaptureFileError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except PacketAnalysisExecutionError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc
    finally:
        await file.close()
        try:
            if temp_path.exists():
                temp_path.unlink()
        except OSError:
            pass
