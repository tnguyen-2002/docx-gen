"""Vietnamese text, number, date, port, and contract utilities for ECUS5 -> Word mapping."""

from __future__ import annotations

import random
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


ACRONYMS = {"TNHH", "XNK", "CP", "MTV", "SX", "TM", "DV", "XD", "VLXD", "QT"}

PORT_MAP = {
    "VNTHC": {
        "upper": "CỬA KHẨU QUỐC TẾ THƯỜNG PHƯỚC, TỈNH ĐỒNG THÁP",
        "short_upper": "CỬA KHẨU QUỐC TẾ THƯỜNG PHƯỚC, ĐỒNG THÁP",
        "mixed": "Cửa khẩu quốc tế THƯỜNG PHƯỚC, TỈNH ĐỒNG THÁP",
        "title": "Cửa Khẩu Quốc Tế Thường Phước, Tỉnh Đồng Tháp",
    },
    "VNVXG": {
        "upper": "CỬA KHẨU QUỐC TẾ VĨNH XƯƠNG, TỈNH AN GIANG",
        "short_upper": "CỬA KHẨU QUỐC TẾ VĨNH XƯƠNG, AN GIANG",
        "mixed": "Cửa khẩu quốc tế VĨNH XƯƠNG, TỈNH AN GIANG",
        "title": "Cửa Khẩu Quốc Tế Vĩnh Xương, Tỉnh An Giang",
    },
}

COUNTRY_EN = {
    "KH": "CAMBODIA",
    "VN": "VIETNAM",
    "CN": "CHINA",
    "LA": "LAOS",
    "TH": "THAILAND",
}

COUNTRY_VN = {
    "KH": "Vương quốc Campuchia",
    "VN": "Việt Nam",
    "CN": "Trung Quốc",
    "LA": "Lào",
    "TH": "Thái Lan",
}

DIGITS_VN = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]


def nfc(text: str | None) -> str:
    """Normalize Unicode string to NFC and collapse redundant internal spaces where appropriate."""
    if text is None:
        return ""
    return unicodedata.normalize("NFC", str(text)).strip()


def clean_spaces(text: str | None) -> str:
    """Normalize NFC and collapse multiple spaces into single space."""
    return re.sub(r"\s+", " ", nfc(text)).strip()


def parse_vn_decimal(val: str | int | float | Decimal | None) -> Decimal:
    """Parse Vietnamese formatted number ('2.546,6', '1.819', '1.818,84') into Decimal."""
    if val is None or val == "":
        return Decimal("0")
    if isinstance(val, Decimal):
        return val
    if isinstance(val, (int, float)):
        return Decimal(str(val))

    s = clean_spaces(str(val))
    if not s or s == "-":
        return Decimal("0")

    # Remove unit suffix if accidentally passed
    s = re.sub(r"[^\d.,-]", "", s)
    if not s:
        return Decimal("0")

    # Distinguish VN format (dots as thousands, comma as decimal) vs standard float ('1818.84')
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    elif "." in s:
        # In ECUS5 VN format, '1.819' or '285.148.259' uses dot as thousand separator!
        parts = s.split(".")
        if len(parts) > 2 or (len(parts) == 2 and len(parts[1]) == 3):
            s = s.replace(".", "")

    try:
        return Decimal(s)
    except InvalidOperation:
        return Decimal("0")


def fmt_vn_number(val: str | int | float | Decimal | None, decimals: int = 2) -> str:
    """Format number in Vietnamese convention: '.' for thousands, ',' for decimals."""
    d = parse_vn_decimal(val)
    quant = Decimal("1") if decimals == 0 else Decimal("1." + ("0" * decimals))
    d = d.quantize(quant, rounding=ROUND_HALF_UP)

    sign = "-" if d < 0 else ""
    d = abs(d)
    s = f"{d:.{decimals}f}"
    if decimals > 0:
        int_part, dec_part = s.split(".")
    else:
        int_part, dec_part = s, ""

    # Group thousands with '.'
    groups = []
    while int_part:
        groups.append(int_part[-3:])
        int_part = int_part[:-3]
    int_fmt = ".".join(reversed(groups)) or "0"

    return f"{sign}{int_fmt},{dec_part}" if decimals > 0 else f"{sign}{int_fmt}"


