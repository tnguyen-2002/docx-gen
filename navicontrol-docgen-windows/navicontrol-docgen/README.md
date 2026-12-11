# Navicontrol — Hệ Thống Khởi Tạo Hồ Sơ Giám Định Cát Nhập Khẩu (Python Web App)

Ứng dụng Web bằng Python (**FastAPI + openpyxl + python-docx + pypdf**) tự động đọc dữ liệu từ các file Excel **Tờ khai hàng hóa nhập khẩu ECUS5/VNACCS** (sheet `TKN`) và sinh trọn bộ **4 biểu mẫu Word (`.docx`)** giữ nguyên 100% định dạng chuẩn của Navicontrol cho cả hai nhóm **Hòa Bình (`HB`)** và **Thắng Thắng Lợi (`TL`)**:

1. **Giấy đăng ký giám định** (`{Mã_Hồ_Sơ} - Giay Dang Ky Giam Dinh - SL-PC.docx`)
2. **Chứng thư giám định số/khối lượng** (`{Mã_Hồ_Sơ} - 01 SALAN.docx`)
3. **Chứng thư giám định phẩm chất** (`{Mã_Hồ_Sơ} - PHAM CHAT-01 SA LAN.docx`)
4. **Giấy yêu cầu phân tích mẫu** (`{Mã_Hồ_Sơ} - Yêu cầu phân tích mẫu.docx`)

---

## Cấu trúc thư mục

```text
navicontrol-docgen/
├── app.py                        # FastAPI server & các REST API xử lý Excel, PDF, xuất DOCX/ZIP
├── requirements.txt              # Danh sách thư viện Python
├── templates_docx/               # Biểu mẫu Word (.docx) gốc chuẩn Navicontrol
│   ├── hb/                       # Bộ 4 mẫu nhóm HB (Cửa khẩu Thường Phước)
│   └── tl/                       # Bộ 4 mẫu nhóm TL (Cửa khẩu Vĩnh Xương)
├── sample_data/                  # 11 file Excel tờ khai mẫu (10 HB + 1 TL) & 1 PDF Lab mẫu
├── core/
│   ├── vietnamese_utils.py       # Định dạng số VN, đọc số m³ thành chữ, chuẩn hóa tên DN, tra cửa khẩu & tách HĐ từ ô D64
│   ├── excel_parser.py           # Bộ đọc cố định tọa độ sheet TKN (tương thích 211/211 tờ khai)
│   ├── lab_pdf_parser.py         # Bộ đọc tự động phiếu kết quả thử nghiệm PDF (VILAS 1481 - 26LAB...)
│   └── docx_generator.py         # Bộ thay thế cross-run bảo toàn 100% font, in đậm/nghiêng, tab, header/footer & logo
├── static/                       # Giao diện Web (HTML5, Vanilla CSS, JavaScript)
│   ├── index.html
│   ├── index.css
│   └── app.js
└── tests/
    └── test_pipeline.py          # Kiểm thử tự động đầu-cuối trên toàn bộ file mẫu
```

## Cách chạy trên máy tính cá nhân

```bash
pip install -r requirements.txt
uvicorn app:app --host 0.0.0.0 --port 8000
```
