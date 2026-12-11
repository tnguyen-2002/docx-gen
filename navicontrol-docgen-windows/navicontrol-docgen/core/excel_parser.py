"""Parser for ECUS5 / VNACCS Import Customs Declaration Excel files (sheet TKN)."""

from __future__ import annotations

import io
import re
from typing import Any

import openpyxl

from core.vietnamese_utils import (
    add_days_vn,
    build_cert_prefix,
    clean_spaces,
    doc_so_m3_tieng_viet,
    extract_contract_info,
    fmt_vn_number,
    format_contract_combined,
    generate_default_measured_volume,
    map_country_en,
    map_country_vn,
    map_port_info,
    nfc,
    normalize_company_prose,
    normalize_company_upper,
    normalize_date_str,
    parse_vn_decimal,
    title_case_vn,
    today_vn_ddmmyyyy,
)


DEFAULT_STAFF = {
    "HB": {
        "giam_dinh_vien": "THANH HẢI",
        "chuc_danh_lanh_dao": "Phó Giám Đốc,",
        "ten_lanh_dao": "ÔNG MINH TRÍ",
        "nguoi_yeu_cau_pt": "NGUYỄN PHẠM MINH TRÍ",
    },
    "TL": {
        "giam_dinh_vien": "PHẠM TRUNG HIẾU",
        "chuc_danh_lanh_dao": "Giám Đốc,",
        "ten_lanh_dao": "NGUYỄN THẾ LONG",
        "nguoi_yeu_cau_pt": "LÊ HOÀNG",
    },
}

DEFAULT_LAB_BY_GROUP = {
    "HB": {
        "so_phieu_lab": "26LAB10000/NB-VX",
        "sang_5_0": "0,00",
        "sang_2_5": "",
        "sang_1_25": "",
        "sang_0_630": "",
        "sang_0_315": "",
        "sang_0_140": "",
        "sang_duoi_0_140": "100,00",
        "mo_dun_do_lon": "",
        "set_cuc": "Không có",
        "bui_bun_set": "0,50",
        "tap_chat_huu_co": "Không thẫm hơn màu chuẩn",
        "kiem_silic": "Trong vùng cốt liệu vô hại",
        "clorua": "0,0018",
    },
    "TL": {
        "so_phieu_lab": "26LAB10000/NB-VX",
        "sang_5_0": "0,00",
        "sang_2_5": "",
        "sang_1_25": "",
        "sang_0_630": "",
        "sang_0_315": "",
        "sang_0_140": "",
        "sang_duoi_0_140": "100,00",
        "mo_dun_do_lon": "",
        "set_cuc": "Không có",
        "bui_bun_set": "0,58",
        "tap_chat_huu_co": "Không thẫm hơn màu chuẩn",
        "kiem_silic": "Trong vùng cốt liệu vô hại",
        "clorua": "0,0035",
    },
}


def _cell_str(ws: Any, coord: str) -> str:
    val = ws[coord].value
    if val is None:
        return ""
    return nfc(str(val))


def detect_group(mst: str, company_upper: str, so_van_don: str, ma_do_hang: str, filename: str) -> str:
    """Classify declaration into 'HB' or 'TL' template group."""
    fn_up = filename.upper()
    if (
        mst == "1602191473"
        or "THẮNG THẮNG LỢI" in company_upper
        or so_van_don.upper().endswith("-TL")
        or fn_up.startswith("TL_")
        or ma_do_hang == "VNVXG"
    ):
        return "TL"
    return "HB"


def infer_initial_folder_code(filename: str, ac87: str, index: int = 0) -> str:
    """Infer a sensible 5-digit inspection dossier ID if present in filename, else sequential."""
    m = re.match(r"^(\d{5})\b", filename)
    if m:
        return m.group(1)
    # Default clean starting code based on 11404+ sequence
    return str(11404 + index)


