"""Precision Word (.docx) generator preserving 100% of Navicontrol OOXML formatting."""

from __future__ import annotations

import copy
import io
import os
import re
import sys
import zipfile
from decimal import Decimal
from pathlib import Path
from typing import Any

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.table import _Cell
from docx.text.paragraph import Paragraph

from core.vietnamese_utils import (
    build_cert_prefix,
    clean_spaces,
    doc_so_m3_tieng_viet,
    fmt_vn_number,
    format_date_long_vn,
    generate_default_measured_volume,
    is_valid_measured_volume,
    parse_vn_decimal,
    today_vn_ddmmyyyy,
)

BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
TEMPLATES_DIR = BASE_DIR / "templates_docx"

DOC_TYPES = ("giay_dang_ky", "chung_thu_kl", "chung_thu_pc", "yeu_cau_pt")


def replace_span_in_paragraph(paragraph: Paragraph, start: int, end: int, new_text: str) -> None:
    """Replace character range [start, end) across runs while preserving run formatting (<w:rPr>)."""
    runs = paragraph.runs
    if not runs:
        paragraph.add_run(new_text)
        return

    full = "".join(r.text for r in runs)
    start = max(0, min(start, len(full)))
    end = max(start, min(end, len(full)))

    if start == len(full):
        runs[-1].text = runs[-1].text + new_text
        return

    pos = 0
    replaced = False
    for r in runs:
        r_text = r.text
        r_len = len(r_text)
        r_start = pos
        r_end = pos + r_len
        pos = r_end

        if r_end <= start or r_start >= end:
            if not replaced and start == end == r_start:
                r.text = new_text + r_text
                replaced = True
            continue

        prefix = r_text[: max(0, start - r_start)] if r_start < start else ""
        suffix = r_text[max(0, end - r_start) :] if r_end > end else ""

        if not replaced:
            r.text = prefix + new_text + suffix
            replaced = True
        else:
            r.text = suffix


def replace_entire_paragraph_text(paragraph: Paragraph, new_text: str) -> None:
    """Replace full paragraph text while keeping first run's style and paragraph properties."""
    runs = paragraph.runs
    if not runs:
        paragraph.add_run(new_text)
        return
    full = "".join(r.text for r in runs)
    replace_span_in_paragraph(paragraph, 0, len(full), new_text)


def set_value_after_colon(paragraph: Paragraph, new_value: str) -> None:
    """Replace everything after ': <whitespace/tabs>' while preserving label style & tab alignment."""
    full = "".join(r.text for r in paragraph.runs)
    colon_idx = full.find(":")
    if colon_idx == -1:
        replace_entire_paragraph_text(paragraph, new_value)
        return

    val_start = colon_idx + 1
    while val_start < len(full) and full[val_start] in (" ", "\t"):
        val_start += 1

    # If original had no space/tab after ':', add a single space
    if val_start == colon_idx + 1:
        new_value = " " + new_value

    replace_span_in_paragraph(paragraph, val_start, len(full), new_value)


def set_volume_m3_after_colon(paragraph: Paragraph, volume_str: str) -> None:
    """Set '<volume_str> m³' after colon where 'm' is normal and '3' is Word superscript."""
    set_value_after_colon(paragraph, f"{volume_str} m")

    # Reuse existing trailing superscript run if present in the template
    val_run = None
    sup_run = None
    for r in paragraph.runs:
        if r.text.endswith(" m"):
            val_run = r
        elif val_run is not None and r.text == "" and bool(r.font.superscript):
            sup_run = r
            break

    if sup_run is not None:
        sup_run.text = "3"
    else:
        new_sup = paragraph.add_run("3")
        if val_run is not None and val_run._r.rPr is not None:
            new_sup._r.insert(0, copy.deepcopy(val_run._r.rPr))
        new_sup.font.superscript = True


