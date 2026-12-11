"""Automated end-to-end tests for ECUS5 Excel parsing, Lab PDF parsing, and 4-DOCX generation."""

from __future__ import annotations

import io
from decimal import Decimal
from pathlib import Path

import docx

from core.docx_generator import generate_batch_zip, generate_shipment_all_docs
from core.excel_parser import parse_ecus_excel
from core.lab_pdf_parser import parse_lab_pdf
from core.vietnamese_utils import (
    build_cert_prefix,
    doc_so_m3_tieng_viet,
    fmt_vn_number,
    is_valid_measured_volume,
    parse_vn_decimal,
    today_vn_ddmmyyyy,
)

BASE_DIR = Path(__file__).resolve().parent.parent
SAMPLE_DIR = BASE_DIR / "sample_data"


def extract_all_docx_text(docx_bytes: bytes) -> str:
    d = docx.Document(io.BytesIO(docx_bytes))
    parts = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            for c in row.cells:
                parts.append(c.text)
    return "\n".join(parts)


def assert_has_superscript_m3(paragraph: docx.text.paragraph.Paragraph) -> None:
    """Verify paragraph ends with 'm' (non-superscript) + '3' (superscript=True)."""
    non_empty = [r for r in paragraph.runs if r.text]
    assert len(non_empty) >= 2, f"Not enough runs in paragraph: {paragraph.text!r}"
    last_run = non_empty[-1]
    prev_run = non_empty[-2]
    assert last_run.text == "3" and bool(last_run.font.superscript) is True, (
        f"Expected superscript '3', got text={last_run.text!r}, sup={last_run.font.superscript}"
    )
    assert prev_run.text.endswith(" m") and not bool(prev_run.font.superscript), (
        f"Expected non-superscript '... m' before '3', got text={prev_run.text!r}"
    )


