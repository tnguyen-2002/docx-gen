/* ==========================================================================
   Navicontrol Sand Inspection Document Workbench — Frontend Logic
   ========================================================================== */

(() => {
  'use strict';

  const STAFF_DEFAULTS = {
    HB: {
      nguoi_yeu_cau_pt: 'NGUYỄN PHẠM MINH TRÍ',
      dia_diem_do_hang_upper: 'CỬA KHẨU QUỐC TẾ THƯỜNG PHƯỚC, TỈNH ĐỒNG THÁP',
      dia_diem_do_hang_mixed: 'Cửa khẩu quốc tế THƯỜNG PHƯỚC, TỈNH ĐỒNG THÁP',
      dia_diem_do_hang_title: 'Cửa Khẩu Quốc Tế Thường Phước, Tỉnh Đồng Tháp',
    },
    TL: {
      nguoi_yeu_cau_pt: 'LÊ HOÀNG',
      dia_diem_do_hang_upper: 'CỬA KHẨU QUỐC TẾ VĨNH XƯƠNG, TỈNH AN GIANG',
      dia_diem_do_hang_mixed: 'Cửa khẩu quốc tế VĨNH XƯƠNG, TỈNH AN GIANG',
      dia_diem_do_hang_title: 'Cửa Khẩu Quốc Tế Vĩnh Xương, Tỉnh An Giang',
    },
  };

  const DIGITS_VN = ['không', 'một', 'hai', 'ba', 'bốn', 'năm', 'sáu', 'bảy', 'tám', 'chín'];

  // Application State
  const state = {
    records: [],
    selectedIndex: 0,
    busy: false,
  };

  // DOM Helper
  const $ = (id) => document.getElementById(id);

  function showToast(msg, isError = false) {
    const container = $('toast-container');
    const el = document.createElement('div');
    el.className = isError ? 'toast error' : 'toast';
    el.textContent = msg;
    container.appendChild(el);
    setTimeout(() => {
      el.remove();
    }, 3800);
  }

  // Vietnamese number formatting & reading (mirrors core/vietnamese_utils.py)
  function parseVnFloat(str) {
    if (str === null || str === undefined) return 0;
    let s = String(str).trim().replace(/[^\d.,-]/g, '');
    if (!s) return 0;
    if (s.includes(',') && s.includes('.')) {
      if (s.lastIndexOf(',') > s.lastIndexOf('.')) {
        s = s.replace(/\./g, '').replace(',', '.');
      } else {
        s = s.replace(/,/g, '');
      }
    } else if (s.includes(',')) {
      s = s.replace(',', '.');
    } else if (s.includes('.')) {
      const parts = s.split('.');
      if (parts.length > 2 || (parts.length === 2 && parts[1].length === 3)) {
        s = s.replace(/\./g, '');
      }
    }
    const num = parseFloat(s);
    return Number.isFinite(num) ? num : 0;
  }

  function formatVnNumber(num, decimals = 2) {
    const fixed = Math.abs(num).toFixed(decimals);
    const [intPart, decPart] = fixed.split('.');
    const intFmt = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, '.');
    const sign = num < 0 ? '-' : '';
    return decimals > 0 ? `${sign}${intFmt},${decPart}` : `${sign}${intFmt}`;
  }

  function generateDefaultMeasuredM3(declaredNum) {
    const kb = Math.round(declaredNum * 100) / 100;
    if (kb <= 0) return 0;
    if (kb <= 1) {
      const cand = Math.round(kb * 85) / 100;
      return cand < kb ? cand : Math.max(0, Math.round((kb - 0.01) * 100) / 100);
    }
    const cents = Math.floor(Math.random() * (88 - 12 + 1)) + 12;
    return Math.round((kb - cents / 100) * 100) / 100;
  }

  function isValidMeasuredM3(declaredNum, measuredNum) {
    const kb = Math.round(declaredNum * 100) / 100;
    const td = Math.round(measuredNum * 100) / 100;
    if (kb <= 0) return true;
    const lower = Math.max(0, Math.round((kb - 1) * 100) / 100);
    return td > lower && td < kb;
  }

  function readTripleVn(n, fullHundreds) {
    const h = Math.floor(n / 100);
    const t = Math.floor((n % 100) / 10);
    const o = n % 10;
    const w = [];
    if (h > 0 || fullHundreds) {
      w.push(DIGITS_VN[h], 'trăm');
    }
    if (t === 0) {
      if (o > 0) {
        if (h > 0 || fullHundreds) w.push('lẻ');
        w.push(DIGITS_VN[o]);
      }
    } else if (t === 1) {
      w.push('mười');
      if (o === 5) w.push('lăm');
      else if (o > 0) w.push(DIGITS_VN[o]);
    } else {
      w.push(DIGITS_VN[t], 'mươi');
      if (o === 1) w.push('mốt');
      else if (o === 5) w.push('lăm');
      else if (o > 0) w.push(DIGITS_VN[o]);
    }
    return w;
  }

  function readIntVn(n) {
    if (n === 0) return 'không';
    const units = ['', 'nghìn', 'triệu', 'tỷ'];
    const groups = [];
    let temp = Math.floor(Math.abs(n));
    while (temp > 0) {
      groups.push(temp % 1000);
      temp = Math.floor(temp / 1000);
    }
    const words = [];
    for (let i = groups.length - 1; i >= 0; i--) {
      if (groups[i] === 0) continue;
      const fullH = i < groups.length - 1;
      words.push(...readTripleVn(groups[i], fullH));
      if (units[i]) words.push(units[i]);
    }
    return words.join(' ');
  }

  function readVolumeM3Vn(valStr) {
    const num = parseVnFloat(valStr);
    const fixed = Math.abs(num).toFixed(2);
    const [intStr, decStr] = fixed.split('.');
    const intWords = readIntVn(parseInt(intStr, 10));
    let phrase;
    if (decStr === '00') {
      phrase = `${intWords} mét khối.`;
    } else {
      const trimmed = decStr.replace(/0+$/, '');
      const decWords = trimmed
        .split('')
        .map((ch) => DIGITS_VN[parseInt(ch, 10)])
        .join(' ');
      phrase = `${intWords} phẩy ${decWords} mét khối.`;
    }
    return phrase.charAt(0).toUpperCase() + phrase.slice(1);
  }

  function getTodayDdMmYyyy() {
    const now = new Date();
    const dd = String(now.getDate()).padStart(2, '0');
    const mm = String(now.getMonth() + 1).padStart(2, '0');
    const yyyy = String(now.getFullYear());
    return `${dd}/${mm}/${yyyy}`;
  }

  function addDaysDdMmYyyy(dateStr, days = 2) {
    const m = String(dateStr || '').match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
    if (!m) return dateStr;
    const dt = new Date(parseInt(m[3], 10), parseInt(m[2], 10) - 1, parseInt(m[1], 10));
    dt.setDate(dt.getDate() + days);
    const dd = String(dt.getDate()).padStart(2, '0');
    const mm = String(dt.getMonth() + 1).padStart(2, '0');
    const yyyy = String(dt.getFullYear());
    return `${dd}/${mm}/${yyyy}`;
  }

  function buildCertPrefix(dateStr) {
    const m = String(dateStr || '').match(/(\d{4})/);
    const yy = m ? m[1].slice(-2) : String(new Date().getFullYear()).slice(-2);
    return `${yy}NK-AG`;
  }

  function syncDerivedCertNumbers(rec) {
    const defaultPrefix = buildCertPrefix(rec.ngay_to_khai);
    const prefix = (rec.tien_to_so_ct || defaultPrefix).trim();
    const code = (rec.ma_ho_so || '11404').trim();
    rec.tien_to_so_ct = prefix;
    rec.so_vao_so_dk = `${prefix}${code}/SL-PC`;
    rec.so_chung_thu_sl = `${prefix}${code}/SL`;
    rec.so_chung_thu_pc = `${prefix}${code}/PC`;
    rec.so_yeu_cau_gd = `${prefix}${code}`;
  }

  function prepareIncomingRecord(rec) {
    const today = getTodayDdMmYyyy();
    rec.tien_to_so_ct = rec.tien_to_so_ct || buildCertPrefix(rec.ngay_to_khai);
    if (!rec.hop_dong_thuong_mai && rec.so_hop_dong) {
      rec.hop_dong_thuong_mai = rec.ngay_hop_dong
        ? `${rec.so_hop_dong} ngày ${rec.ngay_hop_dong}`
        : rec.so_hop_dong;
    }

    // Ensure measured volume strictly satisfies: declared - 1 < measured < declared
    const kb = parseVnFloat(rec.so_luong_khai_bao_m3);
    const td = parseVnFloat(rec.so_luong_thuc_do_m3);
    if (!rec.so_luong_thuc_do_m3 || !isValidMeasuredM3(kb, td)) {
      const validTd = generateDefaultMeasuredM3(kb);
      rec.so_luong_thuc_do_m3 = formatVnNumber(validTd, 2);
      rec.bang_chu_thuc_do = readVolumeM3Vn(rec.so_luong_thuc_do_m3);
    }

    // Set SL inspection date = PC sampling date = Analysis request date = Today
    rec.ngay_tao_chung_thu_sl = today;
    rec.ngay_giam_dinh_sl = today;
    rec.ngay_lay_mau = today;
    rec.ngay_yeu_cau_pt = today;
    rec.ngay_chung_thu_pc = addDaysDdMmYyyy(today, 2);

    rec.custom_ngay_tao_sl = false;
    rec.custom_ngay_ct_pc = false;
    rec.custom_tien_to = false;
    syncDerivedCertNumbers(rec);
    return rec;
  }

  function toTitleCaseSimple(str) {
    return String(str || '')
      .toLowerCase()
      .replace(/(?:^|[\s(/])\S/g, (ch) => ch.toUpperCase());
  }

  function updateVolumeValidationUI(rec) {
    const inputEl = $('f-kl-thuc-do-m3');
    const hintEl = $('vol-range-hint');
    if (!inputEl || !hintEl || !rec) return true;

    const kb = parseVnFloat(rec.so_luong_khai_bao_m3);
    const td = parseVnFloat(rec.so_luong_thuc_do_m3);
    const lowerFmt = formatVnNumber(Math.max(0, kb - 1), 2);
    const upperFmt = formatVnNumber(kb, 2);
    const rawTrimmed = String(rec.so_luong_thuc_do_m3 || '').trim();
    const valid = rawTrimmed !== '' && isValidMeasuredM3(kb, td);

    inputEl.classList.toggle('is-invalid', !valid);
    hintEl.classList.toggle('error', !valid);
    hintEl.textContent = valid
      ? `Hợp lệ (${lowerFmt} < Thực đo < ${upperFmt})`
      : `Bắt buộc: ${lowerFmt} < Thực đo < ${upperFmt} m³`;
    return valid;
  }

  // Render Master-Detail UI
  function updateVisibility() {
    const hasRecords = state.records.length > 0;
    $('empty-overview').classList.toggle('hidden', hasRecords);
    $('batch-toolbar').classList.toggle('hidden', !hasRecords);
    $('workbench').classList.toggle('hidden', !hasRecords);
    $('btn-clear-all').classList.toggle('hidden', !hasRecords);
    $('intake-dropzone').classList.toggle('compact', hasRecords);
    $('btn-export-all-zip').disabled = !hasRecords || state.busy;
  }

  function renderShipmentList() {
    const container = $('shipment-list-container');
    $('shipment-count-badge').textContent = `${state.records.length} lô`;
    container.innerHTML = '';

    state.records.forEach((rec, idx) => {
      const item = document.createElement('div');
      item.className = idx === state.selectedIndex ? 'shipment-item active' : 'shipment-item';
      item.addEventListener('click', () => {
        state.selectedIndex = idx;
        renderShipmentList();
        renderActiveEditor();
      });

      const nhom = (rec.nhom || 'HB').toUpperCase();
      const groupClass = nhom === 'TL' ? 'tl' : 'hb';
      const labBadgeClass = rec.lab_attached ? 'attached' : 'draft';
      const labBadgeText = rec.lab_attached ? 'Đã gắn PDF Lab' : 'Chưa gắn PDF Lab';

      item.innerHTML = `
        <div class="shipment-row-top">
          <div class="shipment-id-cluster">
            <span class="dossier-code-pill">${escapeHtml(rec.ma_ho_so)}</span>
            <span class="group-tag ${groupClass}">${nhom}</span>
            <span class="lab-pill ${labBadgeClass}">${labBadgeText}</span>
          </div>
          <div class="row-mini-actions">
            <button type="button" class="icon-btn" data-action="zip" title="Tải ZIP 4 file lô này">⬇ ZIP</button>
            <button type="button" class="icon-btn danger" data-action="remove" title="Xóa lô này">✕</button>
          </div>
        </div>
        <div class="shipment-row-mid">
          <span class="mono">${escapeHtml(rec.so_van_don || rec.so_to_khai)}</span>
          <span class="mono">${escapeHtml(rec.so_phuong_tien || '—')}</span>
        </div>
        <div class="shipment-row-bot">
          <span>TK: <span class="mono">${escapeHtml(rec.so_to_khai)}</span> (${escapeHtml(rec.ngay_to_khai)})</span>
          <span class="mono">${escapeHtml(rec.so_luong_thuc_do_m3)} m³</span>
        </div>
      `;

      const zipBtn = item.querySelector('[data-action="zip"]');
      zipBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        downloadZip([rec]);
      });

      const rmBtn = item.querySelector('[data-action="remove"]');
      rmBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        state.records.splice(idx, 1);
        if (state.selectedIndex >= state.records.length) {
          state.selectedIndex = Math.max(0, state.records.length - 1);
        }
        updateVisibility();
        if (state.records.length > 0) {
          renderShipmentList();
          renderActiveEditor();
        }
      });

      container.appendChild(item);
    });
  }

  function renderActiveEditor() {
    if (!state.records.length) return;
    const rec = state.records[state.selectedIndex];
    if (!rec) return;

    syncDerivedCertNumbers(rec);

    const nhom = (rec.nhom || 'HB').toUpperCase();
    const pad = rec.so_luong_sa_lan_pad || '01';
    $('active-folder-title').textContent = `${rec.ma_ho_so}-${pad} SALAN`;
    const badge = $('active-group-badge');
    badge.className = nhom === 'TL' ? 'group-tag tl' : 'group-tag hb';
    badge.textContent = nhom === 'TL' ? 'TL · VĨNH XƯƠNG' : 'HB · THƯỜNG PHƯỚC';
    $('active-source-meta').textContent = `File nguồn: ${rec.filename} | MST: ${rec.mst_nk || '—'} | Tờ khai: ${rec.so_to_khai}`;

    // Section 1 fields
    $('f-ma-ho-so').value = rec.ma_ho_so || '';
    $('f-tien-to').value = rec.tien_to_so_ct || buildCertPrefix(rec.ngay_to_khai);
    $('f-nhom').value = nhom;
    $('f-so-phuong-tien').value = rec.so_phuong_tien || '';
    $('f-so-to-khai').value = rec.so_to_khai || '';
    $('f-ngay-to-khai').value = rec.ngay_to_khai || '';
    $('f-so-van-don').value = rec.so_van_don || '';
    $('f-ngay-hoa-don').value = rec.ngay_hoa_don || '';
    $('f-ten-dn-upper').value = rec.ten_dn_upper || '';
    $('f-ten-dn-prose').value = rec.ten_dn_prose || '';
    $('f-hop-dong').value = rec.hop_dong_thuong_mai || '';
    $('f-ten-hang-upper').value = rec.ten_hang_upper || '';
    $('f-dia-diem-xep-hang').value = rec.dia_diem_xep_hang || '';
    $('f-dia-diem-do-hang-upper').value = rec.dia_diem_do_hang_upper || '';

    updateCertPreviewStrip(rec);

    // Section 2 fields
    const today = getTodayDdMmYyyy();
    $('f-kl-khai-bao-m3').value = rec.so_luong_khai_bao_m3 || '';
    $('f-khoi-luong-tan').value = rec.khoi_luong_tan || '';
    $('f-kl-thuc-do-m3').value = rec.so_luong_thuc_do_m3 || '';
    $('f-ma-mau-pt').value = rec.ma_mau_phan_tich || '';
    $('f-bang-chu-thuc-do').value = rec.bang_chu_thuc_do || '';
    $('f-nguoi-yc-pt').value = rec.nguoi_yeu_cau_pt || '';
    $('f-ngay-tao-ct-sl').value = rec.ngay_tao_chung_thu_sl || today;
    $('f-ngay-gd-sl').value = rec.ngay_giam_dinh_sl || today;
    $('f-ngay-lay-mau').value = rec.ngay_lay_mau || today;
    $('f-ngay-ct-pc').value = rec.ngay_chung_thu_pc || addDaysDdMmYyyy(today, 2);
    $('f-ngay-yc-pt').value = rec.ngay_yeu_cau_pt || today;

    updateVolumeValidationUI(rec);

    // Section 3 Lab certificate fields
    const lab = rec.lab || {};
    $('f-lab-so-phieu').value = lab.so_phieu_lab || '';
    $('f-lab-ngay-phieu').value = lab.ngay_phieu_lab || '';
  }

  function updateCertPreviewStrip(rec) {
    $('prev-so-dk').textContent = rec.so_vao_so_dk;
    $('prev-so-sl').textContent = rec.so_chung_thu_sl;
    $('prev-so-pc').textContent = rec.so_chung_thu_pc;
    $('prev-so-yc').textContent = rec.so_yeu_cau_gd;
  }

  function escapeHtml(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  // Bind Editor Inputs back to Active Record
  function bindEditorInputs() {
    const bindText = (id, key, afterChange) => {
      $(id).addEventListener('input', (e) => {
        const rec = state.records[state.selectedIndex];
        if (!rec) return;
        rec[key] = e.target.value;
        if (afterChange) afterChange(rec, e.target.value);
      });
    };

    bindText('f-ma-ho-so', 'ma_ho_so', (rec) => {
      syncDerivedCertNumbers(rec);
      $('active-folder-title').textContent = `${rec.ma_ho_so}-${rec.so_luong_sa_lan_pad || '01'} SALAN`;
      updateCertPreviewStrip(rec);
      renderShipmentList();
    });

    bindText('f-tien-to', 'tien_to_so_ct', (rec, val) => {
      rec.custom_tien_to = Boolean(val.trim()) && !/^\d{2}NK-AG$/i.test(val.trim());
      syncDerivedCertNumbers(rec);
      updateCertPreviewStrip(rec);
    });

    $('f-nhom').addEventListener('change', (e) => {
      const rec = state.records[state.selectedIndex];
      if (!rec) return;
      const newNhom = e.target.value;
      rec.nhom = newNhom;
      const preset = STAFF_DEFAULTS[newNhom];
      if (preset) {
        rec.nguoi_yeu_cau_pt = preset.nguoi_yeu_cau_pt;
      }
      renderShipmentList();
      renderActiveEditor();
    });

    bindText('f-so-phuong-tien', 'so_phuong_tien', () => renderShipmentList());
    bindText('f-so-to-khai', 'so_to_khai', () => renderShipmentList());
    bindText('f-ngay-to-khai', 'ngay_to_khai', (rec, val) => {
      if (!rec.custom_tien_to) {
        rec.tien_to_so_ct = buildCertPrefix(val);
        $('f-tien-to').value = rec.tien_to_so_ct;
        syncDerivedCertNumbers(rec);
        updateCertPreviewStrip(rec);
      }
      renderShipmentList();
    });
    bindText('f-so-van-don', 'so_van_don', () => renderShipmentList());
    bindText('f-ngay-hoa-don', 'ngay_hoa_don');
    bindText('f-ten-dn-upper', 'ten_dn_upper');
    bindText('f-ten-dn-prose', 'ten_dn_prose');
    bindText('f-hop-dong', 'hop_dong_thuong_mai');
    bindText('f-ten-hang-upper', 'ten_hang_upper', (rec, val) => {
      rec.ten_hang_title = toTitleCaseSimple(val);
    });
    bindText('f-dia-diem-xep-hang', 'dia_diem_xep_hang');
    bindText('f-dia-diem-do-hang-upper', 'dia_diem_do_hang_upper', (rec, val) => {
      rec.dia_diem_do_hang_title = toTitleCaseSimple(val);
      rec.dia_diem_do_hang_mixed = val.replace(/^CỬA KHẨU QUỐC TẾ/i, 'Cửa khẩu quốc tế');
    });

    bindText('f-kl-khai-bao-m3', 'so_luong_khai_bao_m3', (rec) => {
      updateVolumeValidationUI(rec);
    });

    $('f-kl-khai-bao-m3').addEventListener('blur', (e) => {
      const rec = state.records[state.selectedIndex];
      if (!rec) return;
      const kb = parseVnFloat(e.target.value);
      rec.so_luong_khai_bao_m3 = formatVnNumber(kb, 2);
      e.target.value = rec.so_luong_khai_bao_m3;

      const td = parseVnFloat(rec.so_luong_thuc_do_m3);
      if (!isValidMeasuredM3(kb, td)) {
        const autoTd = generateDefaultMeasuredM3(kb);
        rec.so_luong_thuc_do_m3 = formatVnNumber(autoTd, 2);
        $('f-kl-thuc-do-m3').value = rec.so_luong_thuc_do_m3;
        rec.custom_bang_chu = false;
        rec.bang_chu_thuc_do = readVolumeM3Vn(rec.so_luong_thuc_do_m3);
        $('f-bang-chu-thuc-do').value = rec.bang_chu_thuc_do;
      }
      updateVolumeValidationUI(rec);
      renderShipmentList();
    });

    $('f-kl-thuc-do-m3').addEventListener('input', (e) => {
      const rec = state.records[state.selectedIndex];
      if (!rec) return;
      rec.so_luong_thuc_do_m3 = e.target.value;
      rec.custom_bang_chu = false;
      rec.bang_chu_thuc_do = readVolumeM3Vn(e.target.value);
      $('f-bang-chu-thuc-do').value = rec.bang_chu_thuc_do;
      updateVolumeValidationUI(rec);
      renderShipmentList();
    });

    $('f-kl-thuc-do-m3').addEventListener('blur', (e) => {
      const rec = state.records[state.selectedIndex];
      if (!rec) return;
      const kb = parseVnFloat(rec.so_luong_khai_bao_m3);
      const raw = String(e.target.value || '').trim();
      let tdNum = raw === '' ? generateDefaultMeasuredM3(kb) : parseVnFloat(raw);
      const fmt = formatVnNumber(tdNum, 2);
      rec.so_luong_thuc_do_m3 = fmt;
      e.target.value = fmt;
      if (!rec.custom_bang_chu) {
        rec.bang_chu_thuc_do = readVolumeM3Vn(fmt);
        $('f-bang-chu-thuc-do').value = rec.bang_chu_thuc_do;
      }
      const valid = updateVolumeValidationUI(rec);
      if (!valid) {
        const lowerFmt = formatVnNumber(Math.max(0, kb - 1), 2);
        const upperFmt = formatVnNumber(kb, 2);
        showToast(
          `Thể tích thực đo phải lớn hơn ${lowerFmt} và nhỏ hơn ${upperFmt} m³.`,
          true
        );
      }
      renderShipmentList();
    });

    $('f-bang-chu-thuc-do').addEventListener('input', (e) => {
      const rec = state.records[state.selectedIndex];
      if (!rec) return;
      rec.bang_chu_thuc_do = e.target.value;
      rec.custom_bang_chu = true;
    });

    bindText('f-ma-mau-pt', 'ma_mau_phan_tich');
    bindText('f-nguoi-yc-pt', 'nguoi_yeu_cau_pt');
    bindText('f-ngay-tao-ct-sl', 'ngay_tao_chung_thu_sl', (rec, val) => {
      rec.custom_ngay_tao_sl = Boolean(val.trim());
    });
    bindText('f-ngay-gd-sl', 'ngay_giam_dinh_sl');
    bindText('f-ngay-lay-mau', 'ngay_lay_mau', (rec, val) => {
      if (!rec.custom_ngay_ct_pc && /^\d{1,2}\/\d{1,2}\/\d{4}$/.test(val.trim())) {
        rec.ngay_chung_thu_pc = addDaysDdMmYyyy(val.trim(), 2);
        $('f-ngay-ct-pc').value = rec.ngay_chung_thu_pc;
      }
    });
    bindText('f-ngay-ct-pc', 'ngay_chung_thu_pc', (rec, val) => {
      rec.custom_ngay_ct_pc = Boolean(val.trim());
    });
    bindText('f-ngay-yc-pt', 'ngay_yeu_cau_pt');

    // Lab certificate bindings
    const bindLab = (id, labKey) => {
      $(id).addEventListener('input', (e) => {
        const rec = state.records[state.selectedIndex];
        if (!rec) return;
        if (!rec.lab) rec.lab = {};
        rec.lab[labKey] = e.target.value;
      });
    };

    bindLab('f-lab-so-phieu', 'so_phieu_lab');
    bindLab('f-lab-ngay-phieu', 'ngay_phieu_lab');
  }

  // Upload & Parse Excel / PDF files
  async function handleFilesSelected(fileList) {
    if (!fileList || !fileList.length) return;
    const excelFiles = [];
    const pdfFiles = [];

    Array.from(fileList).forEach((f) => {
      const low = f.name.toLowerCase();
      if (low.endsWith('.xlsx')) excelFiles.push(f);
      else if (low.endsWith('.pdf')) pdfFiles.push(f);
    });

    if (!excelFiles.length && !pdfFiles.length) {
      showToast('Vui lòng chọn file Excel tờ khai (.xlsx) hoặc PDF thử nghiệm (.pdf).', true);
      return;
    }

    state.busy = true;
    updateVisibility();

    try {
      if (excelFiles.length > 0) {
        const fd = new FormData();
        excelFiles.forEach((f) => fd.append('files', f));
        const res = await fetch(`/api/parse-excel?start_index=${state.records.length}`, {
          method: 'POST',
          body: fd,
        });
        if (!res.ok) throw new Error('Không thể đọc file Excel.');
        const data = await res.json();
        if (data.records && data.records.length) {
          const prevLen = state.records.length;
          const prepared = data.records.map((r) => prepareIncomingRecord(r));
          state.records.push(...prepared);
          if (prevLen === 0) {
            state.selectedIndex = 0;
            $('batch-prefix-input').value = prepared[0].tien_to_so_ct || buildCertPrefix();
          }
          showToast(`Đã trích xuất thành công ${data.records.length} tờ khai Excel.`);
        }
        if (data.errors && data.errors.length) {
          data.errors.forEach((err) => showToast(`${err.filename}: ${err.error}`, true));
        }
      }

      for (const pf of pdfFiles) {
        await attachLabPdfFile(pf);
      }
    } catch (err) {
      showToast(err.message || 'Lỗi xử lý file tải lên.', true);
    } finally {
      state.busy = false;
      updateVisibility();
      if (state.records.length > 0) {
        renderShipmentList();
        renderActiveEditor();
      }
    }
  }

  async function attachLabPdfFile(pdfFile) {
    const fd = new FormData();
    fd.append('file', pdfFile);
    const res = await fetch('/api/parse-lab-pdf', { method: 'POST', body: fd });
    if (!res.ok) {
      const errJson = await res.json().catch(() => ({}));
      throw new Error(errJson.detail || `Không đọc được PDF ${pdfFile.name}`);
    }
    const { lab } = await res.json();
    applyLabResultToMatchingOrActive(lab);
  }

  function applyLabResultToMatchingOrActive(lab) {
    if (!state.records.length) {
      showToast('Hãy nạp tờ khai Excel trước khi đính kèm PDF kết quả thử nghiệm.', true);
      return;
    }
    let target = null;
    if (lab.so_yeu_cau_gd) {
      target = state.records.find(
        (r) => (r.so_yeu_cau_gd || '').toUpperCase() === lab.so_yeu_cau_gd.toUpperCase()
      );
    }
    if (!target) {
      target = state.records[state.selectedIndex];
    }
    target.lab = { ...target.lab, ...lab };
    target.lab_attached = true;
    renderShipmentList();
    renderActiveEditor();
    showToast(`Đã nạp phiếu thử nghiệm ${lab.so_phieu_lab || 'VILAS 1481'} vào hồ sơ ${target.ma_ho_so}.`);
  }

  // Download Single Word (.docx) or Batch (.zip)
  function triggerBlobDownload(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1500);
  }

  function extractFilenameFromHeaders(headers, fallback) {
    const cd = headers.get('Content-Disposition') || '';
    const utf8Match = cd.match(/filename\*=UTF-8''([^;]+)/i);
    if (utf8Match && utf8Match[1]) {
      try {
        return decodeURIComponent(utf8Match[1]);
      } catch (_) {
        /* ignore */
      }
    }
    const asciiMatch = cd.match(/filename="([^"]+)"/i);
    if (asciiMatch && asciiMatch[1]) return asciiMatch[1];
    return fallback;
  }

  function stampCreationDateIfAuto(rec) {
    if (!rec.custom_ngay_tao_sl) {
      rec.ngay_tao_chung_thu_sl = getTodayDdMmYyyy();
      if (state.records[state.selectedIndex] === rec && $('f-ngay-tao-ct-sl')) {
        $('f-ngay-tao-ct-sl').value = rec.ngay_tao_chung_thu_sl;
      }
    }
  }

  function ensureValidVolumesBeforeExport(recordsSubset) {
    for (const rec of recordsSubset) {
      const kb = parseVnFloat(rec.so_luong_khai_bao_m3);
      const td = parseVnFloat(rec.so_luong_thuc_do_m3);
      const rawTrimmed = String(rec.so_luong_thuc_do_m3 || '').trim();
      if (rawTrimmed === '' || !isValidMeasuredM3(kb, td)) {
        const idx = state.records.indexOf(rec);
        if (idx !== -1) {
          state.selectedIndex = idx;
          renderShipmentList();
          renderActiveEditor();
          $('f-kl-thuc-do-m3').focus();
        }
        const lowerFmt = formatVnNumber(Math.max(0, kb - 1), 2);
        const upperFmt = formatVnNumber(kb, 2);
        showToast(
          `Hồ sơ ${rec.ma_ho_so}: Thể tích thực đo phải lớn hơn ${lowerFmt} và nhỏ hơn ${upperFmt} m³.`,
          true
        );
        return false;
      }
    }
    return true;
  }

  async function downloadSingleDoc(docType) {
    const rec = state.records[state.selectedIndex];
    if (!rec) return;
    if (!ensureValidVolumesBeforeExport([rec])) return;
    stampCreationDateIfAuto(rec);
    try {
      const res = await fetch(`/api/generate-single/${docType}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(rec),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Lỗi xuất file Word.');
      }
      const blob = await res.blob();
      const fname = extractFilenameFromHeaders(res.headers, `${rec.ma_ho_so}_${docType}.docx`);
      triggerBlobDownload(blob, fname);
      showToast(`Đã xuất file Word: ${fname}`);
    } catch (err) {
      showToast(err.message, true);
    }
  }

  function getSelectedDocTypes() {
    const ids = ['chk-doc-gdk', 'chk-doc-ctkl', 'chk-doc-ctpc', 'chk-doc-ycpt'];
    const selected = ids.filter((id) => $(id).checked).map((id) => $(id).value);
    return selected.length ? selected : ['giay_dang_ky', 'chung_thu_kl', 'chung_thu_pc', 'yeu_cau_pt'];
  }

  async function downloadZip(recordsSubset) {
    if (!recordsSubset || !recordsSubset.length) return;
    if (!ensureValidVolumesBeforeExport(recordsSubset)) return;
    recordsSubset.forEach((r) => stampCreationDateIfAuto(r));
    const docTypes = getSelectedDocTypes();
    state.busy = true;
    updateVisibility();
    try {
      const res = await fetch('/api/generate-zip', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ records: recordsSubset, doc_types: docTypes }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Lỗi tạo gói ZIP.');
      }
      const blob = await res.blob();
      const fallback =
        recordsSubset.length === 1
          ? `${recordsSubset[0].ma_ho_so}-01 SALAN.zip`
          : `Ho_So_Navicontrol_${recordsSubset.length}_Lo.zip`;
      const fname = extractFilenameFromHeaders(res.headers, fallback);
      triggerBlobDownload(blob, fname);
      showToast(`Đã xuất thành công ${recordsSubset.length * docTypes.length} file Word trong ${fname}.`);
    } catch (err) {
      showToast(err.message, true);
    } finally {
      state.busy = false;
      updateVisibility();
    }
  }

  // Batch Helpers
  function applyBatchSequentialCodes() {
    if (!state.records.length) return;
    const rawPrefix = ($('batch-prefix-input').value || '').trim();
    const startRaw = ($('batch-start-code').value || '11404').trim();
    const startNum = parseInt(startRaw, 10);
    if (!Number.isFinite(startNum)) {
      showToast('Mã hồ sơ bắt đầu phải là số nguyên (ví dụ: 11404).', true);
      return;
    }
    const width = startRaw.length;
    state.records.forEach((rec, idx) => {
      rec.tien_to_so_ct = rawPrefix || buildCertPrefix(rec.ngay_to_khai);
      rec.ma_ho_so = String(startNum + idx).padStart(width, '0');
      syncDerivedCertNumbers(rec);
    });
    renderShipmentList();
    renderActiveEditor();
    showToast(`Đã đánh mã hồ sơ liên tiếp từ ${startRaw} cho ${state.records.length} lô.`);
  }

  // Wire up Event Listeners
  function init() {
    bindEditorInputs();

    const triggerExcelPicker = () => {
      $('input-excel-files').value = '';
      $('input-excel-files').click();
    };

    $('btn-trigger-upload').addEventListener('click', triggerExcelPicker);
    $('btn-dropzone-select').addEventListener('click', triggerExcelPicker);
    $('input-excel-files').addEventListener('change', (e) => handleFilesSelected(e.target.files));

    $('btn-clear-all').addEventListener('click', () => {
      state.records = [];
      state.selectedIndex = 0;
      updateVisibility();
    });

    // Drag and Drop on Dropzone
    const dz = $('intake-dropzone');
    ['dragenter', 'dragover'].forEach((evt) => {
      dz.addEventListener(evt, (e) => {
        e.preventDefault();
        dz.classList.add('drag-over');
      });
    });
    ['dragleave', 'drop'].forEach((evt) => {
      dz.addEventListener(evt, (e) => {
        e.preventDefault();
        dz.classList.remove('drag-over');
      });
    });
    dz.addEventListener('drop', (e) => {
      if (e.dataTransfer && e.dataTransfer.files) {
        handleFilesSelected(e.dataTransfer.files);
      }
    });

    // Batch actions
    $('btn-apply-batch-code').addEventListener('click', applyBatchSequentialCodes);

    // Lab PDF upload
    $('btn-upload-lab-pdf').addEventListener('click', () => {
      $('input-lab-pdf').value = '';
      $('input-lab-pdf').click();
    });
    $('input-lab-pdf').addEventListener('change', async (e) => {
      if (e.target.files && e.target.files[0]) {
        try {
          await attachLabPdfFile(e.target.files[0]);
        } catch (err) {
          showToast(err.message, true);
        }
      }
    });

    // Download buttons
    $('btn-dl-dang-ky').addEventListener('click', () => downloadSingleDoc('giay_dang_ky'));
    $('btn-dl-chung-thu-kl').addEventListener('click', () => downloadSingleDoc('chung_thu_kl'));
    $('btn-dl-chung-thu-pc').addEventListener('click', () => downloadSingleDoc('chung_thu_pc'));
    $('btn-dl-yeu-cau-pt').addEventListener('click', () => downloadSingleDoc('yeu_cau_pt'));
    $('btn-dl-current-zip').addEventListener('click', () => {
      const rec = state.records[state.selectedIndex];
      if (rec) downloadZip([rec]);
    });
    $('btn-export-all-zip').addEventListener('click', () => downloadZip(state.records));

    updateVisibility();
  }

  document.addEventListener('DOMContentLoaded', init);
})();