def set_cell_text_preserving_style(
    cell: _Cell,
    new_text: str,
    align: WD_ALIGN_PARAGRAPH | None = None,
    template_rpr: Any | None = None,
    preserve_leading_ws: bool = False,
) -> None:
    """Set table cell text while keeping its existing run style and alignment."""
    if not cell.paragraphs:
        p = cell.add_paragraph()
    else:
        p = cell.paragraphs[0]
        # Clear any extra paragraphs in the cell if present
        for extra_p in cell.paragraphs[1:]:
            replace_entire_paragraph_text(extra_p, "")

    if align is not None:
        p.alignment = align

    full = "".join(r.text for r in p.runs)
    leading = ""
    if preserve_leading_ws:
        idx = 0
        while idx < len(full) and full[idx] == " ":
            leading += " "
            idx += 1

    if p.runs:
        replace_entire_paragraph_text(p, leading + new_text)
    else:
        run = p.add_run(leading + new_text)
        if template_rpr is not None:
            run._r.insert(0, copy.deepcopy(template_rpr))


def _normalize_record(rec: dict[str, Any], validate_volume: bool = True) -> dict[str, Any]:
    """Ensure all derived certificate numbers and formatted quantities are synchronized."""
    r = copy.deepcopy(rec)
    nhom = r.get("nhom", "HB").upper()
    if nhom not in ("HB", "TL"):
        nhom = "HB"
    r["nhom"] = nhom

    ma_ho_so = clean_spaces(str(r.get("ma_ho_so", "11426"))) or "11426"
    default_prefix = build_cert_prefix(r.get("ngay_to_khai"))
    tien_to = clean_spaces(str(r.get("tien_to_so_ct", ""))) or default_prefix
    r["ma_ho_so"] = ma_ho_so
    r["tien_to_so_ct"] = tien_to

    if not r.get("custom_cert_numbers"):
        r["so_vao_so_dk"] = f"{tien_to}{ma_ho_so}/SL-PC"
        r["so_chung_thu_sl"] = f"{tien_to}{ma_ho_so}/SL"
        r["so_chung_thu_pc"] = f"{tien_to}{ma_ho_so}/PC"
        r["so_yeu_cau_gd"] = f"{tien_to}{ma_ho_so}"
    else:
        r["so_chung_thu_pc"] = re.sub(
            r"/pc$",
            "/PC",
            clean_spaces(str(r.get("so_chung_thu_pc", f"{tien_to}{ma_ho_so}/PC"))),
            flags=re.IGNORECASE,
        )

    # Synchronize formatted volume, enforce (declared - 1 < measured < declared), & Vietnamese words
    khai_bao_dec = parse_vn_decimal(r.get("so_luong_khai_bao_m3", "0"))
    r["so_luong_khai_bao_m3"] = fmt_vn_number(khai_bao_dec, 2)

    raw_thuc_do = r.get("so_luong_thuc_do_m3")
    if raw_thuc_do is None or clean_spaces(str(raw_thuc_do)) == "":
        thuc_do_dec = generate_default_measured_volume(khai_bao_dec)
    else:
        thuc_do_dec = parse_vn_decimal(raw_thuc_do)
        if validate_volume and not is_valid_measured_volume(khai_bao_dec, thuc_do_dec):
            lower_fmt = fmt_vn_number(max(Decimal("0.00"), khai_bao_dec - Decimal("1.00")), 2)
            upper_fmt = fmt_vn_number(khai_bao_dec, 2)
            raise ValueError(
                f"Thể tích thực đo ({fmt_vn_number(thuc_do_dec, 2)} m³) phải lớn hơn {lower_fmt} "
                f"và nhỏ hơn {upper_fmt} m³."
            )

    r["so_luong_thuc_do_m3"] = fmt_vn_number(thuc_do_dec, 2)
    if not r.get("custom_bang_chu"):
        r["bang_chu_thuc_do"] = doc_so_m3_tieng_viet(thuc_do_dec)

    sl_int = int(parse_vn_decimal(r.get("so_luong_sa_lan_int", 1)) or 1)
    r["so_luong_sa_lan_pad"] = f"{sl_int:02d}"
    return r