def run_tests() -> None:
    # 1. Vietnamese number-to-words, dynamic year prefix, and measured volume inequality tests
    assert doc_so_m3_tieng_viet("1.818,84") == "Một nghìn tám trăm mười tám phẩy tám bốn mét khối."
    assert doc_so_m3_tieng_viet("2.105,84") == "Hai nghìn một trăm lẻ năm phẩy tám bốn mét khối."
    assert doc_so_m3_tieng_viet("1.819,00") == "Một nghìn tám trăm mười chín mét khối."
    assert fmt_vn_number("1.819", 2) == "1.819,00"
    assert build_cert_prefix("07/12/2026") == "26NK-AG"
    assert build_cert_prefix("15/01/2027") == "27NK-AG"

    assert is_valid_measured_volume("1.013,00", "1.012,55") is True
    assert is_valid_measured_volume("1.013,00", "1.013,00") is False
    assert is_valid_measured_volume("1.013,00", "1.012,00") is False
    assert is_valid_measured_volume("1.013,00", "1.013,10") is False

    # 2. Lab PDF parsing test
    lab_pdf_path = SAMPLE_DIR / "26LAB10373NBVX_KET_QUA_THU_NGHIEM.pdf"
    lab_res = parse_lab_pdf(lab_pdf_path.read_bytes(), lab_pdf_path.name)
    assert lab_res["so_phieu_lab"] == "26LAB10373/NB-VX", lab_res
    assert lab_res["ngay_phieu_lab"] == "03/12/2026", lab_res

    # 3. Parse all 11 sample Excel declarations (10 HB + 1 TL)
    xlsx_files = sorted(SAMPLE_DIR.glob("*.xlsx"))
    assert len(xlsx_files) == 11, f"Expected 11 xlsx files, got {len(xlsx_files)}"

    today_str = today_vn_ddmmyyyy()
    records = []
    for idx, xp in enumerate(xlsx_files):
        rec = parse_ecus_excel(xp.read_bytes(), xp.name, index=idx)
        kb = parse_vn_decimal(rec["so_luong_khai_bao_m3"])
        td = parse_vn_decimal(rec["so_luong_thuc_do_m3"])
        assert kb - Decimal("1") < td < kb, f"Measured {td} not in ({kb - 1}, {kb})"
        assert rec["so_chung_thu_pc"].endswith("/PC"), rec["so_chung_thu_pc"]
        assert rec["ngay_giam_dinh_sl"] == today_str
        assert rec["ngay_lay_mau"] == today_str
        assert rec["ngay_yeu_cau_pt"] == today_str
        records.append(rec)

    # 4. Verify superscript m³, uppercase /PC, current dates, and strict volume enforcement on HB
    hb0 = next(r for r in records if "GG4270" in r["filename"])
    hb0["ma_ho_so"] = "11404"
    hb0["so_luong_thuc_do_m3"] = "1.907,66"
    hb0["lab"].update(lab_res)
    hb0["lab_attached"] = True

    folder_hb, docs_hb = generate_shipment_all_docs(hb0)
    assert folder_hb == "11404-01 SALAN"

    kl_hb_doc = docx.Document(io.BytesIO(docs_hb["11404 - 01 SALAN.docx"]))
    assert_has_superscript_m3(kl_hb_doc.paragraphs[8])
    assert today_str in kl_hb_doc.paragraphs[1].text
    assert f"NGÀY {today_str}" in kl_hb_doc.paragraphs[11].text

    pc_hb_doc = docx.Document(io.BytesIO(docs_hb["11404 - PHAM CHAT-01 SA LAN.docx"]))
    assert_has_superscript_m3(pc_hb_doc.paragraphs[8])
    assert "26NK-AG11404/PC" in pc_hb_doc.paragraphs[0].text
    assert "26NK-AG11404/PC" in pc_hb_doc.paragraphs[21].text
    assert "/pc" not in pc_hb_doc.paragraphs[0].text
    assert "/pc" not in pc_hb_doc.paragraphs[21].text

    # Verify invalid measured volume (>= declared or <= declared - 1) is rejected
    bad_rec = dict(hb0)
    bad_rec["so_luong_thuc_do_m3"] = "1.908,00"
    try:
        generate_shipment_all_docs(bad_rec)
        raise AssertionError("Expected ValueError when measured volume == declared volume")
    except ValueError:
        pass

    # 5. Verify superscript m³ & uppercase /PC on TL group (2027 rollover)
    tl0 = next(r for r in records if r["nhom"] == "TL")
    tl0["ma_ho_so"] = "11599"
    tl0["ngay_to_khai"] = "12/01/2027"
    tl0["tien_to_so_ct"] = ""
    tl0["so_phuong_tien"] = "PP6-9999"
    tl0["so_to_khai"] = "108899999999"
    tl0["so_van_don"] = "GG4999-2027-TL"
    tl0["so_luong_khai_bao_m3"] = "2.500,00"
    tl0["so_luong_thuc_do_m3"] = "2.499,45"

    folder_tl, docs_tl = generate_shipment_all_docs(tl0)
    kl_tl_doc = docx.Document(io.BytesIO(docs_tl["11599-01 SA LAN.docx"]))
    assert_has_superscript_m3(kl_tl_doc.paragraphs[9])

    pc_tl_doc = docx.Document(io.BytesIO(docs_tl["11599-PHAM CHAT-01 SA LAN.docx"]))
    assert_has_superscript_m3(pc_tl_doc.paragraphs[8])
    assert "27NK-AG11599/PC" in pc_tl_doc.paragraphs[0].text
    assert "27NK-AG11599/PC" in pc_tl_doc.paragraphs[21].text

    # 6. Batch ZIP test across all 11 shipments (44 Word files)
    zip_bytes = generate_batch_zip(records)
    assert len(zip_bytes) > 500_000

    print(f"ALL TESTS PASSED! Verified {len(records)} shipments -> {len(records) * 4} Word (.docx) files.")


if __name__ == "__main__":
    run_tests()