def parse_ecus_excel(
    file_bytes: bytes,
    filename: str = "to_khai.xlsx",
    index: int = 0,
) -> dict[str, Any]:
    """Parse an ECUS5/VNACCS Tờ khai nhập khẩu .xlsx into a complete Shipment Record dict."""
    wb = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
    if "TKN" in wb.sheetnames:
        ws = wb["TKN"]
    else:
        ws = wb[wb.sheetnames[0]]

    so_to_khai = clean_spaces(_cell_str(ws, "E4"))
    if not so_to_khai:
        raise ValueError(f"File '{filename}' không có Số tờ khai tại ô TKN!E4 (không đúng mẫu ECUS5).")

    ma_phan_loai_kt = clean_spaces(_cell_str(ws, "I6"))
    ma_loai_hinh = clean_spaces(_cell_str(ws, "P6"))
    co_quan_hq = clean_spaces(_cell_str(ws, "L7"))
    ngay_dang_ky_raw = clean_spaces(_cell_str(ws, "G8"))
    ngay_to_khai = normalize_date_str(ngay_dang_ky_raw)

    mst_nk = clean_spaces(_cell_str(ws, "H10"))
    ten_nk_raw = _cell_str(ws, "H11")
    ten_dn_upper = normalize_company_upper(ten_nk_raw)
    ten_dn_prose = normalize_company_prose(ten_nk_raw)
    dia_chi_nk = clean_spaces(_cell_str(ws, "H14"))
    sdt_nk = clean_spaces(_cell_str(ws, "H16"))

    ten_xk = clean_spaces(_cell_str(ws, "H23"))

    so_van_don = clean_spaces(_cell_str(ws, "D31"))
    so_hoa_don_raw = clean_spaces(_cell_str(ws, "J41"))
    if not so_van_don and so_hoa_don_raw:
        so_van_don = re.sub(r"^[A-Z]\s*-\s*", "", so_hoa_don_raw).strip()

    ma_luu_kho = clean_spaces(_cell_str(ws, "U30"))
    ten_luu_kho = clean_spaces(_cell_str(ws, "Z30"))
    ma_do_hang = clean_spaces(_cell_str(ws, "U31"))
    ten_do_hang_raw = clean_spaces(_cell_str(ws, "Z31"))
    ma_xep_hang = clean_spaces(_cell_str(ws, "U32"))
    ten_xep_hang_raw = clean_spaces(_cell_str(ws, "Z32"))

    so_phuong_tien = clean_spaces(_cell_str(ws, "Z34"))
    ngay_hang_den = normalize_date_str(_cell_str(ws, "U35")) or ngay_to_khai

    so_luong_sa_lan_int = int(parse_vn_decimal(_cell_str(ws, "K36") or "1"))
    if so_luong_sa_lan_int <= 0:
        so_luong_sa_lan_int = 1
    so_luong_sa_lan_pad = f"{so_luong_sa_lan_int:02d}"

    # CRITICAL per excel_word_mapping.md Warning #1:
    # Always extract Gross Weight (TNE) from K37 and Volume (m3) from V147!
    khoi_luong_tan_dec = parse_vn_decimal(_cell_str(ws, "K37"))
    the_tich_m3_dec = parse_vn_decimal(_cell_str(ws, "V147"))

    khoi_luong_tan_fmt = fmt_vn_number(khoi_luong_tan_dec, 2)
    so_luong_khai_bao_m3 = fmt_vn_number(the_tich_m3_dec, 2)

    ngay_hoa_don = normalize_date_str(_cell_str(ws, "J43")) or ngay_to_khai
    dieu_kien_hd_raw = clean_spaces(_cell_str(ws, "J45"))
    tri_gia_usd = clean_spaces(_cell_str(ws, "P45"))
    tri_gia_tinh_thue_vnd = clean_spaces(_cell_str(ws, "J46"))
    tong_thue_gtgt_vnd = clean_spaces(_cell_str(ws, "H68"))
    so_quan_ly_nb = clean_spaces(_cell_str(ws, "AC87"))

    d64_raw = _cell_str(ws, "D64")
    so_hop_dong, ngay_hop_dong = extract_contract_info(d64_raw)
    hop_dong_thuong_mai = format_contract_combined(d64_raw)

    ma_hs = clean_spaces(_cell_str(ws, "G143"))
    mo_ta_hang_raw = clean_spaces(_cell_str(ws, "G144"))
    ten_hang_upper = mo_ta_hang_raw.upper()
    ten_hang_title = title_case_vn(mo_ta_hang_raw)

    ma_nuoc_xx = clean_spaces(_cell_str(ws, "X154")) or clean_spaces(_cell_str(ws, "H27")) or "KH"
    nuoc_xx_en = map_country_en(ma_nuoc_xx)
    nuoc_xx_vn = map_country_vn(ma_nuoc_xx)

    port_info = map_port_info(ma_do_hang, ten_do_hang_raw)
    dia_diem_xep_hang = f"{ten_xep_hang_raw}, {nuoc_xx_en}" if ten_xep_hang_raw else nuoc_xx_en

    nhom = detect_group(mst_nk, ten_dn_upper, so_van_don, ma_do_hang, filename)
    ma_ho_so = infer_initial_folder_code(filename, so_quan_ly_nb, index=index)
    tien_to = build_cert_prefix(ngay_to_khai)

    staff = DEFAULT_STAFF[nhom]
    today_str = today_vn_ddmmyyyy()
    lab_defaults = dict(DEFAULT_LAB_BY_GROUP[nhom])
    lab_defaults["ngay_phieu_lab"] = today_str

    # Default actual measured m3 strictly inside (declared - 1, declared)
    thuc_do_dec = generate_default_measured_volume(the_tich_m3_dec)
    so_luong_thuc_do_m3 = fmt_vn_number(thuc_do_dec, 2)
    bang_chu_thuc_do = doc_so_m3_tieng_viet(thuc_do_dec)

    return {
        "filename": filename,
        "nhom": nhom,
        # Dossier & Certificate numbers (external / editable)
        "tien_to_so_ct": tien_to,
        "ma_ho_so": ma_ho_so,
        "so_vao_so_dk": f"{tien_to}{ma_ho_so}/SL-PC",
        "so_chung_thu_sl": f"{tien_to}{ma_ho_so}/SL",
        "so_chung_thu_pc": f"{tien_to}{ma_ho_so}/PC",
        "so_yeu_cau_gd": f"{tien_to}{ma_ho_so}",
        # Customs declaration fields
        "so_to_khai": so_to_khai,
        "ma_phan_loai_kt": ma_phan_loai_kt,
        "ma_loai_hinh": ma_loai_hinh,
        "co_quan_hq": co_quan_hq,
        "ngay_to_khai": ngay_to_khai,
        "ngay_dang_ky_raw": ngay_dang_ky_raw,
        # Importer & Exporter
        "mst_nk": mst_nk,
        "ten_nk_raw": ten_nk_raw,
        "ten_dn_upper": ten_dn_upper,
        "ten_dn_prose": ten_dn_prose,
        "dia_chi_nk": dia_chi_nk,
        "sdt_nk": sdt_nk,
        "ten_xk": ten_xk,
        # Transport, B/L, Invoice, Contract
        "so_van_don": so_van_don,
        "so_hoa_don_raw": so_hoa_don_raw,
        "ngay_hoa_don": ngay_hoa_don,
        "hop_dong_thuong_mai": hop_dong_thuong_mai,
        "so_hop_dong": so_hop_dong,
        "ngay_hop_dong": ngay_hop_dong,
        "d64_raw": clean_spaces(d64_raw),
        "so_phuong_tien": so_phuong_tien,
        "ngay_hang_den": ngay_hang_den,
        "so_luong_sa_lan_int": so_luong_sa_lan_int,
        "so_luong_sa_lan_pad": so_luong_sa_lan_pad,
        # Locations
        "ma_luu_kho": ma_luu_kho,
        "ten_luu_kho": ten_luu_kho,
        "ma_do_hang": ma_do_hang,
        "ten_do_hang_raw": ten_do_hang_raw,
        "ten_xep_hang_raw": ten_xep_hang_raw,
        "dia_diem_xep_hang": dia_diem_xep_hang,
        "dia_diem_do_hang_upper": port_info["upper"],
        "dia_diem_do_hang_short_upper": port_info["short_upper"],
        "dia_diem_do_hang_mixed": port_info["mixed"],
        "dia_diem_do_hang_title": port_info["title"],
        "ma_nuoc_xx": ma_nuoc_xx,
        "nuoc_xx_en": nuoc_xx_en,
        "nuoc_xx_vn": nuoc_xx_vn,
        # Cargo & Quantities
        "ma_hs": ma_hs,
        "ten_hang_upper": ten_hang_upper,
        "ten_hang_title": ten_hang_title,
        "so_luong_khai_bao_m3": so_luong_khai_bao_m3,
        "khoi_luong_tan": khoi_luong_tan_fmt,
        "so_luong_thuc_do_m3": so_luong_thuc_do_m3,
        "bang_chu_thuc_do": bang_chu_thuc_do,
        # Value & Tax metadata (for preview table)
        "dieu_kien_hd_raw": dieu_kien_hd_raw,
        "tri_gia_usd": tri_gia_usd,
        "tri_gia_tinh_thue_vnd": tri_gia_tinh_thue_vnd,
        "tong_thue_gtgt_vnd": tong_thue_gtgt_vnd,
        "so_quan_ly_nb": so_quan_ly_nb,
        # Inspection Dates & Sample / Lab / Staff (external / editable)
        "ngay_tao_chung_thu_sl": today_str,
        "ngay_giam_dinh_sl": today_str,
        "ngay_lay_mau": today_str,
        "ngay_chung_thu_pc": add_days_vn(today_str, 2),
        "ngay_yeu_cau_pt": today_str,
        "ma_mau_phan_tich": "236",
        "nguoi_yeu_cau_pt": staff["nguoi_yeu_cau_pt"],
        "lab_attached": False,
        "lab": lab_defaults,
    }