def get_output_filenames(rec: dict[str, Any]) -> dict[str, str]:
    """Return Navicontrol-standard folder and 4 .docx filenames for HB / TL."""
    r = _normalize_record(rec, validate_volume=False)
    code = r["ma_ho_so"]
    pad = r["so_luong_sa_lan_pad"]
    nhom = r["nhom"]

    folder = f"{code}-{pad} SALAN"
    if nhom == "TL":
        return {
            "folder": folder,
            "giay_dang_ky": f"{code}-Giay Dang Ky Giam Dinh SL-PC.docx",
            "chung_thu_kl": f"{code}-{pad} SA LAN.docx",
            "chung_thu_pc": f"{code}-PHAM CHAT-{pad} SA LAN.docx",
            "yeu_cau_pt": f"{code} - Yêu cầu phân tích mẫu.docx",
        }
    return {
        "folder": folder,
        "giay_dang_ky": f"{code} - Giay Dang Ky Giam Dinh - SL-PC.docx",
        "chung_thu_kl": f"{code} - {pad} SALAN.docx",
        "chung_thu_pc": f"{code} - PHAM CHAT-{pad} SA LAN.docx",
        "yeu_cau_pt": f"{code} - Yêu cầu phân tích mẫu.docx",
    }


def _resolve_combined_contract(r: dict[str, Any]) -> str:
    """Resolve combined contract string ('GGD-S/... ngày dd/mm/yyyy'), stripping leading 'số[:]'."""
    if "hop_dong_thuong_mai" in r:
        hd_raw = clean_spaces(str(r.get("hop_dong_thuong_mai") or ""))
    else:
        so_hd = clean_spaces(str(r.get("so_hop_dong") or ""))
        ngay_hd = clean_spaces(str(r.get("ngay_hop_dong") or ""))
        hd_raw = f"{so_hd} ngày {ngay_hd}".strip() if (so_hd and ngay_hd) else so_hd
    return re.sub(r"^số\s*:?\s*", "", hd_raw, flags=re.IGNORECASE).strip()


