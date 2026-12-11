"""FastAPI Web Server for Navicontrol Sand Inspection Document Generator."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from core.docx_generator import (
    DOC_TYPES,
    generate_batch_zip,
    generate_single_docx,
    get_output_filenames,
)
from core.excel_parser import parse_ecus_excel
from core.lab_pdf_parser import parse_lab_pdf
from core.vietnamese_utils import add_days_vn, doc_so_m3_tieng_viet, fmt_vn_number

BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
STATIC_DIR = BASE_DIR / "static"
SAMPLE_DIR = BASE_DIR / "sample_data"

app = FastAPI(
    title="Navicontrol — Hệ Thống Khởi Tạo Hồ Sơ Giám Định Cát Nhập Khẩu",
    version="1.0.0",
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _attachment_headers(filename: str) -> dict[str, str]:
    """Build RFC 5987 compliant Content-Disposition supporting Vietnamese UTF-8 filenames."""
    ascii_fallback = filename.encode("ascii", "ignore").decode("ascii").strip() or "document.docx"
    utf8_quoted = quote(filename)
    return {
        "Content-Disposition": f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{utf8_quoted}"
    }


class VolumeWordsRequest(BaseModel):
    volume: str
    date_base: str | None = None


class BatchZipRequest(BaseModel):
    records: list[dict[str, Any]]
    doc_types: list[str] | None = None


@app.get("/")
def serve_index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/api/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/parse-excel")
async def api_parse_excel(
    files: list[UploadFile] = File(...),
    start_index: int = 0,
) -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    for offset, upload in enumerate(files):
        fname = upload.filename or f"to_khai_{offset + 1}.xlsx"
        try:
            raw = await upload.read()
            rec = parse_ecus_excel(raw, filename=fname, index=start_index + len(records))
            records.append(rec)
        except Exception as exc:
            errors.append({"filename": fname, "error": str(exc)})

    return {"records": records, "errors": errors}


@app.get("/api/sample-shipments")
def api_sample_shipments() -> dict[str, Any]:
    """Load the pre-staged real ECUS5 sample Excel declarations (HB & TL)."""
    xlsx_paths = sorted(SAMPLE_DIR.glob("*.xlsx"))
    records: list[dict[str, Any]] = []
    for idx, p in enumerate(xlsx_paths):
        rec = parse_ecus_excel(p.read_bytes(), filename=p.name, index=idx)
        # Match actual historical dossier IDs for known reference files
        if "GG4270" in p.name:
            rec["ma_ho_so"] = "11404"
        elif "GG4280" in p.name:
            rec["ma_ho_so"] = "11426"
        elif "GG4556" in p.name:
            rec["ma_ho_so"] = "11429"
        records.append(rec)
    return {"records": records, "errors": []}


@app.post("/api/parse-lab-pdf")
async def api_parse_lab_pdf(file: UploadFile = File(...)) -> dict[str, Any]:
    fname = file.filename or "ket_qua_lab.pdf"
    try:
        raw = await file.read()
        parsed = parse_lab_pdf(raw, filename=fname)
        return {"lab": parsed}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Không đọc được file PDF thử nghiệm '{fname}': {exc}") from exc


@app.get("/api/sample-lab-pdf")
def api_sample_lab_pdf() -> dict[str, Any]:
    sample_pdf = SAMPLE_DIR / "26LAB10373NBVX_KET_QUA_THU_NGHIEM.pdf"
    if not sample_pdf.exists():
        raise HTTPException(status_code=404, detail="Không tìm thấy file PDF thử nghiệm mẫu.")
    parsed = parse_lab_pdf(sample_pdf.read_bytes(), filename=sample_pdf.name)
    return {"lab": parsed}


@app.post("/api/format-volume")
def api_format_volume(req: VolumeWordsRequest) -> dict[str, str]:
    formatted = fmt_vn_number(req.volume, 2)
    words = doc_so_m3_tieng_viet(req.volume)
    plus2 = add_days_vn(req.date_base, 2) if req.date_base else ""
    return {"formatted": formatted, "words": words, "plus2_date": plus2}


@app.post("/api/generate-single/{doc_type}")
def api_generate_single(doc_type: str, record: dict[str, Any]) -> Response:
    if doc_type not in DOC_TYPES:
        raise HTTPException(status_code=400, detail=f"Loại biểu mẫu không hợp lệ: {doc_type}")
    try:
        filename, docx_bytes = generate_single_docx(record, doc_type)
        return Response(
            content=docx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers=_attachment_headers(filename),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi khi tạo file Word: {exc}") from exc


@app.post("/api/generate-zip")
def api_generate_zip(req: BatchZipRequest) -> Response:
    if not req.records:
        raise HTTPException(status_code=400, detail="Danh sách tờ khai trống.")
    try:
        zip_bytes = generate_batch_zip(req.records, selected_types=req.doc_types)
        if len(req.records) == 1:
            folder_name = get_output_filenames(req.records[0])["folder"]
            zip_filename = f"{folder_name}.zip"
        else:
            zip_filename = f"Ho_So_Giam_Dinh_Navicontrol_{len(req.records)}_Lo.zip"
        return Response(
            content=zip_bytes,
            media_type="application/zip",
            headers=_attachment_headers(zip_filename),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Lỗi khi đóng gói file ZIP: {exc}") from exc


def start_local_desktop_server(preferred_port: int = 8000) -> None:
    """Start local FastAPI server and automatically open the default web browser."""
    import socket
    import threading
    import time
    import webbrowser
    import uvicorn

    host = "127.0.0.1"
    port = preferred_port
    for candidate in range(preferred_port, preferred_port + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if sock.connect_ex((host, candidate)) != 0:
                port = candidate
                break

    url = f"http://{host}:{port}"
    print("=" * 66, flush=True)
    print("  NAVICONTROL - KHOI TAO HO SO GIAM DINH CAT NHAP KHAU", flush=True)
    print(f"  Ung dung dang chay tai: {url}", flush=True)
    print("  Trinh duyet se tu dong mo sau 1 giay...", flush=True)
    print("  (Giu cua so nay mo khi su dung. Nhan Ctrl+C de dung)", flush=True)
    print("=" * 66, flush=True)

    def _open() -> None:
        time.sleep(1.2)
        try:
            webbrowser.open(url)
        except Exception:
            pass

    threading.Thread(target=_open, daemon=True).start()
    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    start_local_desktop_server(8000)