def generate_default_measured_volume(declared_val: str | int | float | Decimal | None) -> Decimal:
    """Generate default measured volume strictly satisfying: declared - 1 < measured < declared."""
    kb = parse_vn_decimal(declared_val).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if kb <= Decimal("0"):
        return Decimal("0.00")
    if kb <= Decimal("1.00"):
        candidate = (kb * Decimal("0.85")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if candidate >= kb:
            candidate = max(Decimal("0.00"), kb - Decimal("0.01"))
        return candidate
    cents_deduction = Decimal(random.randint(12, 88)) / Decimal(100)
    return (kb - cents_deduction).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def is_valid_measured_volume(
    declared_val: str | int | float | Decimal | None,
    measured_val: str | int | float | Decimal | None,
) -> bool:
    """Verify strictly: max(0, declared - 1) < measured < declared."""
    kb = parse_vn_decimal(declared_val).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    td = parse_vn_decimal(measured_val).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if kb <= Decimal("0"):
        return True
    lower = max(Decimal("0.00"), kb - Decimal("1.00"))
    return lower < td < kb


def _read_triple(n: int, full_hundreds: bool) -> list[str]:
    """Read a 3-digit integer 0..999 in Vietnamese ('nghìn' / 'lẻ' convention)."""
    hundreds = n // 100
    tens = (n % 100) // 10
    ones = n % 10
    words: list[str] = []

    if hundreds > 0 or full_hundreds:
        words.extend([DIGITS_VN[hundreds], "trăm"])

    if tens == 0:
        if ones > 0:
            if hundreds > 0 or full_hundreds:
                words.append("lẻ")
            words.append(DIGITS_VN[ones])
    elif tens == 1:
        words.append("mười")
        if ones == 5:
            words.append("lăm")
        elif ones > 0:
            words.append(DIGITS_VN[ones])
    else:
        words.extend([DIGITS_VN[tens], "mươi"])
        if ones == 1:
            words.append("mốt")
        elif ones == 5:
            words.append("lăm")
        elif ones > 0:
            words.append(DIGITS_VN[ones])

    return words


def read_integer_vn(n: int) -> str:
    """Read non-negative integer in Vietnamese ('một nghìn tám trăm mười tám')."""
    if n == 0:
        return "không"
    if n < 0:
        return "âm " + read_integer_vn(-n)

    units = ["", "nghìn", "triệu", "tỷ"]
    groups: list[int] = []
    temp = n
    while temp > 0:
        groups.append(temp % 1000)
        temp //= 1000

    words: list[str] = []
    for idx in range(len(groups) - 1, -1, -1):
        grp = groups[idx]
        if grp == 0:
            continue
        full_hundreds = idx < len(groups) - 1
        words.extend(_read_triple(grp, full_hundreds))
        if units[idx]:
            words.append(units[idx])

    return " ".join(words)


def doc_so_m3_tieng_viet(val: str | int | float | Decimal | None) -> str:
    """Convert volume in m3 to Vietnamese sentence matching Navicontrol certificates.

    Examples:
        1818.84 -> 'Một nghìn tám trăm mười tám phẩy tám bốn mét khối.'
        2105.84 -> 'Hai nghìn một trăm lẻ năm phẩy tám bốn mét khối.'
        1819.00 -> 'Một nghìn tám trăm mười chín mét khối.'
    """
    d = parse_vn_decimal(val).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    s = f"{abs(d):.2f}"
    int_str, dec_str = s.split(".")
    int_words = read_integer_vn(int(int_str))

    if dec_str == "00":
        phrase = f"{int_words} mét khối."
    else:
        # Read decimal digits individually (matching 'phẩy tám bốn mét khối.')
        # Strip trailing zero only if second digit is '0' (e.g., ',80' -> 'phẩy tám mươi' or 'phẩy tám')
        dec_trimmed = dec_str.rstrip("0")
        dec_words = " ".join(DIGITS_VN[int(ch)] for ch in dec_trimmed)
        phrase = f"{int_words} phẩy {dec_words} mét khối."

    if d < 0:
        phrase = "âm " + phrase
    return phrase[0].upper() + phrase[1:]


def title_case_vn(text: str) -> str:
    """Title-case Vietnamese text properly, including words immediately following '('."""
    s = clean_spaces(text).lower()

    def _cap(match: re.Match[str]) -> str:
        ch = match.group(0)
        return ch.upper()

    # Capitalize start of string, after whitespace, or after '(' / '/'
    return re.sub(r"(?:^|(?<=[\s(/]))\w", _cap, s)


def normalize_company_upper(raw: str) -> str:
    """Return clean uppercase company name ('CÔNG TY TNHH XNK ...')."""
    return clean_spaces(raw).upper()


def normalize_company_prose(raw: str) -> str:
    """Return prose company name ('Công ty TNHH XNK Khoáng Sản Lâm Sản Hòa Bình')."""
    words = clean_spaces(raw).split(" ")
    if not words:
        return ""

    out: list[str] = []
    for i, w in enumerate(words):
        clean_w = re.sub(r"[^\w]", "", w).upper()
        if i == 0 and clean_w == "CÔNG":
            out.append("Công")
        elif i == 1 and clean_w == "TY":
            out.append("ty")
        elif clean_w in ACRONYMS:
            out.append(w.upper())
        else:
            out.append(title_case_vn(w))
    return " ".join(out)


def normalize_date_str(raw: str | None) -> str:
    """Extract and zero-pad dd/mm/yyyy from strings like '07/12/2026 15:45:30' or '20/2/2025'."""
    s = clean_spaces(raw)
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if not m:
        return s[:10] if len(s) >= 10 else s
    day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
    return f"{day:02d}/{month:02d}/{year:04d}"


def add_days_vn(date_ddmmyyyy: str, days: int = 2) -> str:
    """Add N days to a dd/mm/yyyy date string."""
    norm = normalize_date_str(date_ddmmyyyy)
    try:
        dt = datetime.strptime(norm, "%d/%m/%Y") + timedelta(days=days)
        return dt.strftime("%d/%m/%Y")
    except ValueError:
        return norm


def format_date_long_vn(date_ddmmyyyy: str) -> str:
    """Convert '07/12/2026' -> 'ngày 07 tháng 12 năm 2026'."""
    norm = normalize_date_str(date_ddmmyyyy)
    m = re.match(r"^(\d{2})/(\d{2})/(\d{4})$", norm)
    if not m:
        return norm
    return f"ngày {m.group(1)} tháng {m.group(2)} năm {m.group(3)}"


def map_port_info(u31: str | None, z31: str | None = None) -> dict[str, str]:
    """Lookup port display variants from U31 ('VNTHC', 'VNVXG') with fallback to Z31."""
    code = clean_spaces(u31).upper()
    if code in PORT_MAP:
        return PORT_MAP[code]

    z = clean_spaces(z31).upper()
    if "THUONG PHUOC" in z or "THƯỜNG PHƯỚC" in z:
        return PORT_MAP["VNTHC"]
    if "VINH XUONG" in z or "VĨNH XƯƠNG" in z:
        return PORT_MAP["VNVXG"]

    fallback_upper = z or code or "CỬA KHẨU QUỐC TẾ VĨNH XƯƠNG, TỈNH AN GIANG"
    return {
        "upper": fallback_upper,
        "short_upper": fallback_upper,
        "mixed": fallback_upper,
        "title": title_case_vn(fallback_upper),
    }


def map_country_en(code: str | None) -> str:
    c = clean_spaces(code).upper()
    return COUNTRY_EN.get(c, c or "CAMBODIA")


def map_country_vn(code: str | None) -> str:
    c = clean_spaces(code).upper()
    return COUNTRY_VN.get(c, c or "Vương quốc Campuchia")


def extract_contract_info(d64: str | None) -> tuple[str, str]:
    """Extract (so_hop_dong, ngay_hop_dong) from TKN!D64 string for both HB and TL formats.

    Supported formats:
      - HB: '07122026#&; PTTT: T/T; HĐ Số: GGD-S/TXK/2025-01-17/07/2025; PL 07 ngày 27/11/2026...'
      - TL: '06122026#&   ;PTTT: T/T; HĐSỐ: GGD-S/TTL/2025-01 ngày:20/2/2025; PL SỐ 11...'
    """
    s = clean_spaces(d64)
    if not s:
        return ("", "")

    # Pattern 1: HĐ Số: <contract> ngày[:] <dd/mm/yyyy>
    m1 = re.search(
        r"HĐ\s*S[ỐỐốo]\s*:?\s*([^\s;]+?)\s+ngày\s*:?\s*(\d{1,2}/\d{1,2}/\d{4})",
        s,
        flags=re.IGNORECASE,
    )
    if m1:
        return (m1.group(1).strip(" -;,"), normalize_date_str(m1.group(2)))

    # Pattern 2: HĐ Số: <contract>-<dd/mm/yyyy>
    m2 = re.search(
        r"HĐ\s*S[ỐỐốo]\s*:?\s*([^;]+?)[-\s]+(\d{1,2}/\d{1,2}/\d{4})",
        s,
        flags=re.IGNORECASE,
    )
    if m2:
        return (m2.group(1).strip(" -;,"), normalize_date_str(m2.group(2)))

    return ("", "")


def format_contract_combined(d64: str | None) -> str:
    """Extract and combine contract number & date into a single editable string.

    Examples:
      - HB: 'GGD-S/TXK/2025-01 ngày 17/07/2025'
      - TL: 'GGD-S/TTL/2025-01 ngày 20/02/2025'
    """
    so_hd, ngay_hd = extract_contract_info(d64)
    if so_hd and ngay_hd:
        return f"{so_hd} ngày {ngay_hd}"
    return so_hd or ""


def today_vn_ddmmyyyy() -> str:
    """Return current date in Vietnam timezone (UTC+7) formatted as dd/mm/yyyy."""
    vn_tz = timezone(timedelta(hours=7))
    return datetime.now(vn_tz).strftime("%d/%m/%Y")


def build_cert_prefix(date_ddmmyyyy: str | None = None) -> str:
    """Build certificate prefix '<YY>NK-AG' (e.g. 2026 -> '26NK-AG', 2027 -> '27NK-AG')."""
    s = clean_spaces(date_ddmmyyyy)
    m = re.search(r"(\d{4})", s)
    if m:
        yy = m.group(1)[-2:]
    else:
        yy = today_vn_ddmmyyyy()[-2:]
    return f"{yy}NK-AG"