def generate_giay_dang_ky(rec: dict[str, Any]) -> bytes:
    """Generate File ①: Giấy đăng ký giám định (.docx)."""
    r = _normalize_record(rec)
    nhom = r["nhom"]
    tpl_path = TEMPLATES_DIR / nhom.lower() / "giay_dang_ky.docx"
    doc = docx.Document(str(tpl_path))
    p = doc.paragraphs

    hd_clean = _resolve_combined_contract(r)

    if nhom == "HB":
        set_value_after_colon(p[6], r["ten_dn_upper"])
        set_value_after_colon(p[7], r["ten_hang_title"])
        set_value_after_colon(p[8], f"{r['so_to_khai']} ngày {r['ngay_to_khai']}")
        set_value_after_colon(p[9], f"{r['so_van_don']} ngày {r['ngay_hoa_don']}")
        set_value_after_colon(p[10], f"{r['so_van_don']} ngày {r['ngay_hoa_don']}")
        set_value_after_colon(p[11], f"{r['so_van_don']} ngày {r['ngay_hoa_don']}")
        set_value_after_colon(p[12], f"{r['so_luong_sa_lan_pad']} SÀ LAN")
        set_value_after_colon(p[13], r["dia_diem_xep_hang"])
        set_value_after_colon(p[14], r["dia_diem_do_hang_upper"])
        set_value_after_colon(p[15], f"NGÀY {r['ngay_to_khai']}")
        set_value_after_colon(p[16], f"{r['dia_diem_do_hang_upper']}, ")

        hd_clause = f" số {hd_clean}" if hd_clean else ""
        prose = (
            f"\t\tCăn cứ theo hợp đồng thương mại{hd_clause}; chúng tôi, {r['ten_dn_prose']}, "
            f"đề nghị Công ty Cổ Phần Giám Định Nam Việt (Navicontrol) tiến hành giám định số lượng "
            f"hàng hóa bằng phương pháp đo thể tích, lấy mẫu kiểm tra các chỉ tiêu phẩm chất theo "
            f"TCVN 7570:2006 cho lô hàng thuộc tờ khai hàng hóa xuất nhập khẩu số {r['so_to_khai']} "
            f"ngày {r['ngay_to_khai']} với các phương tiện như sau:"
        )
        replace_entire_paragraph_text(p[19], prose)
    else:
        set_value_after_colon(p[6], r["ten_dn_upper"])
        set_value_after_colon(p[7], r["ten_hang_title"])
        set_value_after_colon(p[8], f"{r['so_to_khai']} NGÀY {r['ngay_to_khai']}")
        set_value_after_colon(p[9], f"{r['so_van_don']} ngày {r['ngay_hoa_don']}")
        set_value_after_colon(p[10], f"{r['so_luong_sa_lan_pad']} SÀ LAN")
        set_value_after_colon(p[11], r["dia_diem_xep_hang"])
        set_value_after_colon(p[12], r["dia_diem_do_hang_upper"])
        set_value_after_colon(p[13], f"NGÀY {r['ngay_to_khai']}")
        set_value_after_colon(p[14], f"{r['dia_diem_do_hang_mixed']},")

        hd_clause = f" số: {hd_clean}" if hd_clean else ""
        prose = (
            f"\t\tCăn cứ theo hợp đồng thương mại{hd_clause}; chúng tôi, {r['ten_dn_prose']}, "
            f"đề nghị Công ty Cổ Phần Giám Định Nam Việt (Navicontrol) tiến hành giám định số lượng "
            f"hàng hóa bằng phương pháp đo thể tích và lấy mẫu kiểm tra phẩm chất theo "
            f"TCVN 7570:2006 cho lô hàng thuộc tờ khai hàng hóa xuất nhập khẩu số {r['so_to_khai']} "
            f"ngày {r['ngay_to_khai']} với các phương tiện như sau:"
        )
        replace_entire_paragraph_text(p[17], prose)

    # Table 0: Barge & Declared Volume
    t0 = doc.tables[0]
    preserve_ws = nhom == "TL"
    set_cell_text_preserving_style(t0.rows[1].cells[1], r["so_phuong_tien"])
    set_cell_text_preserving_style(t0.rows[1].cells[2], r["so_luong_khai_bao_m3"], preserve_leading_ws=preserve_ws)
    set_cell_text_preserving_style(t0.rows[2].cells[-1], r["so_luong_khai_bao_m3"], preserve_leading_ws=preserve_ws)

    # Table 1: Registration book entry & Date
    t1 = doc.tables[1]
    c0_paras = t1.rows[0].cells[0].paragraphs
    if len(c0_paras) >= 3:
        set_value_after_colon(c0_paras[1], r["so_vao_so_dk"])
        replace_entire_paragraph_text(c0_paras[2], f"Tp. HCM, ngày {r['ngay_to_khai']}")

    c1_paras = t1.rows[0].cells[1].paragraphs
    if len(c1_paras) >= 1:
        replace_entire_paragraph_text(c1_paras[0], f"Vĩnh Xương, {format_date_long_vn(r['ngay_to_khai'])}")

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def generate_chung_thu_kl(rec: dict[str, Any]) -> bytes:
    """Generate File ②: Chứng thư giám định số/khối lượng (.docx)."""
    r = _normalize_record(rec)
    nhom = r["nhom"]
    tpl_path = TEMPLATES_DIR / nhom.lower() / "chung_thu_kl.docx"
    doc = docx.Document(str(tpl_path))
    p = doc.paragraphs

    today_str = today_vn_ddmmyyyy()
    ngay_tao_file = clean_spaces(str(r.get("ngay_tao_chung_thu_sl") or "")) or today_str
    ngay_gd = clean_spaces(str(r.get("ngay_giam_dinh_sl") or "")) or today_str

    if nhom == "HB":
        set_value_after_colon(p[0], r["so_chung_thu_sl"])
        set_value_after_colon(p[1], ngay_tao_file)
        set_value_after_colon(p[3], r["ten_dn_upper"])
        # Preserve HB convention 'CÁT tự nhiên dùng cho bê tông và vữa (cát oxit silic)' if sand, else upper
        ten_hang_up = r["ten_hang_upper"]
        if ten_hang_up.startswith("CÁT "):
            ten_hang_hb = "CÁT " + ten_hang_up[4:].lower()
        else:
            ten_hang_hb = ten_hang_up
        set_value_after_colon(p[4], ten_hang_hb)
        set_value_after_colon(p[5], f"{r['so_to_khai']} ngày {r['ngay_to_khai']}")
        set_value_after_colon(p[6], r["so_van_don"])
        set_value_after_colon(p[7], f"{r['so_luong_sa_lan_pad']} sà lan")
        set_volume_m3_after_colon(p[8], r["so_luong_khai_bao_m3"])
        set_value_after_colon(p[9], r["dia_diem_xep_hang"])
        set_value_after_colon(p[10], r["dia_diem_do_hang_upper"])
        set_value_after_colon(p[11], f"NGÀY {ngay_gd}")
        set_value_after_colon(p[12], f"{r['dia_diem_do_hang_upper']}, ")

        prose = (
            f"\tCăn cứ theo nội dung yêu cầu của {r['ten_dn_prose']}, chúng tôi, Giám định viên thuộc "
            f"Công ty Cổ Phần Giám Định Nam Việt (Navicontrol), vào ngày {ngay_gd} đã có mặt tại "
            f"Sà lan dưới đây neo đậu tại khu vực {r['dia_diem_do_hang_title']} để tiến hành giám định "
            f"xác định số lượng hàng hóa bằng phương pháp đo thể tích."
        )
        replace_entire_paragraph_text(p[15], prose)
        set_value_after_colon(p[17], r["bang_chu_thuc_do"])
    else:
        set_value_after_colon(p[0], r["so_chung_thu_sl"])
        set_value_after_colon(p[1], ngay_tao_file)
        set_value_after_colon(p[3], r["ten_dn_upper"])

        ten_hang_up = r["ten_hang_upper"]
        if "(" in ten_hang_up:
            idx_paren = ten_hang_up.index("(")
            main_part = ten_hang_up[:idx_paren].strip()
            paren_part = ten_hang_up[idx_paren:].strip()
            set_value_after_colon(p[4], main_part)
            replace_entire_paragraph_text(p[5], f"                                             {paren_part}")
        else:
            set_value_after_colon(p[4], ten_hang_up)
            replace_entire_paragraph_text(p[5], "")

        set_value_after_colon(p[6], f"{r['so_to_khai']} ngày {r['ngay_to_khai']}")
        set_value_after_colon(p[7], r["so_van_don"])
        set_value_after_colon(p[8], f"{r['so_luong_sa_lan_pad']} sà lan")
        set_volume_m3_after_colon(p[9], r["so_luong_khai_bao_m3"])
        set_value_after_colon(p[10], r["dia_diem_xep_hang"])
        set_value_after_colon(p[11], r["dia_diem_do_hang_upper"])
        set_value_after_colon(p[12], f"NGÀY {ngay_gd}")
        set_value_after_colon(p[13], r["dia_diem_do_hang_mixed"])

        prose = (
            f"\tCăn cứ theo nội dung yêu cầu của {r['ten_dn_prose']}, chúng tôi, Giám định viên thuộc "
            f"Công ty Cổ Phần Giám Định Nam Việt (Navicontrol), vào ngày {ngay_gd} đã có mặt tại "
            f"Sà lan dưới đây neo đậu tại khu vực {r['dia_diem_do_hang_title']} để tiến hành giám định "
            f"xác định số lượng hàng hóa bằng phương pháp đo thể tích."
        )
        replace_entire_paragraph_text(p[16], prose)
        set_value_after_colon(p[18], r["bang_chu_thuc_do"])

    # Table 0: Measured Barge Volume
    t0 = doc.tables[0]
    set_cell_text_preserving_style(t0.rows[1].cells[1], r["so_phuong_tien"])
    set_cell_text_preserving_style(t0.rows[1].cells[2], r["so_luong_thuc_do_m3"])
    set_cell_text_preserving_style(t0.rows[2].cells[-1], r["so_luong_thuc_do_m3"])

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def generate_chung_thu_pc(rec: dict[str, Any]) -> bytes:
    """Generate File ③: Chứng thư giám định phẩm chất (.docx)."""
    r = _normalize_record(rec)
    nhom = r["nhom"]
    tpl_path = TEMPLATES_DIR / nhom.lower() / "chung_thu_pc.docx"
    doc = docx.Document(str(tpl_path))
    p = doc.paragraphs

    today_str = today_vn_ddmmyyyy()
    ngay_lay_mau = clean_spaces(str(r.get("ngay_lay_mau") or "")) or today_str
    ngay_ct_pc = clean_spaces(str(r.get("ngay_chung_thu_pc") or "")) or ngay_lay_mau
    lab = r.get("lab") or {}
    so_phieu_lab = clean_spaces(lab.get("so_phieu_lab", "26LAB10000/NB-VX")) or "26LAB10000/NB-VX"
    ngay_phieu_lab = clean_spaces(lab.get("ngay_phieu_lab", ngay_lay_mau)) or ngay_lay_mau

    so_ct_pc = re.sub(r"/pc$", "/PC", r["so_chung_thu_pc"], flags=re.IGNORECASE)

    set_value_after_colon(p[0], so_ct_pc)
    set_value_after_colon(p[1], ngay_ct_pc)
    set_value_after_colon(p[3], r["ten_dn_upper"])
    set_value_after_colon(p[4], r["ten_hang_upper"])
    set_value_after_colon(p[5], f"{r['so_to_khai']} ngày {r['ngay_to_khai']}")
    set_value_after_colon(p[6], r["so_van_don"])
    set_value_after_colon(p[7], f"{r['so_luong_sa_lan_pad']} sà lan")
    set_volume_m3_after_colon(p[8], r["so_luong_khai_bao_m3"])
    set_value_after_colon(p[10], r["dia_diem_xep_hang"])
    set_value_after_colon(p[11], r["dia_diem_do_hang_upper"])
    set_value_after_colon(p[12], f"NGÀY {ngay_lay_mau}")
    set_value_after_colon(p[13], r["dia_diem_do_hang_mixed"])

    prose_15 = (
        f"Căn cứ theo nội dung yêu cầu của {r['ten_dn_prose']}, chúng tôi, Giám định viên thuộc "
        f"Công ty Cổ Phần Giám Định Nam Việt (Navicontrol), vào ngày {ngay_lay_mau} đã có mặt trên "
        f"Sà lan neo đậu tại khu vực thủ tục thuộc {r['dia_diem_do_hang_title']} tiến hành lấy mẫu "
        f"đại diện của lô hàng để kiểm tra phẩm chất. Kết quả như sau:"
    )
    replace_entire_paragraph_text(p[15], prose_15)

    sa_lan_word = "Sà Lan" if nhom == "TL" else "Sà lan"
    replace_entire_paragraph_text(
        p[17],
        f"\tMẫu được lấy từ hầm hàng của {sa_lan_word} số {r['so_phuong_tien']}. "
        f"Các mẫu đại diện được trộn đều để tạo thành mẫu chung đại diện cho lô hàng.",
    )

    replace_entire_paragraph_text(
        p[20],
        f"Mẫu đại diện của lô hàng được gửi đến phòng thí nghiệm của chúng tôi (VILAS 1481) để tiến hành "
        f"phân tích các chỉ tiêu phẩm chất. Kết quả phân tích thể hiện tại phiếu kết quả thử nghiệm số "
        f"{so_phieu_lab} ngày {ngay_phieu_lab} như sau:",
    )

    set_value_after_colon(p[21], so_ct_pc)

    # Table 0: Only populate test criteria column C2 when a Lab PDF has been attached
    if r.get("lab_attached"):
        t0 = doc.tables[0]
        ref_runs = t0.rows[3].cells[2].paragraphs[0].runs
        ref_rpr = ref_runs[0]._r.rPr if ref_runs and ref_runs[0]._r.rPr is not None else None

        row_to_lab_key = [
            (3, "sang_5_0"),
            (4, "sang_2_5"),
            (5, "sang_1_25"),
            (6, "sang_0_630"),
            (7, "sang_0_315"),
            (8, "sang_0_140"),
            (9, "sang_duoi_0_140"),
            (10, "mo_dun_do_lon"),
            (12, "set_cuc"),
            (13, "bui_bun_set"),
            (14, "tap_chat_huu_co"),
            (15, "kiem_silic"),
            (16, "clorua"),
        ]
        for row_idx, key in row_to_lab_key:
            val_str = str(lab.get(key, "") or "").strip()
            set_cell_text_preserving_style(
                t0.rows[row_idx].cells[2],
                val_str,
                align=WD_ALIGN_PARAGRAPH.CENTER,
                template_rpr=ref_rpr,
            )

    set_value_after_colon(
        p[25],
        f"Lô hàng thuộc tờ khai hàng hóa xuất nhập khẩu số {r['so_to_khai']} ngày {r['ngay_to_khai']} "
        f"là Cát tự nhiên nhập khẩu từ {r['nuoc_xx_vn']}.",
    )

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def generate_yeu_cau_pt(rec: dict[str, Any]) -> bytes:
    """Generate File ④: Yêu cầu phân tích mẫu (.docx)."""
    r = _normalize_record(rec)
    nhom = r["nhom"]
    tpl_path = TEMPLATES_DIR / nhom.lower() / "yeu_cau_pt.docx"
    doc = docx.Document(str(tpl_path))
    p = doc.paragraphs

    ngay_yc = clean_spaces(str(r.get("ngay_yeu_cau_pt") or "")) or today_vn_ddmmyyyy()
    ma_mau = clean_spaces(str(r.get("ma_mau_phan_tich", "236")))
    mau_str = f"01 mẫu phân tích ({ma_mau})" if ma_mau else "01 mẫu phân tích"

    set_value_after_colon(p[5], r["ten_hang_title"])
    set_value_after_colon(p[6], r["so_yeu_cau_gd"])
    set_value_after_colon(p[7], mau_str)
    set_value_after_colon(p[8], ngay_yc)

    # P23: '\t\t\t\t\t      Tp. HCM, ngày 07 tháng 12 năm 2026'
    full_23 = "".join(run.text for run in p[23].runs)
    idx_ngay = full_23.find("ngày")
    if idx_ngay != -1:
        replace_span_in_paragraph(p[23], idx_ngay, len(full_23), format_date_long_vn(ngay_yc))
    else:
        replace_entire_paragraph_text(p[23], f"\t\t\t\t\t      Tp. HCM, {format_date_long_vn(ngay_yc)}")

    # P30: Signatory name at end ('\t\t \t...\n     \tNGUYỄN PHẠM MINH TRÍ')
    full_30 = "".join(run.text for run in p[30].runs)
    last_tab = full_30.rfind("\t")
    if last_tab != -1:
        replace_span_in_paragraph(p[30], last_tab + 1, len(full_30), r["nguoi_yeu_cau_pt"])
    else:
        replace_entire_paragraph_text(p[30], f"\t\t\t\t{r['nguoi_yeu_cau_pt']}")

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


