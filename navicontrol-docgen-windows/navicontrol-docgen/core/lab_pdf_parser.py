"""Parser for Navicontrol VILAS 1481 Lab Test Result PDF ('26LAB.../NB-VX')."""

from __future__ import annotations

import io
import re
from decimal import Decimal
from typing import Any

from pypdf import PdfReader

from core.vietnamese_utils import clean_spaces, fmt_vn_number, nfc, normalize_date_str, parse_vn_decimal


def parse_lab_pdf(pdf_bytes: bytes, filename: str = "") -> dict[str, Any]:
    """Extract sieve analysis, impurity metrics, and certificate info from VILAS 1481 PDF."""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    full_text = "\n".join(nfc(page.extract_text() or "") for page in reader.pages)

    res: dict[str, Any] = {
        "filename": filename,
        "so_yeu_cau_gd": "",
        "so_phieu_lab": "",
        "ngay_phieu_lab": "",
        "sang_5_0": "0,00",
        "sang_2_5": "",
        "sang_1_25": "",
        "sang_0_630": "",
        "sang_0_315": "",
        "sang_0_140": "",
        "sang_duoi_0_140": "100,00",
        "mo_dun_do_lon": "",
        "set_cuc": "Không có",
        "bui_bun_set": "",
        "tap_chat_huu_co": "Không thẫm hơn màu chuẩn",
        "kiem_silic": "Trong vùng cốt liệu vô hại",
        "clorua": "",
    }

    # 1. Lab report number & issue date
    m_no = re.search(r"KẾT\s+QUẢ\s+THÍ\s+NGHIỆM\s+Số\s*:\s*([^\s\n]+)", full_text, re.IGNORECASE)
    if m_no:
        res["so_phieu_lab"] = clean_spaces(m_no.group(1))

    m_date = re.search(r"KẾT\s+QUẢ\s+THÍ\s+NGHIỆM.*?Ngày\s*:\s*(\d{1,2}/\d{1,2}/\d{4})", full_text, re.IGNORECASE | re.DOTALL)
    if m_date:
        res["ngay_phieu_lab"] = normalize_date_str(m_date.group(1))

    # 2. Linked Inspection Request ID (e.g., 26NK-AG11102)
    m_req = re.search(r"(\d{2}NK-AG\d{4,6})", full_text, re.IGNORECASE)
    if m_req:
        res["so_yeu_cau_gd"] = m_req.group(1).upper()

    # 3. Cumulative sieve percentages block after 'Mô đun độ lớn'
    # In VILAS 1481 PDF layout, 'Mô đun độ lớn' is followed by 7 numbers:
    # [100,00 (<0,140), s_5_0, s_2_5, s_1_25, s_0_630, s_0_315, s_0_140]
    m_cum = re.search(
        r"Mô\s+đun\s+độ\s+lớn\s+((?:\d+,\d{2}\s+){6}\d+,\d{2})",
        full_text,
        re.IGNORECASE,
    )
    if m_cum:
        nums = re.findall(r"\d+,\d{2}", m_cum.group(1))
        if len(nums) == 7:
            res["sang_duoi_0_140"] = nums[0]
            res["sang_5_0"] = nums[1]
            res["sang_2_5"] = nums[2]
            res["sang_1_25"] = nums[3]
            res["sang_0_630"] = nums[4]
            res["sang_0_315"] = nums[5]
            res["sang_0_140"] = nums[6]
    else:
        # Fallback: compute cumulative retained % from individual sieve lines
        sieve_keys = [
            (r"1\s+5,0\s*mm\s+[\d.,]+\s+(\d+,\d{2})", "sang_5_0"),
            (r"2\s+2,5\s*mm\s+[\d.,]+\s+(\d+,\d{2})", "sang_2_5"),
            (r"3\s+1,25\s*mm\s+[\d.,]+\s+(\d+,\d{2})", "sang_1_25"),
            (r"4\s+0,630\s*mm\s+[\d.,]+\s+(\d+,\d{2})", "sang_0_630"),
            (r"5\s+0,315\s*mm\s+[\d.,]+\s+(\d+,\d{2})", "sang_0_315"),
            (r"6\s+0,140\s*mm\s+[\d.,]+\s+(\d+,\d{2})", "sang_0_140"),
        ]
        running = Decimal("0.00")
        found_any = False
        for pat, key in sieve_keys:
            m_s = re.search(pat, full_text)
            if m_s:
                found_any = True
                running += parse_vn_decimal(m_s.group(1))
                res[key] = fmt_vn_number(running, 2)
        if found_any:
            res["sang_duoi_0_140"] = "100,00"

    # 4. Fineness Modulus (Mô đun độ lớn: line like '- 1,04')
    m_mod = re.search(r"-\s+(\d+,\d{2})\b", full_text)
    if m_mod:
        res["mo_dun_do_lon"] = m_mod.group(1)

    # 5. Chloride % (4 decimal places e.g. '% 0,0053') & Silt/Clay % (2 decimal places e.g. '% 0,47')
    pct_values = re.findall(r"%\s+([^\n]+)", full_text)
    for pv in pct_values:
        pv_clean = clean_spaces(pv)
        if re.match(r"^\d+,\d{4}$", pv_clean):
            res["clorua"] = pv_clean
        elif re.match(r"^\d+,\d{2}$", pv_clean):
            res["bui_bun_set"] = pv_clean
        elif "không" in pv_clean.lower():
            res["set_cuc"] = pv_clean

    return res