GENERATORS = {
    "giay_dang_ky": generate_giay_dang_ky,
    "chung_thu_kl": generate_chung_thu_kl,
    "chung_thu_pc": generate_chung_thu_pc,
    "yeu_cau_pt": generate_yeu_cau_pt,
}


def generate_single_docx(rec: dict[str, Any], doc_type: str) -> tuple[str, bytes]:
    """Generate one specific Word document and return (filename, docx_bytes)."""
    if doc_type not in GENERATORS:
        raise ValueError(f"Loại tài liệu không hợp lệ: {doc_type}")
    names = get_output_filenames(rec)
    content = GENERATORS[doc_type](rec)
    return names[doc_type], content


def generate_shipment_all_docs(rec: dict[str, Any]) -> tuple[str, dict[str, bytes]]:
    """Generate all 4 Word documents for a single shipment, returning (folder_name, {filename: bytes})."""
    names = get_output_filenames(rec)
    files: dict[str, bytes] = {}
    for dt in DOC_TYPES:
        files[names[dt]] = GENERATORS[dt](rec)
    return names["folder"], files


def generate_batch_zip(records: list[dict[str, Any]], selected_types: list[str] | None = None) -> bytes:
    """Generate a ZIP archive containing folders of 4 Word files for 1 or many shipments."""
    types_to_gen = [dt for dt in (selected_types or list(DOC_TYPES)) if dt in GENERATORS]
    if not types_to_gen:
        types_to_gen = list(DOC_TYPES)

    buf = io.BytesIO()
    used_folders: set[str] = set()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for idx, rec in enumerate(records, 1):
            names = get_output_filenames(rec)
            folder = names["folder"]
            if folder in used_folders:
                so_vd = clean_spaces(rec.get("so_van_don", f"LO_{idx}"))
                folder = f"{folder}_{so_vd}"
            used_folders.add(folder)

            for dt in types_to_gen:
                fname = names[dt]
                docx_bytes = GENERATORS[dt](rec)
                arcname = f"{folder}/{fname}" if len(records) > 1 else fname
                zf.writestr(arcname, docx_bytes)

    return buf.getvalue()
