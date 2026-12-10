import datetime
import json
import math
import os
import re

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(
    page_title="Soi Cầu 27 Giải / 105 Vị Trí — Dàn Chuẩn Nhất & Soi Lô",
    layout="wide",
)

FILE_LUU_MAY = "du_lieu_soi_cau_27_giai.json"
GIA_1_DIEM = 1000
TIEN_TRUNG_1_DIEM = 99000

CAC_CHE_DO = ("Chạm", "Tổng", "Đầu", "Đuôi")
CD_IDX = {"Chạm": 1, "Tổng": 2, "Đầu": 3, "Đuôi": 4}
CAC_CHE_DO_BONG = ("Không", "Bóng dương", "Bóng âm")

CAU_HINH_BAC_GIAI = [
    ("db", 1, 5),
    ("g1", 1, 5),
    ("g2", 2, 5),
    ("g3", 6, 5),
    ("g4", 4, 4),
    ("g5", 6, 4),
    ("g6", 3, 3),
    ("g7", 4, 2),
]

TEN_27_GIAI = (
    ["ĐB", "G1"]
    + [f"G2.{i}" for i in range(1, 3)]
    + [f"G3.{i}" for i in range(1, 7)]
    + [f"G4.{i}" for i in range(1, 5)]
    + [f"G5.{i}" for i in range(1, 7)]
    + [f"G6.{i}" for i in range(1, 4)]
    + [f"G7.{i}" for i in range(1, 5)]
)

DANH_SACH_MUC_TIEU_GIAI = {
    "duoi_db": ("Đuôi Đặc biệt (2 số cuối ĐB)", (0,), "tail"),
    "dau_db": ("Đầu Đặc biệt (2 số đầu ĐB)", (0,), "head"),
    "dau_g1": ("Đầu Giải nhất (2 số đầu G1)", (1,), "head"),
    "duoi_g1": ("Đuôi Giải nhất (2 số cuối G1)", (1,), "tail"),
    "dau_g7": ("Đầu Giải 7 (4 giải G7)", (23, 24, 25, 26), "head"),
    "duoi_g7": ("Đuôi Giải 7 (4 giải G7)", (23, 24, 25, 26), "tail"),
    "dau_g6": ("Đầu Giải 6 (3 giải G6)", (20, 21, 22), "head"),
    "duoi_g6": ("Đuôi Giải 6 (3 giải G6)", (20, 21, 22), "tail"),
}

CAP_VI_TRI_CO_DINH_MAC_DINH = [
    (0, 1),
    (0, 4),
    (1, 3),
    (2, 5),
    (4, 9),
]

DU_LIEU_MAU = """21/11/2026\t84512\t39045\t12890\t45678\t90123\t56789\t23456\t78901\t34567\t89012\t11223\t33445\t55667\t77889\t99001\t12345\t67890\t24680\t13579\t98765\t43210\t54321\t65432\t12\t34\t56\t78
22/11/2026\t19283\t74651\t28374\t61928\t50493\t82736\t19283\t46578\t91827\t35462\t78910\t24681\t13579\t86420\t97531\t10293\t84756\t29384\t57483\t61524\t39281\t74829\t16253\t45\t67\t89\t01
"""


def _bong_duong_digit(d: int) -> int:
    return (d + 5) % 10


def _bong_am_digit(d: int) -> int:
    b_map = {0: 7, 1: 4, 2: 9, 3: 6, 4: 1, 5: 8, 6: 3, 7: 0, 8: 5, 9: 2}
    return b_map.get(d % 10, d % 10)


def _apply_bong(d: int, bong_idx: int) -> int:
    d = d % 10
    if bong_idx == 1:
        return _bong_duong_digit(d)
    if bong_idx == 2:
        return _bong_am_digit(d)
    return d


def _build_dai_str(val: int, tien: int, lui: int, bong_idx: int) -> str:
    base = _apply_bong(val, bong_idx)
    chars = set()
    for step in range(tien + 1):
        chars.add(str((base + step) % 10))
    for step in range(lui + 1):
        chars.add(str((base - step) % 10))
    return "".join(sorted(chars))


def _build_so_masks():
    masks = []
    for n in range(100):
        s = f"{n:02d}"
        d = n // 10
        u = n % 10
        t = (d + u) % 10
        m_cham = (1 << d) | (1 << u)
        m_tong = 1 << t
        m_dau = 1 << d
        m_duoi = 1 << u
        masks.append((s, m_cham, m_tong, m_dau, m_duoi))
    return tuple(masks)


SO_MASKS = _build_so_masks()


def _dai_str_to_mask(dai_str: str) -> int:
    mask = 0
    for ch in dai_str:
        if ch.isdigit():
            mask |= 1 << int(ch)
    return mask


def _build_dai_lookup():
    lookup = []
    for val in range(10):
        t_list = []
        for tien in range(5):
            l_list = []
            for lui in range(5):
                b_list = []
                for bong_idx in range(3):
                    s_dai = _build_dai_str(val, tien, lui, bong_idx)
                    b_list.append((_dai_str_to_mask(s_dai), s_dai))
                l_list.append(tuple(b_list))
            t_list.append(tuple(l_list))
        lookup.append(tuple(t_list))
    return tuple(lookup)


DAI_LOOKUP = _build_dai_lookup()


def tao_dan_2so_tu_dai_chu_so(cd_name: str, dai_str: str) -> list[str]:
    digits = sorted({int(ch) for ch in dai_str if ch.isdigit()})
    if not digits:
        return []
    d_set = set(digits)
    out = []
    for s, m_cham, m_tong, m_dau, m_duoi in SO_MASKS:
        idx = int(s)
        d, u = idx // 10, idx % 10
        t = (d + u) % 10
        if cd_name == "Chạm" and ((d in d_set) or (u in d_set)):
            out.append(s)
        elif cd_name == "Tổng" and (t in d_set):
            out.append(s)
        elif cd_name == "Đầu" and (d in d_set):
            out.append(s)
        elif cd_name == "Đuôi" and (u in d_set):
            out.append(s)
    return out


def lay_chu_so_loai(dai_str: str) -> list[int]:
    used = {int(ch) for ch in dai_str if ch.isdigit()}
    return [d for d in range(10) if d not in used]


def tao_dan_loai_tru(cd_name: str, loai_digits) -> list[str]:
    loai_set = {int(x) for x in loai_digits if 0 <= int(x) <= 9}
    if not loai_set:
        return [f"{n:02d}" for n in range(100)]
    out = []
    for s, _, _, _, _ in SO_MASKS:
        idx = int(s)
        d, u = idx // 10, idx % 10
        t = (d + u) % 10
        if cd_name == "Chạm":
            if (d not in loai_set) and (u not in loai_set):
                out.append(s)
        elif cd_name == "Tổng":
            if t not in loai_set:
                out.append(s)
        elif cd_name == "Đầu":
            if d not in loai_set:
                out.append(s)
        elif cd_name == "Đuôi":
            if u not in loai_set:
                out.append(s)
    return out


def parse_cap_vitri_co_dinh(text_input: str, so_vitri_dung: int) -> tuple[tuple[int, int], ...]:
    max_vt = max(1, min(105, int(so_vitri_dung)))
    pairs = []
    seen = set()
    for part in re.split(r"[,\n;]+", text_input or ""):
        nums = re.findall(r"\d+", part)
        if len(nums) >= 2:
            a = int(nums[0]) - 1
            b = int(nums[1]) - 1
            if 0 <= a < max_vt and 0 <= b < max_vt and a != b:
                if (a, b) not in seen:
                    seen.add((a, b))
                    pairs.append((a, b))
    return tuple(pairs)


def trich_27_lo_cuoi_giai(giai_27: tuple[str, ...]) -> list[str]:
    out = []
    for g_str in giai_27:
        clean = "".join(ch for ch in g_str if ch.isdigit())
        if clean:
            out.append(clean.zfill(2)[-2:])
    return out


def _ghep_2_vitri_thanh_lo(val_a: int, val_b: int, bong_idx: int, lay_ca_cap_dao: bool) -> list[str]:
    a = _apply_bong(val_a, bong_idx)
    b = _apply_bong(val_b, bong_idx)
    s1 = f"{a}{b}"
    s2 = f"{b}{a}"
    if lay_ca_cap_dao:
        return sorted({s1, s2})
    return [s1]


def _tinh_bac_nho_tong_lo_khung(
    lo_per_day: list[list[str]],
    ds_ngay: tuple[dict, ...],
    khung_bac_nho: int,
) -> dict:
    n = len(lo_per_day)
    if n <= khung_bac_nho:
        return {
            "ty_le_khung": 0.0,
            "khung_dung": 0,
            "khung_tong": 0,
            "totals_ky_toi": [],
            "dan_ky_toi": [],
            "df_bn": pd.DataFrame(),
            "df_hist": pd.DataFrame(),
        }

    totals_per_day = []
    for day_los in lo_per_day:
        t_set = {(int(s[0]) + int(s[1])) % 10 for s in day_los if len(s) == 2 and s.isdigit()}
        totals_per_day.append(t_set)

    last_totals = sorted(totals_per_day[-1])
    bn_rows = []
    pred_totals = set()

    for trig_t in last_totals:
        occ = [i for i in range(n - khung_bac_nho) if trig_t in totals_per_day[i]]
        if not occ:
            continue
        cnt_target = {}
        for i in occ:
            pool = set()
            for stp in range(1, khung_bac_nho + 1):
                pool.update(totals_per_day[i + stp])
            for tgt in pool:
                cnt_target[tgt] = cnt_target.get(tgt, 0) + 1
        if cnt_target:
            best_t, best_c = max(cnt_target.items(), key=lambda kv: (kv[1], -kv[0]))
            pred_totals.add(best_t)
            bn_rows.append({
                "Tổng kích hoạt": trig_t,
                "Số lần xuất hiện": len(occ),
                f"Tổng bạc nhớ ({khung_bac_nho}N)": best_t,
                "Số lần về khung": best_c,
                "Tỷ lệ (%)": round((best_c / len(occ)) * 100, 2),
            })

    bn_rows.sort(key=lambda x: (x["Tỷ lệ (%)"], x["Số lần về khung"]), reverse=True)
    sorted_pred_totals = sorted(pred_totals)
    dan_theo_tong = [
        f"{d}{u}"
        for d in range(10)
        for u in range(10)
        if ((d + u) % 10) in pred_totals
    ]

    hist_rows = []
    khung_dung = 0
    khung_tong = 0
    for start_k in range(0, max(0, (n - 1) - khung_bac_nho + 1)):
        khung_tong += 1
        trig_k = totals_per_day[start_k]
        t_set_k = set()
        for tt in trig_k:
            occ_k = [j for j in range(start_k) if tt in totals_per_day[j]]
            if not occ_k:
                continue
            cmap = {}
            for j in occ_k:
                pool_j = set()
                for stp in range(1, khung_bac_nho + 1):
                    if j + stp < n:
                        pool_j.update(totals_per_day[j + stp])
                for tv in pool_j:
                    cmap[tv] = cmap.get(tv, 0) + 1
            if cmap:
                t_set_k.add(max(cmap.items(), key=lambda kv: (kv[1], -kv[0]))[0])

        ok_k = False
        trung_lo = []
        for stp in range(1, khung_bac_nho + 1):
            for s_lo in lo_per_day[start_k + stp]:
                if ((int(s_lo[0]) + int(s_lo[1])) % 10) in t_set_k:
                    ok_k = True
                    trung_lo.append(s_lo)
        if ok_k:
            khung_dung += 1
        hist_rows.append({
            "Khung": f"{ds_ngay[start_k]['ngay']} -> {ds_ngay[start_k + khung_bac_nho]['ngay']} ({khung_bac_nho}N)",
            "Tổng dự đoán": ", ".join(str(x) for x in sorted(t_set_k)) if t_set_k else "-",
            "Lô trúng khung": ", ".join(sorted(set(trung_lo))) if trung_lo else "-",
            "KQ": "ĐỖ" if ok_k else "GÃY",
        })

    return {
        "ty_le_khung": round((khung_dung / khung_tong) * 100, 2) if khung_tong else 0.0,
        "khung_dung": khung_dung,
        "khung_tong": khung_tong,
        "totals_ky_toi": sorted_pred_totals,
        "dan_ky_toi": dan_theo_tong,
        "df_bn": pd.DataFrame(bn_rows),
        "df_hist": pd.DataFrame(hist_rows),
    }


def _tinh_lo_xien_bac_nho_khung(
    lo_per_day: list[list[str]],
    ds_ngay: tuple[dict, ...],
    khung_bac_nho: int,
) -> dict:
    n = len(lo_per_day)
    if n <= khung_bac_nho:
        return {
            "ty_le_xien_khung": 0.0,
            "xien_khung_dung": 0,
            "xien_khung_tong": 0,
            "xien_pairs_ky_toi": [],
            "df_xien_bn": pd.DataFrame(),
            "df_hist_xien": pd.DataFrame(),
            "df_cung_ve": pd.DataFrame(),
        }

    unique_lo_per_day = [list(dict.fromkeys(d)) for d in lo_per_day]
    freq_per_day = []
    for d in lo_per_day:
        mp = {}
        for x in d:
            mp[x] = mp.get(x, 0) + 1
        freq_per_day.append(mp)

    cung_ve_cnt = {}
    for i in range(n - khung_bac_nho + 1):
        pool_win = set()
        for stp in range(khung_bac_nho):
            pool_win.update(unique_lo_per_day[i + stp])
        s_pool = sorted(pool_win)
        for idx_a in range(len(s_pool)):
            for idx_b in range(idx_a + 1, len(s_pool)):
                pr = (s_pool[idx_a], s_pool[idx_b])
                cung_ve_cnt[pr] = cung_ve_cnt.get(pr, 0) + 1

    cung_ve_rows = [
        {
            "Cặp xiên 2": f"{a}-{b}",
            "Số khung cùng về": cnt,
            "Tỷ lệ khung (%)": round((cnt / max(1, n - khung_bac_nho + 1)) * 100, 2),
        }
        for (a, b), cnt in sorted(cung_ve_cnt.items(), key=lambda kv: (-kv[1], kv[0]))
    ]

    xien_bn_rows = []
    xien_pairs_next = []
    for trig in unique_lo_per_day[-1]:
        occ = [i for i in range(n - khung_bac_nho) if trig in freq_per_day[i]]
        if not occ:
            continue
        co_map = {}
        for i in occ:
            pool_after = set()
            for stp in range(1, khung_bac_nho + 1):
                pool_after.update(unique_lo_per_day[i + stp])
            for t_lo in pool_after:
                if t_lo != trig:
                    co_map[t_lo] = co_map.get(t_lo, 0) + 1
        if co_map:
            best_partner, b_cnt = max(co_map.items(), key=lambda kv: (kv[1], -int(kv[0])))
            pair_sorted = tuple(sorted((trig, best_partner)))
            pair_str = f"{pair_sorted[0]}-{pair_sorted[1]}"
            if pair_str not in xien_pairs_next:
                xien_pairs_next.append(pair_str)
            xien_bn_rows.append({
                "Lô kích hoạt": trig,
                "Cặp xiên gợi ý": pair_str,
                "Số lần về khung": b_cnt,
                "Số lần kích hoạt": len(occ),
                "Tỷ lệ (%)": round((b_cnt / len(occ)) * 100, 2),
            })

    xien_bn_rows.sort(key=lambda x: (x["Tỷ lệ (%)"], x["Số lần về khung"]), reverse=True)

    hist_rows = []
    khung_dung = 0
    khung_tong = 0
    for start_k in range(0, max(0, (n - 1) - khung_bac_nho + 1)):
        khung_tong += 1
        cand_pairs = set()
        for trig_k in unique_lo_per_day[start_k]:
            occ_k = [j for j in range(start_k) if trig_k in freq_per_day[j]]
            if not occ_k:
                continue
            cmap = {}
            for j in occ_k:
                pool_j = set()
                for stp in range(1, khung_bac_nho + 1):
                    if j + stp < n:
                        pool_j.update(unique_lo_per_day[j + stp])
                for tv in pool_j:
                    if tv != trig_k:
                        cmap[tv] = cmap.get(tv, 0) + 1
            if cmap:
                partner_k = max(cmap.items(), key=lambda kv: (kv[1], -int(kv[0])))[0]
                cand_pairs.add(tuple(sorted((trig_k, partner_k))))

        win_set = set()
        for stp in range(1, khung_bac_nho + 1):
            win_set.update(unique_lo_per_day[start_k + stp])

        hit_pairs = [f"{a}-{b}" for (a, b) in sorted(cand_pairs) if (a in win_set and b in win_set)]
        ok_x = len(hit_pairs) > 0
        if ok_x:
            khung_dung += 1
        hist_rows.append({
            "Khung": f"{ds_ngay[start_k]['ngay']} -> {ds_ngay[start_k + khung_bac_nho]['ngay']} ({khung_bac_nho}N)",
            "Số cặp xiên": len(cand_pairs),
            "Xiên trúng": ", ".join(hit_pairs) if hit_pairs else "-",
            "KQ": "ĐỖ" if ok_x else "GÃY",
        })

    return {
        "ty_le_xien_khung": round((khung_dung / khung_tong) * 100, 2) if khung_tong else 0.0,
        "xien_khung_dung": khung_dung,
        "xien_khung_tong": khung_tong,
        "xien_pairs_ky_toi": xien_pairs_next,
        "df_xien_bn": pd.DataFrame(xien_bn_rows),
        "df_hist_xien": pd.DataFrame(hist_rows),
        "df_cung_ve": pd.DataFrame(cung_ve_rows[:30]),
    }


@st.cache_data(show_spinner=False)
def phan_tich_lo_chuyen_sau(
    ds_ngay: tuple[dict, ...],
    so_vitri_dung: int,
    khung_nuoi: int,
    khung_bac_nho: int,
    lay_ca_cap_dao: bool,
    cap_vitri_co_dinh: tuple[tuple[int, int], ...],
    bong_co_dinh_ui: str,
):
    n = len(ds_ngay)
    max_vt = max(1, min(105, int(so_vitri_dung)))
    tong_soi = max(1, n - 1)

    lo_per_day = [trich_27_lo_cuoi_giai(d["giai_27"]) for d in ds_ngay]
    freq_per_day = []
    for d in lo_per_day:
        mp = {}
        for x in d:
            mp[x] = mp.get(x, 0) + 1
        freq_per_day.append(mp)

    valid_pairs = [
        (a, b) for (a, b) in cap_vitri_co_dinh
        if 0 <= a < max_vt and 0 <= b < max_vt and a != b
    ]

    if bong_co_dinh_ui == "Tất cả bóng":
        bong_indices = [0, 1, 2]
    else:
        bong_indices = [CAC_CHE_DO_BONG.index(bong_co_dinh_ui)]

    cau_co_dinh_rows = []
    cau_an_thong = []
    cau_nhieu_nhay = []
    cau_nuoi_khung = []
    cap_lo_ngay_mai = []

    for vt_a, vt_b in valid_pairs:
        for b_idx in bong_indices:
            b_name = CAC_CHE_DO_BONG[b_idx]
            val_a_cuoi = ds_ngay[-1]["vi_tri_105"][vt_a]
            val_b_cuoi = ds_ngay[-1]["vi_tri_105"][vt_b]
            dan_tiep = _ghep_2_vitri_thanh_lo(val_a_cuoi, val_b_cuoi, b_idx, lay_ca_cap_dao)
            cap_label = f"{'-'.join(dan_tiep)} ({b_name})" if bong_co_dinh_ui == "Tất cả bóng" else "-".join(dan_tiep)
            if cap_label not in cap_lo_ngay_mai:
                cap_lo_ngay_mai.append(cap_label)

            hit_flags = []
            nhay_counts = []
            dung_ngay = 0
            streak = 0
            miss_streak = 0
            ky_2_nhay = 0
            tong_nhay = 0

            for i in range(n - 1):
                va = ds_ngay[i]["vi_tri_105"][vt_a]
                vb = ds_ngay[i]["vi_tri_105"][vt_b]
                dan_i = set(_ghep_2_vitri_thanh_lo(va, vb, b_idx, lay_ca_cap_dao))
                nhay_i = sum(freq_per_day[i + 1].get(num_s, 0) for num_s in dan_i)
                nhay_counts.append(nhay_i)
                tong_nhay += nhay_i

                if nhay_i > 0:
                    hit_flags.append(1)
                    dung_ngay += 1
                    streak += 1
                    miss_streak = 0
                    if nhay_i >= 2:
                        ky_2_nhay += 1
                else:
                    hit_flags.append(0)
                    streak = 0
                    miss_streak += 1

            ty_le_ngay = round((dung_ngay / tong_soi) * 100, 2)
            ty_le_2nhay = round((ky_2_nhay / tong_soi) * 100, 2)

            trung_khung = 0
            tong_khung = 0
            for start_k in range(0, max(0, len(hit_flags) - khung_nuoi + 1)):
                tong_khung += 1
                if any(hit_flags[j] == 1 for j in range(start_k, start_k + khung_nuoi)):
                    trung_khung += 1

            khung_dang_chay = miss_streak < khung_nuoi
            ty_le_khung = round((trung_khung / tong_khung) * 100, 2) if tong_khung > 0 else 0.0

            row_item = {
                "Cặp VT cố định": f"VT{vt_a + 1:03d} - VT{vt_b + 1:03d}",
                "Giá trị ngày cuối": f"{val_a_cuoi} & {val_b_cuoi}",
                "Bóng": b_name,
                "Cặp lô ngày mai": cap_label,
                "Đúng/Tổng": f"{dung_ngay}/{tong_soi}",
                "Tỷ lệ ăn ngày (%)": ty_le_ngay,
                f"Đỗ khung {khung_nuoi}N (%)": ty_le_khung,
                "Đỗ/Tổng khung": f"{trung_khung}/{tong_khung}",
                "Ăn thông": streak,
                "Xịt liên tiếp": miss_streak,
                "Khung hiện tại": f"Ngày {miss_streak + 1}/{khung_nuoi}" if khung_dang_chay else f"Quá khung ({miss_streak}N)",
                "Số kỳ ≥2 nháy": ky_2_nhay,
                "Tỷ lệ ≥2 nháy (%)": ty_le_2nhay,
                "Tổng nháy LS": tong_nhay,
                "_dan": dan_tiep,
                "_vt_a": vt_a,
                "_vt_b": vt_b,
                "_bong_idx": b_idx,
                "_hit_flags": hit_flags,
                "_nhay_counts": nhay_counts,
            }
            cau_co_dinh_rows.append(row_item)

            if streak >= 1:
                cau_an_thong.append(row_item)
            if ky_2_nhay >= 1 or nhay_counts[-1] >= 2:
                cau_nhieu_nhay.append(row_item)
            if tong_khung > 0:
                cau_nuoi_khung.append(row_item)

    cau_co_dinh_rows.sort(
        key=lambda x: (x[f"Đỗ khung {khung_nuoi}N (%)"], x["Tỷ lệ ăn ngày (%)"], x["Ăn thông"], x["Tổng nháy LS"]),
        reverse=True,
    )
    cau_an_thong.sort(
        key=lambda x: (x["Ăn thông"], x["Tỷ lệ ăn ngày (%)"], x["Tổng nháy LS"]),
        reverse=True,
    )
    cau_nhieu_nhay.sort(
        key=lambda x: (x["Số kỳ ≥2 nháy"], x["Tỷ lệ ≥2 nháy (%)"], x["Tổng nháy LS"]),
        reverse=True,
    )
    cau_nuoi_khung.sort(
        key=lambda x: (x[f"Đỗ khung {khung_nuoi}N (%)"], x["Tỷ lệ ăn ngày (%)"], -x["Xịt liên tiếp"]),
        reverse=True,
    )

    lo_ky_truoc = list(dict.fromkeys(lo_per_day[-1]))
    bn_rows = []
    bn_dan_set = set()

    for trigger_lo in lo_ky_truoc:
        occ_indices = [d_i for d_i in range(n - khung_bac_nho) if trigger_lo in freq_per_day[d_i]]
        if not occ_indices:
            continue

        co_mat_sau = {}
        for d_i in occ_indices:
            next_pool = set()
            for step in range(1, khung_bac_nho + 1):
                next_pool.update(lo_per_day[d_i + step])
            for target_lo in next_pool:
                co_mat_sau[target_lo] = co_mat_sau.get(target_lo, 0) + 1

        if not co_mat_sau:
            continue

        best_target_lo, best_cnt = max(
            co_mat_sau.items(),
            key=lambda kv: (kv[1], -freq_per_day[-1].get(kv[0], 0), -int(kv[0])),
        )
        ty_le_bn = round((best_cnt / len(occ_indices)) * 100, 2)
        bn_dan_set.add(best_target_lo)

        bn_rows.append({
            "Lô kích hoạt (kỳ cuối)": trigger_lo,
            "Số lần xuất hiện": len(occ_indices),
            f"Lô bạc nhớ ({khung_bac_nho}N)": best_target_lo,
            "Số lần về khung": best_cnt,
            "Tỷ lệ bạc nhớ (%)": ty_le_bn,
        })

    bn_rows.sort(
        key=lambda x: (x["Tỷ lệ bạc nhớ (%)"], x["Số lần về khung"], x["Số lần xuất hiện"]),
        reverse=True,
    )

    bn_dan_sorted = sorted(bn_dan_set)
    bn_history_rows = []
    bn_khung_dung = 0
    bn_khung_tong = 0

    for start_k in range(0, max(0, (n - 1) - khung_bac_nho + 1)):
        bn_khung_tong += 1
        trig_k = set(lo_per_day[start_k])
        dan_k = set()
        for t_lo in trig_k:
            occ_k = [j for j in range(start_k) if t_lo in freq_per_day[j]]
            if not occ_k:
                continue
            cnt_map_k = {}
            for j in occ_k:
                pool_j = set()
                for stp in range(1, khung_bac_nho + 1):
                    if j + stp < n:
                        pool_j.update(lo_per_day[j + stp])
                for t_num in pool_j:
                    cnt_map_k[t_num] = cnt_map_k.get(t_num, 0) + 1
            if cnt_map_k:
                top_num = max(cnt_map_k.items(), key=lambda kv: (kv[1], -int(kv[0])))[0]
                dan_k.add(top_num)

        ok_khung = False
        trung_so_list = []
        for stp in range(1, khung_bac_nho + 1):
            hits_step = [s for s in lo_per_day[start_k + stp] if s in dan_k]
            if hits_step:
                ok_khung = True
                trung_so_list.extend(hits_step)

        if ok_khung:
            bn_khung_dung += 1

        bn_history_rows.append({
            "Khung": f"{ds_ngay[start_k]['ngay']} -> {ds_ngay[start_k + khung_bac_nho]['ngay']} ({khung_bac_nho}N)",
            "Số quân BN": len(dan_k),
            "Số trúng khung": ", ".join(sorted(set(trung_so_list))) if trung_so_list else "-",
            "KQ khung": "ĐỖ" if ok_khung else "GÃY",
        })

    ty_le_bn_khung = round((bn_khung_dung / bn_khung_tong) * 100, 2) if bn_khung_tong > 0 else 0.0

    bn_tong = _tinh_bac_nho_tong_lo_khung(lo_per_day, ds_ngay, khung_bac_nho)
    lo_xien_bn = _tinh_lo_xien_bac_nho_khung(lo_per_day, ds_ngay, khung_bac_nho)

    return {
        "lo_ky_cuoi": lo_per_day[-1],
        "valid_pairs": valid_pairs,
        "cau_co_dinh": cau_co_dinh_rows,
        "cap_lo_ngay_mai": cap_lo_ngay_mai,
        "cau_an_thong": cau_an_thong,
        "cau_nhieu_nhay": cau_nhieu_nhay,
        "cau_nuoi_khung": cau_nuoi_khung,
        "bn_rows": bn_rows,
        "bn_dan_ky_toi": bn_dan_sorted,
        "bn_history_df": pd.DataFrame(bn_history_rows),
        "bn_khung_dung": bn_khung_dung,
        "bn_khung_tong": bn_khung_tong,
        "ty_le_bn_khung": ty_le_bn_khung,
        "bn_tong": bn_tong,
        "lo_xien_bn": lo_xien_bn,
    }


def danh_gia_nhip_dan_lich_su(
    ds_ngay: tuple[dict, ...],
    muc_tieu_keys: tuple[str, ...],
    dan_co_dinh: set[str] | None = None,
    dan_theo_ky: dict[int, set[str]] | None = None,
) -> dict:
    n = len(ds_ngay)
    start_idx = 2 if dan_theo_ky is not None else 0
    tong_ky = max(0, (n - 1) - start_idx)

    dung_cnt = 0
    streak = 0
    miss_streak = 0
    max_streak = 0
    max_miss = 0
    so_lan_vuot_2n = 0

    for k in range(start_idx, n - 1):
        dan_k = dan_theo_ky.get(k, set()) if dan_theo_ky is not None else (dan_co_dinh or set())
        if not dan_k:
            continue
        ds_2so_sau, _ = trich_2so_theo_muc_tieu(ds_ngay[k + 1]["giai_27"], muc_tieu_keys)
        ok = any(s in dan_k for s in ds_2so_sau)
        if ok:
            dung_cnt += 1
            streak += 1
            if streak > max_streak:
                max_streak = streak
            miss_streak = 0
        else:
            streak = 0
            miss_streak += 1
            if miss_streak == 3:
                so_lan_vuot_2n += 1
            if miss_streak > max_miss:
                max_miss = miss_streak

    ty_le_an = round((dung_cnt / tong_ky) * 100, 2) if tong_ky > 0 else 0.0
    ty_le_khong_xit_qua_2n = round(((tong_ky - so_lan_vuot_2n) / tong_ky) * 100, 2) if tong_ky > 0 else 100.0

    if miss_streak == 1:
        trang_thai = "🔥 Vừa mới xịt (1N)"
        uu_tien = 1
    elif streak >= 1:
        trang_thai = f"✅ Đang ăn ({streak}N)"
        uu_tien = 2
    elif miss_streak >= 2:
        trang_thai = f"⚠️ Xịt {miss_streak} ngày"
        uu_tien = 3
    else:
        trang_thai = "Chưa có dữ liệu"
        uu_tien = 4

    return {
        "trang_thai": trang_thai,
        "uu_tien": uu_tien,
        "dung": dung_cnt,
        "tong": tong_ky,
        "ty_le_an": ty_le_an,
        "streak": streak,
        "miss": miss_streak,
        "max_streak": max_streak,
        "max_miss": max_miss,
        "so_lan_vuot_2n": so_lan_vuot_2n,
        "ty_le_khong_xit_qua_2n": ty_le_khong_xit_qua_2n,
    }


def kiem_tra_lich_su_dan_tap_hop(
    ds_ngay: tuple[dict, ...],
    muc_tieu_keys: tuple[str, ...],
    dan_tap_hop: set[str],
) -> tuple[pd.DataFrame, dict]:
    n = len(ds_ngay)
    tong_ky = max(0, n - 1)
    if not dan_tap_hop:
        return pd.DataFrame(), {
            "dung": 0, "tong": tong_ky, "ty_le_an": 0.0, "streak": 0, "miss": 0,
            "max_miss": 0, "so_lan_vuot_2n": 0, "ty_le_khong_xit_qua_2n": 0.0, "so_quan": 0,
        }

    stat = danh_gia_nhip_dan_lich_su(ds_ngay, muc_tieu_keys, dan_co_dinh=dan_tap_hop)
    stat["so_quan"] = len(dan_tap_hop)

    rows = []
    streak = 0
    miss_streak = 0
    for i in range(tong_ky):
        ds_2so_sau, lbl_sau = trich_2so_theo_muc_tieu(ds_ngay[i + 1]["giai_27"], muc_tieu_keys)
        so_trung = [s for s in ds_2so_sau if s in dan_tap_hop]
        ok = len(so_trung) > 0
        if ok:
            streak += 1
            miss_streak = 0
        else:
            streak = 0
            miss_streak += 1
        rows.append({
            "Kỳ": f"{ds_ngay[i]['ngay']} -> {ds_ngay[i + 1]['ngay']}",
            "Số quân dàn": len(dan_tap_hop),
            "Giải kỳ sau": lbl_sau,
            "Số trúng": ", ".join(so_trung) if so_trung else "-",
            "KQ": "ĂN" if ok else "TRƯỢT",
            "Chuỗi": f"Ăn {streak}" if ok else f"Xịt {miss_streak}",
        })
    return pd.DataFrame(rows), stat


@st.cache_data(show_spinner=False)
def quet_toan_bo_cau_va_dan_chuan_nhat(
    ds_ngay: tuple[dict, ...],
    muc_tieu_keys: tuple[str, ...],
    so_vitri_dung: int,
    tong_hop_cac_dan: tuple[dict, ...],
):
    n = len(ds_ngay)
    tong_soi = max(1, n - 1)
    max_vt = max(1, min(105, int(so_vitri_dung)))
    so_cua = tinh_so_cua_danh(muc_tieu_keys)

    target_masks = []
    for d_i in range(n):
        ds2, _ = trich_2so_theo_muc_tieu(ds_ngay[d_i]["giai_27"], muc_tieu_keys)
        mc = mt = md = mu = 0
        for s2 in ds2:
            sm = SO_MASKS[int(s2)]
            mc |= sm[1]
            mt |= sm[2]
            md |= sm[3]
            mu |= sm[4]
        target_masks.append((mc, mt, md, mu))

    ung_vien_dat_100 = []
    ung_vien_du_phong = []

    for d_item in tong_hop_cac_dan:
        dan_list = sorted(set(d_item.get("dan", [])))
        if not dan_list:
            continue
        ty_le_an = float(d_item.get("ty_le_an", 0.0))
        khong_xit_2n = float(d_item.get("ty_le_khong_xit_qua_2n", 100.0))
        max_miss = int(d_item.get("max_miss", 0))
        vuot_2n = int(d_item.get("so_lan_vuot_2n", 0))
        uu_tien = int(d_item.get("uu_tien", 4))
        trang_thai = str(d_item.get("trang_thai", ""))

        diem_nhip = 120.0 if uu_tien == 1 else (70.0 if uu_tien == 2 else 10.0)
        diem_hieu_suat = ty_le_an * 1.4 + max(0.0, (100 - len(dan_list)) * 0.25)
        tong_diem = round(diem_nhip + diem_hieu_suat, 2)

        row_cand = {
            "Thể loại": "Dàn tổng hợp / Dàn loại",
            "Tên cầu / Dàn": d_item.get("Tên dàn", "Dàn"),
            "Trạng thái": trang_thai,
            "Điểm chuẩn": tong_diem,
            "Tỷ lệ ăn (%)": ty_le_an,
            "Không xịt >2N (%)": khong_xit_2n,
            "Lần xịt >2N": vuot_2n,
            "Max trượt": f"{max_miss}N",
            "Số quân dàn": len(dan_list),
            "Dải / Loại": "-",
            "_dan": dan_list,
        }

        if khong_xit_2n == 100.0 and vuot_2n == 0 and max_miss <= 2:
            ung_vien_dat_100.append(row_cand)
        else:
            ung_vien_du_phong.append(row_cand)

    for b_idx, b_name in enumerate(CAC_CHE_DO_BONG):
        for t in range(5):
            for l in range(5):
                for cd_name in CAC_CHE_DO:
                    cd_pos = CD_IDX[cd_name] - 1
                    for vt_i in range(max_vt):
                        dung = 0
                        streak = 0
                        miss = 0
                        max_miss_c = 0
                        vuot_2n_c = 0

                        for i in range(n - 1):
                            val_i = ds_ngay[i]["vi_tri_105"][vt_i]
                            m_dai, _ = DAI_LOOKUP[val_i][t][l][b_idx]
                            if m_dai & target_masks[i + 1][cd_pos]:
                                dung += 1
                                streak += 1
                                miss = 0
                            else:
                                streak = 0
                                miss += 1
                                if miss == 3:
                                    vuot_2n_c += 1
                                if miss > max_miss_c:
                                    max_miss_c = miss

                        val_cuoi = ds_ngay[-1]["vi_tri_105"][vt_i]
                        _, str_tiep = DAI_LOOKUP[val_cuoi][t][l][b_idx]
                        if len(str_tiep) >= 10:
                            continue

                        dan_2so = tao_dan_2so_tu_dai_chu_so(cd_name, str_tiep)
                        if not dan_2so:
                            continue

                        ty_le_c = round((dung / tong_soi) * 100, 2)
                        khong_xit_2n_c = round(((tong_soi - vuot_2n_c) / tong_soi) * 100, 2)
                        kv_c = ky_vong_ly_thuyet_pct(cd_name, len(str_tiep), so_cua)
                        chenh_c = round(ty_le_c - kv_c, 2)

                        if miss == 1:
                            tt_c = "🔥 Vừa mới xịt (1N)"
                            uu_t = 1
                        elif streak >= 1:
                            tt_c = f"✅ Đang ăn ({streak}N)"
                            uu_t = 2
                        else:
                            tt_c = f"⚠️ Xịt {miss} ngày"
                            uu_t = 3

                        diem_nhip_c = 120.0 if uu_t == 1 else (70.0 if uu_t == 2 else 10.0)
                        diem_hieu_suat_c = ty_le_c * 1.3 + chenh_c * 0.8 + max(0.0, (100 - len(dan_2so)) * 0.2)
                        diem_c = round(diem_nhip_c + diem_hieu_suat_c, 2)

                        ds_loai_c = lay_chu_so_loai(str_tiep)
                        loai_txt = f"Loại {cd_name} [{','.join(str(x) for x in ds_loai_c)}]" if ds_loai_c else "-"

                        cand_c = {
                            "Thể loại": f"Cầu {cd_name} ({b_name})",
                            "Tên cầu / Dàn": f"VT{vt_i+1:03d} T{t}-L{l} ({cd_name} | {b_name})",
                            "Trạng thái": tt_c,
                            "Điểm chuẩn": diem_c,
                            "Tỷ lệ ăn (%)": ty_le_c,
                            "Không xịt >2N (%)": khong_xit_2n_c,
                            "Lần xịt >2N": vuot_2n_c,
                            "Max trượt": f"{max_miss_c}N",
                            "Số quân dàn": len(dan_2so),
                            "Dải / Loại": f"Dải {str_tiep} | {loai_txt}",
                            "_dan": dan_2so,
                        }

                        if khong_xit_2n_c == 100.0 and vuot_2n_c == 0 and max_miss_c <= 2:
                            ung_vien_dat_100.append(cand_c)
                        else:
                            ung_vien_du_phong.append(cand_c)

    ung_vien_dat_100.sort(
        key=lambda x: (
            1 if x["Trạng thái"].startswith("🔥") else 0,
            x["Điểm chuẩn"],
            x["Tỷ lệ ăn (%)"],
        ),
        reverse=True,
    )
    ung_vien_du_phong.sort(
        key=lambda x: (
            -x["Không xịt >2N (%)"],
            x["Lần xịt >2N"],
            -x["Điểm chuẩn"],
        ),
    )
    return ung_vien_dat_100, ung_vien_du_phong


def tinh_trong_so_dan_ghep(
    picked_rows: list[dict],
    cong_thuong_kep: float = 15.0,
    top_so_quan: int | None = None,
) -> tuple[list[dict], list[str], list[str]]:
    if not picked_rows:
        return [], [], []

    stats_map = {}
    for n_val in range(100):
        s = f"{n_val:02d}"
        stats_map[s] = {
            "Số": s,
            "Số dàn khớp": 0,
            "Tổng điểm cầu": 0.0,
            "Tỷ lệ khớp (%)": 0.0,
            "Thưởng kép": cong_thuong_kep if (n_val // 10 == n_val % 10) else 0.0,
            "Trọng số điểm": 0.0,
        }

    total_picked = len(picked_rows)
    for row in picked_rows:
        dan_set = set(row.get("_dan", []))
        dc = float(row.get("Điểm chuẩn", 100.0))
        is_fire = 1.25 if str(row.get("Trạng thái", "")).startswith("🔥") else 1.0
        for s in dan_set:
            if s in stats_map:
                st_item = stats_map[s]
                st_item["Số dàn khớp"] += 1
                st_item["Tổng điểm cầu"] = round(st_item["Tổng điểm cầu"] + dc * is_fire, 2)

    rows_out = []
    for s, item in stats_map.items():
        if item["Số dàn khớp"] <= 0:
            continue
        khop_cnt = item["Số dàn khớp"]
        ty_le_khop = round((khop_cnt / total_picked) * 100.0, 1)
        trong_so = round(
            khop_cnt * 100.0 + item["Tổng điểm cầu"] * 0.25 + item["Thưởng kép"],
            2,
        )
        item["Tỷ lệ khớp (%)"] = ty_le_khop
        item["Trọng số điểm"] = trong_so
        rows_out.append(item)

    rows_out.sort(
        key=lambda x: (-x["Trọng số điểm"], -x["Số dàn khớp"], -x["Tổng điểm cầu"], x["Số"]),
    )

    if top_so_quan is not None and top_so_quan > 0:
        rows_out = rows_out[: int(top_so_quan)]

    dan_sap_xep = [r["Số"] for r in rows_out]
    dan_kem_trong_so = [f"{r['Số']}({r['Trọng số điểm']:g}đ)" for r in rows_out]
    return rows_out, dan_sap_xep, dan_kem_trong_so


def ky_vong_ly_thuyet_pct(cd_name: str, so_chu_so_dai: int, so_cua_danh: int) -> float:
    m = max(0, min(9, int(so_chu_so_dai)))
    cua = max(1, int(so_cua_danh))
    if m == 0:
        return 0.0
    if cd_name == "Chạm":
        p_1_cua = 1.0 - ((10 - m) / 10.0) ** 2
    else:
        p_1_cua = m / 10.0
    p_tong = 1.0 - ((1.0 - p_1_cua) ** cua)
    return round(p_tong * 100.0, 2)


def tao_dan_ghep_trong(ds_cham: list[int]) -> list[str]:
    tap_so = set()
    for d in ds_cham:
        if 0 <= int(d) <= 9:
            for u in ds_cham:
                if 0 <= int(u) <= 9:
                    tap_so.add(f"{int(d)}{int(u)}")
    return sorted(tap_so)


def tinh_so_cua_danh(muc_tieu_keys: tuple[str, ...]) -> int:
    keys = muc_tieu_keys if muc_tieu_keys else ("duoi_db",)
    cua_unique = set()
    for k in keys:
        cfg = DANH_SACH_MUC_TIEU_GIAI.get(k)
        if not cfg:
            continue
        _, idxs_giai, kieu_lay = cfg
        for g_i in idxs_giai:
            if kieu_lay == "tail":
                cua_unique.add((g_i, "tail"))
            elif kieu_lay == "head":
                cua_unique.add((g_i, "head"))
            else:
                cua_unique.add((g_i, "head"))
                cua_unique.add((g_i, "tail"))
    return max(1, len(cua_unique))


def luu_du_lieu_ra_may(raw_text: str):
    try:
        payload = {
            "updated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "raw_text": raw_text,
        }
        with open(FILE_LUU_MAY, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def doc_du_lieu_tu_may() -> str:
    if os.path.exists(FILE_LUU_MAY):
        try:
            with open(FILE_LUU_MAY, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get("raw_text"), str) and data["raw_text"].strip():
                return data["raw_text"]
        except Exception:
            pass
    return DU_LIEU_MAU


def render_copy_button(text_to_copy: str, label: str = "📋 Copy dàn số", key_suffix: str = "1"):
    payload = json.dumps(text_to_copy)
    components.html(
        f"""
        <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin:4px 0 6px 0;">
            <button id="btn_{key_suffix}" onclick="copyDan_{key_suffix}()" style="
                background: linear-gradient(135deg, #2563eb, #1d4ed8);
                color: #ffffff;
                border: none;
                border-radius: 8px;
                padding: 8px 16px;
                font-size: 14px;
                font-weight: 700;
                cursor: pointer;
                box-shadow: 0 3px 10px rgba(37, 99, 235, 0.35);
            ">{label}</button>
            <span id="status_{key_suffix}" style="font-size:13px; font-weight:600; color:#16a34a;"></span>
        </div>
        <script>
        function copyDan_{key_suffix}() {{
            const txt = {payload};
            const stEl = document.getElementById("status_{key_suffix}");
            if (navigator.clipboard && navigator.clipboard.writeText) {{
                navigator.clipboard.writeText(txt).then(() => {{
                    stEl.innerText = "✓ Đã copy!";
                }}).catch(() => {{
                    fallbackCopy_{key_suffix}(txt, stEl);
                }});
            }} else {{
                fallbackCopy_{key_suffix}(txt, stEl);
            }}
        }}
        function fallbackCopy_{key_suffix}(txt, stEl) {{
            const ta = document.createElement("textarea");
            ta.value = txt;
            ta.style.position = "fixed";
            ta.style.left = "-9999px";
            document.body.appendChild(ta);
            ta.select();
            try {{
                document.execCommand("copy");
                stEl.innerText = "✓ Đã copy!";
            }} catch (e) {{
                stEl.style.color = "#dc2626";
                stEl.innerText = "Bôi đen số và nhấn Ctrl+C.";
            }}
            document.body.removeChild(ta);
        }}
        </script>
        """,
        height=44,
    )


def render_dan_co_dong(dan_so: list[str], delimiter: str = " ", chip_class: str = "so-chip"):
    chips_html = "".join(f'<span class="{chip_class}">{s}</span>' for s in dan_so)
    chuoi_thuan = delimiter.join(dan_so)
    st.markdown(
        f"""
        <div class="dan-box">
            <div class="dan-chips">{chips_html}</div>
            <div class="copy-raw-text">{chuoi_thuan}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


DATE_PATTERN = re.compile(r"\b(\d{1,2}/\d{1,2}/\d{4})\b")


def nhan_dien_bac_giai(text_line: str) -> str | None:
    low = re.sub(r"\s+", " ", text_line.strip().lower())
    if not low:
        return None
    if "đặc biệt" in low or "dac biet" in low or low in ("đb", "db", "gđb", "gdb"):
        return "db"
    if "giải nhất" in low or "giai nhat" in low or low in ("g1",):
        return "g1"
    if "giải nhì" in low or "giai nhi" in low or low.startswith("g2"):
        return "g2"
    if "giải ba" in low or "giai ba" in low or low.startswith("g3"):
        return "g3"
    if "giải tư" in low or "giai tu" in low or low.startswith("g4"):
        return "g4"
    if "giải năm" in low or "giai nam" in low or low.startswith("g5"):
        return "g5"
    if "giải sáu" in low or "giai sau" in low or low.startswith("g6"):
        return "g6"
    if "giải bảy" in low or "giai bay" in low or low.startswith("g7"):
        return "g7"
    return None


def chia_deu_cho_bac_giai(digits_str: str, so_giai: int, do_dai_chuan: int) -> list[str]:
    clean = "".join(ch for ch in digits_str if ch.isdigit())
    if not clean:
        return ["0" * do_dai_chuan] * so_giai

    if len(clean) % so_giai == 0:
        step = len(clean) // so_giai
        return [clean[i * step:(i + 1) * step] for i in range(so_giai)]

    ket_qua = []
    idx = 0
    for _ in range(so_giai):
        if idx + do_dai_chuan <= len(clean):
            ket_qua.append(clean[idx:idx + do_dai_chuan])
            idx += do_dai_chuan
        elif idx < len(clean):
            ket_qua.append(clean[idx:].zfill(do_dai_chuan))
            idx = len(clean)
        else:
            ket_qua.append(ket_qua[-1] if ket_qua else "0" * do_dai_chuan)
    return ket_qua


def _tao_record_ngay(ngay_str: str, giai_27_list: list[str], kieu_nhap: str) -> dict | None:
    if not giai_27_list:
        return None
    giai_27 = tuple(giai_27_list[i] if i < len(giai_27_list) else giai_27_list[-1] for i in range(27))

    digits_105 = []
    for g_str in giai_27:
        for ch in g_str:
            if ch.isdigit():
                digits_105.append(int(ch))
                if len(digits_105) == 105:
                    break
        if len(digits_105) == 105:
            break
    while len(digits_105) < 105:
        digits_105.append(digits_105[-1] if digits_105 else 0)

    de_2so = giai_27[0].zfill(2)[-2:]
    return {
        "ngay": ngay_str,
        "giai_27": giai_27,
        "vi_tri_105": tuple(digits_105[:105]),
        "de_2so": de_2so,
        "kieu_nhap": kieu_nhap,
    }


def parse_tab_separated_line(line: str) -> dict | None:
    s = line.strip()
    if not s:
        return None
    m_date = DATE_PATTERN.search(s)
    if not m_date:
        return None

    ngay_str = m_date.group(1)
    sau_ngay = s[m_date.end():].strip()
    tokens = [t.strip() for t in re.split(r"[\t,;]+|\s+", sau_ngay) if t.strip()]

    giai_raw = []
    da_vao_giai = False
    for tok in tokens:
        digits_only = "".join(ch for ch in tok if ch.isdigit())
        if not da_vao_giai:
            if digits_only and len(digits_only) >= 2 and not re.search(r"[A-Za-zÀ-ỹ]", tok):
                da_vao_giai = True
                giai_raw.append(digits_only)
        else:
            if digits_only:
                giai_raw.append(digits_only)

    if not giai_raw:
        return None
    giai_27 = [giai_raw[i] if i < len(giai_raw) else giai_raw[-1] for i in range(27)]
    return _tao_record_ngay(ngay_str, giai_27, "Tab-separated")


def parse_nhieu_dong_bac_giai(block_text: str, ngay_mac_dinh: str) -> dict | None:
    s = block_text.strip()
    if not s:
        return None

    m_date = DATE_PATTERN.search(s)
    ngay_str = m_date.group(1) if m_date else ngay_mac_dinh

    bac_digits = {k: [] for k, _, _ in CAU_HINH_BAC_GIAI}
    current_bac = None
    unlabeled_digits = []

    for raw_line in s.splitlines():
        ln = raw_line.strip()
        if not ln or DATE_PATTERN.fullmatch(ln):
            continue

        bac_moi = nhan_dien_bac_giai(ln)
        if bac_moi is not None:
            current_bac = bac_moi
            after_label = re.sub(r"^[^\d]+", "", ln)
            d_inline = "".join(ch for ch in after_label if ch.isdigit())
            if d_inline:
                bac_digits[current_bac].append(d_inline)
            continue

        d_only = "".join(ch for ch in ln if ch.isdigit())
        if d_only:
            if current_bac is not None:
                bac_digits[current_bac].append(d_only)
            else:
                unlabeled_digits.append(d_only)

    if all(not v for v in bac_digits.values()) and unlabeled_digits:
        idx_u = 0
        for bac_key, so_g, _ in CAU_HINH_BAC_GIAI:
            chunk = unlabeled_digits[idx_u:idx_u + so_g]
            if chunk:
                bac_digits[bac_key].append("".join(chunk))
                idx_u += so_g

    giai_27_tong = []
    for bac_key, so_g, do_dai in CAU_HINH_BAC_GIAI:
        joined_d = "".join(bac_digits[bac_key])
        giai_27_tong.extend(chia_deu_cho_bac_giai(joined_d, so_g, do_dai))

    return _tao_record_ngay(ngay_str, giai_27_tong[:27], "Nhiều dòng chia giải")


def chuan_hoa_du_lieu_tong_hop(raw_text: str, ngay_chon_nhieu_dong: str) -> tuple[dict, ...]:
    records = []
    multi_buffer = []

    def flush_multi():
        if multi_buffer:
            rec = parse_nhieu_dong_bac_giai("\n".join(multi_buffer), ngay_chon_nhieu_dong)
            if rec is not None:
                records.append(rec)
            multi_buffer.clear()

    for line in raw_text.splitlines():
        s = line.strip()
        if not s:
            continue

        has_date = DATE_PATTERN.search(s) is not None
        num_chunks = re.findall(r"\d+", s)
        if has_date and len(num_chunks) >= 5:
            flush_multi()
            rec = parse_tab_separated_line(s)
            if rec is not None:
                records.append(rec)
        elif has_date and len(num_chunks) <= 3 and multi_buffer:
            flush_multi()
            multi_buffer.append(s)
        elif nhan_dien_bac_giai(s) == "db" and any(nhan_dien_bac_giai(x) == "db" for x in multi_buffer):
            flush_multi()
            multi_buffer.append(s)
        else:
            multi_buffer.append(s)

    flush_multi()
    return tuple(records)


def trich_2so_theo_muc_tieu(giai_27: tuple[str, ...], muc_tieu_keys: tuple[str, ...]) -> tuple[list[str], str]:
    keys = muc_tieu_keys if muc_tieu_keys else ("duoi_db",)
    tap_nhay: list[str] = []
    cua_da_lay = set()
    mo_ta_parts: list[str] = []

    for k in keys:
        cfg = DANH_SACH_MUC_TIEU_GIAI.get(k)
        if not cfg:
            continue
        ten_mt, idxs_giai, kieu_lay = cfg
        vals_mt: list[str] = []
        for g_i in idxs_giai:
            s_giai = "".join(ch for ch in giai_27[g_i] if ch.isdigit())
            if not s_giai:
                continue
            if len(s_giai) < 2:
                s_giai = s_giai.zfill(2)
            if kieu_lay == "tail":
                v_tail = s_giai[-2:]
                vals_mt.append(v_tail)
                if (g_i, "tail") not in cua_da_lay:
                    cua_da_lay.add((g_i, "tail"))
                    tap_nhay.append(v_tail)
            elif kieu_lay == "head":
                v_head = s_giai[:2]
                vals_mt.append(v_head)
                if (g_i, "head") not in cua_da_lay:
                    cua_da_lay.add((g_i, "head"))
                    tap_nhay.append(v_head)
            else:
                v_head = s_giai[:2]
                v_tail = s_giai[-2:]
                vals_mt.append(v_head)
                vals_mt.append(v_tail)
                if (g_i, "head") not in cua_da_lay:
                    cua_da_lay.add((g_i, "head"))
                    tap_nhay.append(v_head)
                if (g_i, "tail") not in cua_da_lay:
                    cua_da_lay.add((g_i, "tail"))
                    tap_nhay.append(v_tail)
        if vals_mt:
            ten_ngan = ten_mt.split(" (")[0]
            mo_ta_parts.append(f"{ten_ngan}: {','.join(vals_mt)}")

    return tap_nhay, " | ".join(mo_ta_parts)


def kiem_chung_chi_tiet_1_cau(
    ds_ngay: tuple[dict, ...],
    muc_tieu_keys: tuple[str, ...],
    vt_idx: int,
    tien: int,
    lui: int,
    bong_idx: int,
    cd_name: str,
) -> tuple[pd.DataFrame, dict]:
    n = len(ds_ngay)
    cd_pos = CD_IDX[cd_name] - 1
    bong_name = CAC_CHE_DO_BONG[bong_idx]
    so_cua = tinh_so_cua_danh(muc_tieu_keys)

    target_2so_list = []
    target_label_list = []
    target_masks = []
    for d_i in range(n):
        ds2, lbl = trich_2so_theo_muc_tieu(ds_ngay[d_i]["giai_27"], muc_tieu_keys)
        target_2so_list.append(ds2)
        target_label_list.append(lbl)
        mc = mt = md = mu = 0
        for s2 in ds2:
            sm = SO_MASKS[int(s2)]
            mc |= sm[1]
            mt |= sm[2]
            md |= sm[3]
            mu |= sm[4]
        target_masks.append((mc, mt, md, mu))

    rows = []
    dung_tong = 0
    streak = 0
    max_streak = 0
    miss_streak = 0
    max_miss = 0
    do_dai_dai = []

    for i in range(n - 1):
        val_vt = ds_ngay[i]["vi_tri_105"][vt_idx]
        m_dai, str_dai = DAI_LOOKUP[val_vt][tien][lui][bong_idx]
        do_dai_dai.append(len(str_dai))
        mask_sau = target_masks[i + 1][cd_pos]
        ok = bool(m_dai & mask_sau)

        if ok:
            dung_tong += 1
            streak += 1
            miss_streak = 0
            if streak > max_streak:
                max_streak = streak
        else:
            streak = 0
            miss_streak += 1
            if miss_streak > max_miss:
                max_miss = miss_streak

        so_trung_list = [s2 for s2 in target_2so_list[i + 1] if (SO_MASKS[int(s2)][cd_pos + 1] & m_dai)]
        so_loai_ky = lay_chu_so_loai(str_dai)
        rows.append({
            "Kỳ soi": f"{ds_ngay[i]['ngay']} -> {ds_ngay[i + 1]['ngay']}",
            "VT": f"VT{vt_idx + 1:03d} = {val_vt}",
            "Cầu & Bóng": f"T{tien}-L{lui} | {bong_name}",
            "Dải sinh ra": f"{str_dai} ({len(str_dai)} số)",
            "Loại số": ", ".join(str(x) for x in so_loai_ky) if so_loai_ky else "-",
            "Giải kỳ sau": target_label_list[i + 1],
            "Số khớp": ", ".join(so_trung_list) if so_trung_list else "-",
            "Kết quả": "ĐÚNG" if ok else "TRƯỢT",
            "Chuỗi ăn/xịt": f"Ăn {streak}" if ok else f"Xịt {miss_streak}",
        })

    val_vt_cuoi = ds_ngay[-1]["vi_tri_105"][vt_idx]
    _, str_dai_tiep = DAI_LOOKUP[val_vt_cuoi][tien][lui][bong_idx]
    dan_2so_tiep = tao_dan_2so_tu_dai_chu_so(cd_name, str_dai_tiep)
    so_loai_tiep = lay_chu_so_loai(str_dai_tiep)

    tong_soi = max(1, n - 1)
    ty_le_thuc = round((dung_tong / tong_soi) * 100, 2)
    avg_len = round(sum(do_dai_dai) / len(do_dai_dai), 2) if do_dai_dai else 0.0
    ky_vong_tb = ky_vong_ly_thuyet_pct(cd_name, round(avg_len), so_cua)

    return pd.DataFrame(rows), {
        "tong_soi": n - 1,
        "dung": dung_tong,
        "ty_le_thuc": ty_le_thuc,
        "ky_vong_tb": ky_vong_tb,
        "chenh_lech": round(ty_le_thuc - ky_vong_tb, 2),
        "max_streak": max_streak,
        "max_miss": max_miss,
        "streak_hien_tai": streak,
        "miss_hien_tai": miss_streak,
        "avg_len": avg_len,
        "val_vt_cuoi": val_vt_cuoi,
        "str_dai_tiep": str_dai_tiep,
        "dan_2so_tiep": dan_2so_tiep,
        "so_loai_tiep": so_loai_tiep,
    }


@st.cache_data(show_spinner=False)
def quet_vi_tri_theo_trang_thai_ky_cuoi(
    ds_ngay: tuple[dict, ...],
    muc_tieu_keys: tuple[str, ...],
    so_vitri_dung: int,
    cd_name: str,
    bong_ui: str,
    tien_fixed: int | None,
    lui_fixed: int | None,
):
    n = len(ds_ngay)
    max_vt = max(1, min(105, int(so_vitri_dung)))
    tong_soi = max(1, n - 1)
    cd_pos = CD_IDX[cd_name] - 1
    so_cua = tinh_so_cua_danh(muc_tieu_keys)

    target_masks = []
    for d_i in range(n):
        ds2, _ = trich_2so_theo_muc_tieu(ds_ngay[d_i]["giai_27"], muc_tieu_keys)
        mc = mt = md = mu = 0
        for s2 in ds2:
            sm = SO_MASKS[int(s2)]
            mc |= sm[1]
            mt |= sm[2]
            md |= sm[3]
            mu |= sm[4]
        target_masks.append((mc, mt, md, mu))

    bong_indices = list(range(3)) if bong_ui == "Tất cả bóng" else [CAC_CHE_DO_BONG.index(bong_ui)]
    tien_list = [tien_fixed] if tien_fixed is not None else list(range(5))
    lui_list = [lui_fixed] if lui_fixed is not None else list(range(5))

    ket_qua = []
    for b_idx in bong_indices:
        b_name = CAC_CHE_DO_BONG[b_idx]
        for t in tien_list:
            for l in lui_list:
                for vt_i in range(max_vt):
                    dung = 0
                    streak = 0
                    miss = 0
                    for i in range(n - 1):
                        val_i = ds_ngay[i]["vi_tri_105"][vt_i]
                        m_dai, _ = DAI_LOOKUP[val_i][t][l][b_idx]
                        if m_dai & target_masks[i + 1][cd_pos]:
                            dung += 1
                            streak += 1
                            miss = 0
                        else:
                            streak = 0
                            miss += 1

                    if streak >= 1:
                        trang_thai = "Đang ăn"
                    elif miss == 1:
                        trang_thai = "Vừa xịt"
                    else:
                        trang_thai = "Xịt >= 2 ngày"

                    val_cuoi = ds_ngay[-1]["vi_tri_105"][vt_i]
                    _, str_tiep = DAI_LOOKUP[val_cuoi][t][l][b_idx]
                    if len(str_tiep) >= 10:
                        continue

                    dan_2so_tiep = tao_dan_2so_tu_dai_chu_so(cd_name, str_tiep)
                    so_loai_list = lay_chu_so_loai(str_tiep)
                    so_loai_str = ", ".join(str(x) for x in so_loai_list) if so_loai_list else "-"
                    ty_le = round((dung / tong_soi) * 100, 2)
                    kv = ky_vong_ly_thuyet_pct(cd_name, len(str_tiep), so_cua)

                    ket_qua.append({
                        "Trạng thái": trang_thai,
                        "Vị trí": f"VT{vt_i + 1:03d}",
                        "_vt_idx": vt_i,
                        "Cầu": f"T{t}-L{l}",
                        "_tien": t,
                        "_lui": l,
                        "Bóng": b_name,
                        "_bong_idx": b_idx,
                        "Chế độ": cd_name,
                        "Tỷ lệ ăn (%)": ty_le,
                        "Kỳ vọng (%)": kv,
                        "Chênh lệch": round(ty_le - kv, 2),
                        "Ăn thông": streak,
                        "Xịt liên tiếp": miss,
                        "VT ngày cuối": f"{val_cuoi} -> {str_tiep} ({len(str_tiep)} số)",
                        "Dải dự đoán ngày tới": str_tiep,
                        "Số quân dải": len(str_tiep),
                        "Loại số": so_loai_str,
                        "_so_loai": so_loai_list,
                        "_dan_2so": dan_2so_tiep,
                    })

    ket_qua.sort(
        key=lambda x: (x["Tỷ lệ ăn (%)"], x["Chênh lệch"], x["Ăn thông"], -x["Xịt liên tiếp"]),
        reverse=True,
    )
    return ket_qua


@st.cache_data(show_spinner=False)
def xay_dung_ma_tran_105_vitri(
    ds_ngay: tuple[dict, ...],
    so_vitri_dung: int,
    muc_tieu_keys: tuple[str, ...],
):
    n = len(ds_ngay)
    max_vt = max(1, min(105, int(so_vitri_dung)))

    vt_seqs = []
    for vt_i in range(max_vt):
        seq = tuple(ds_ngay[d_i]["vi_tri_105"][vt_i] for d_i in range(n))
        vt_seqs.append((f"VT{vt_i + 1:03d}", seq))

    target_masks_per_day = []
    target_2so_per_day = []
    target_label_per_day = []
    ngay_list = []

    for d_i in range(n):
        ngay_list.append(ds_ngay[d_i]["ngay"])
        ds_2so, mo_ta = trich_2so_theo_muc_tieu(ds_ngay[d_i]["giai_27"], muc_tieu_keys)
        target_2so_per_day.append(tuple(ds_2so))
        target_label_per_day.append(mo_ta)

        m_c_all = 0
        m_t_all = 0
        m_d_all = 0
        m_u_all = 0
        for s2 in ds_2so:
            sm = SO_MASKS[int(s2)]
            m_c_all |= sm[1]
            m_t_all |= sm[2]
            m_d_all |= sm[3]
            m_u_all |= sm[4]
        target_masks_per_day.append((m_c_all, m_t_all, m_d_all, m_u_all))

    return (
        n,
        tuple(vt_seqs),
        tuple(target_masks_per_day),
        tuple(target_2so_per_day),
        tuple(target_label_per_day),
        tuple(ngay_list),
    )


def _tinh_chi_so_cau(h_slice: list[int], ty_le: float, streak_cur: int, hs_bong: float):
    gan_5 = h_slice[-5:]
    ty_5 = round((sum(gan_5) / len(gan_5)) * 100, 2) if gan_5 else 0.0

    gan_10 = h_slice[-10:]
    ty_10 = round((sum(gan_10) / len(gan_10)) * 100, 2) if gan_10 else 0.0

    miss_streak = 0
    for h in reversed(h_slice):
        if h == 0:
            miss_streak += 1
        else:
            break

    diem_chuan = (
        ty_le * 1.4
        + ty_10 * 1.2
        + ty_5 * 1.0
        + streak_cur * 14.0
        - (miss_streak * 22.0 if miss_streak >= 2 else miss_streak * 6.0)
    ) * hs_bong

    return ty_5, ty_10, miss_streak, round(diem_chuan, 2)


def thong_ke_che_do_tren_nguong_tuples(
    cau_tuples: list[tuple[str, int, float, float]],
    loai_che_do: str,
    nguong_cham_chuan: float,
):
    dem_xuat_hien = [0] * 10
    tong_trong_so = [0.0] * 10
    max_ty_le = [0.0] * 10

    for cd, mask, w, tl in cau_tuples:
        if cd == loai_che_do and tl >= nguong_cham_chuan:
            for d in range(10):
                if mask & (1 << d):
                    dem_xuat_hien[d] += 1
                    tong_trong_so[d] += w
                    if tl > max_ty_le[d]:
                        max_ty_le[d] = tl

    rows = []
    for d in range(10):
        rows.append({
            loai_che_do: str(d),
            f"Số cầu ≥{nguong_cham_chuan:g}%": dem_xuat_hien[d],
            "Điểm tổng hợp": round(tong_trong_so[d], 2),
            "Tỷ lệ cao nhất (%)": max_ty_le[d],
        })

    col_cnt = f"Số cầu ≥{nguong_cham_chuan:g}%"
    rows.sort(
        key=lambda x: (x[col_cnt], x["Điểm tổng hợp"], x["Tỷ lệ cao nhất (%)"], -int(x[loai_che_do])),
        reverse=True,
    )
    xep_hang = [int(r[loai_che_do]) for r in rows if r[col_cnt] > 0]
    return pd.DataFrame(rows), xep_hang


def tao_dan_rieng_va_dan_gop_tuples(
    cau_tuples: list[tuple[str, int, float, float]],
    xep_hang_map: dict[str, list[int]],
    nguong_cham_chuan: float,
    so_cham_lay: int,
    top_n_moi_che_do: int,
    so_quan_dan_rieng: int,
    dan_goc: list[str],
    chi_lay_trong_dan_goc_cho_rieng: bool = False,
) -> tuple[list[str], list[str]]:
    so_cham_lay = max(1, min(9, int(so_cham_lay)))
    top_n_moi_che_do = max(1, min(9, int(top_n_moi_che_do)))
    so_quan_dan_rieng = max(1, min(100, int(so_quan_dan_rieng)))

    cau_loc = [sig for sig in cau_tuples if sig[3] >= nguong_cham_chuan]
    if not cau_loc:
        return [], []

    cham_set = set(xep_hang_map.get("Chạm", [])[:so_cham_lay])
    top_sets = {
        "Chạm": set(xep_hang_map.get("Chạm", [])[:top_n_moi_che_do]),
        "Tổng": set(xep_hang_map.get("Tổng", [])[:top_n_moi_che_do]),
        "Đầu": set(xep_hang_map.get("Đầu", [])[:top_n_moi_che_do]),
        "Đuôi": set(xep_hang_map.get("Đuôi", [])[:top_n_moi_che_do]),
    }

    pool_rieng = sorted(set(dan_goc)) if (chi_lay_trong_dan_goc_cho_rieng and dan_goc) else [f"{n:02d}" for n in range(100)]
    scored_rieng = []

    for s in pool_rieng:
        idx = int(s)
        _, m_cham, m_tong, m_dau, m_duoi = SO_MASKS[idx]
        dau, duoi = idx // 10, idx % 10
        tong = (dau + duoi) % 10
        la_kep = (dau == duoi)

        diem = 0.0
        khop_cau = 0
        for cd, mask, w, _ in cau_loc:
            sm = m_cham if cd == "Chạm" else (m_tong if cd == "Tổng" else (m_dau if cd == "Đầu" else m_duoi))
            if sm & mask:
                he_so_kep = 2.0 if (cd == "Chạm" and la_kep) else 1.0
                diem += w * he_so_kep
                khop_cau += 2 if (cd == "Chạm" and la_kep) else 1

        khop_nhom = 0
        if ((dau in top_sets["Chạm"]) or (duoi in top_sets["Chạm"])):
            diem += 30.0
            khop_nhom += 1
        if tong in top_sets["Tổng"]:
            diem += 25.0
            khop_nhom += 1
        if dau in top_sets["Đầu"]:
            diem += 25.0
            khop_nhom += 1
        if duoi in top_sets["Đuôi"]:
            diem += 25.0
            khop_nhom += 1

        ok_cham = ((dau in cham_set) or (duoi in cham_set)) if cham_set else True
        if ok_cham:
            diem += 40.0

        scored_rieng.append((1 if ok_cham else 0, khop_nhom, khop_cau, diem, s))

    scored_rieng.sort(key=lambda x: (-x[0], -x[1], -x[2], -x[3], x[4]))
    dan_rieng = sorted(x[4] for x in scored_rieng[:so_quan_dan_rieng])

    dan_gop = sorted(set(dan_goc) & set(dan_rieng))
    return dan_rieng, dan_gop


def _chon_dan_tu_tin_hieu(tin_hieu: list[dict], so_luong_dan: int) -> list[str]:
    if not tin_hieu:
        return []
    so_luong_dan = max(1, min(100, int(so_luong_dan)))
    scored = []
    for num, m_cham, m_tong, m_dau, m_duoi in SO_MASKS:
        idx = int(num)
        la_kep = (idx // 10) == (idx % 10)
        diem = 0.0
        khop = 0
        for sig in tin_hieu:
            cd = sig["Chế độ"]
            sm = m_cham if cd == "Chạm" else (m_tong if cd == "Tổng" else (m_dau if cd == "Đầu" else m_duoi))
            if sm & sig["_mask"]:
                he_so_kep = 2.0 if (cd == "Chạm" and la_kep) else 1.0
                diem += sig["_w"] * he_so_kep
                khop += 2 if (cd == "Chạm" and la_kep) else 1
        scored.append((khop, diem, num))
    scored.sort(key=lambda x: (-x[0], -x[1], x[2]))
    return sorted(x[2] for x in scored[:so_luong_dan])


@st.cache_data(show_spinner=False)
def phan_tich_105_vitri_theo_giai(
    ds_ngay: tuple[dict, ...],
    so_vitri_dung: int,
    muc_tieu_keys: tuple[str, ...],
    che_do_bong_ui: str,
    nguong_ty_le: float,
    nguong_cham_chuan: float,
    yeu_cau_an_thong: bool,
    loai_cau_truot_2ngay: bool,
    cho_phep_du_phong: bool,
    so_luong_dan: int,
    so_cham_lay: int,
    so_cham_ghep_trong: int,
    top_n_moi_che_do: int,
    so_quan_dan_rieng: int,
    chi_lay_trong_dan_goc_cho_rieng: bool,
):
    n, vt_seqs, target_masks, target_2so_list, target_label_list, ngay_list = xay_dung_ma_tran_105_vitri(
        ds_ngay, so_vitri_dung, muc_tieu_keys
    )
    tong_soi = n - 1
    so_cua = tinh_so_cua_danh(muc_tieu_keys)
    tien_lui_range = tuple((t, l) for t in range(5) for l in range(5))

    all_combos = []
    for bong_idx, bong_name in enumerate(CAC_CHE_DO_BONG):
        hs_bong = 1.0 if bong_name == "Không" else 0.98
        for tien, lui in tien_lui_range:
            for cd_name in CAC_CHE_DO:
                cd_pos = CD_IDX[cd_name] - 1
                for vt_label, vt_seq in vt_seqs:
                    vt_idx_num = int(vt_label[2:]) - 1
                    hits = [0] * tong_soi
                    dung = 0
                    streak_cur = 0
                    for i in range(tong_soi):
                        m_dai, _ = DAI_LOOKUP[vt_seq[i]][tien][lui][bong_idx]
                        if m_dai & target_masks[i + 1][cd_pos]:
                            hits[i] = 1
                            dung += 1
                            streak_cur += 1
                        else:
                            streak_cur = 0

                    ty_le = round((dung / tong_soi) * 100, 2) if tong_soi else 0.0
                    ty_5, ty_10, miss_streak, diem_chuan = _tinh_chi_so_cau(hits, ty_le, streak_cur, hs_bong)
                    m_cuoi, str_cuoi = DAI_LOOKUP[vt_seq[-1]][tien][lui][bong_idx]

                    if len(str_cuoi) >= 10:
                        continue

                    ky_vong_pct = ky_vong_ly_thuyet_pct(cd_name, len(str_cuoi), so_cua)

                    all_combos.append({
                        "bong_idx": bong_idx,
                        "bong": bong_name,
                        "hs_bong": hs_bong,
                        "tien": tien,
                        "lui": lui,
                        "cd": cd_name,
                        "vt_label": vt_label,
                        "vt_idx": vt_idx_num,
                        "vt_seq": vt_seq,
                        "hits": hits,
                        "ty_le": ty_le,
                        "ky_vong_pct": ky_vong_pct,
                        "chenh_kv": round(ty_le - ky_vong_pct, 2),
                        "ty_5": ty_5,
                        "ty_10": ty_10,
                        "streak_cur": streak_cur,
                        "miss_streak": miss_streak,
                        "diem_chuan": diem_chuan,
                        "dung": dung,
                        "m_cuoi": m_cuoi,
                        "str_cuoi": str_cuoi,
                    })

    best_bong = "Không"
    best_score = -1.0
    for b_i, b_name in enumerate(CAC_CHE_DO_BONG):
        sub_c = [c for c in all_combos if c["bong_idx"] == b_i]
        if not sub_c:
            continue
        sum_tl = sum(c["ty_le"] for c in sub_c)
        max_tl = max(c["ty_le"] for c in sub_c)
        max_st = max(c["streak_cur"] for c in sub_c)
        dat_chuan = sum(1 for c in sub_c if c["ty_le"] >= nguong_ty_le and c["streak_cur"] >= 1)
        sc = dat_chuan * 25.0 + max_tl * 0.5 + (sum_tl / len(sub_c)) * 0.4 + max_st * 4.0
        if sc > best_score:
            best_score = sc
            best_bong = b_name

    che_do_bong_thuc_te = (
        best_bong if che_do_bong_ui == "Tự động chọn 1 bóng ăn cao nhất" else che_do_bong_ui
    )

    if che_do_bong_thuc_te == "Tự động (Gom mọi bóng ăn cao)":
        active_combos = all_combos
    else:
        active_combos = [c for c in all_combos if c["bong"] == che_do_bong_thuc_te]

    bang_cau = []
    tin_hieu = []
    ung_vien = []
    cau_dat_cham_chuan = []
    cau_cham_tuples_cuoi = []

    for c in active_combos:
        ok_tl = c["ty_le"] >= nguong_ty_le
        ok_st = (c["streak_cur"] >= 1) if yeu_cau_an_thong else True
        ok_not_broken = (c["miss_streak"] < 2) if loai_cau_truot_2ngay else True
        w = max(1.0, c["diem_chuan"])

        row_item = {
            "Bóng": c["bong"],
            "Vị trí": c["vt_label"],
            "Cầu": f"Tiến {c['tien']} - Lùi {c['lui']}",
            "Chế độ": c["cd"],
            "Điểm chuẩn": c["diem_chuan"],
            "Tỷ lệ ăn (%)": c["ty_le"],
            "Kỳ vọng (%)": c["ky_vong_pct"],
            "Chênh lệch": c["chenh_kv"],
            "Ăn 10N (%)": c["ty_10"],
            "Ăn 5N (%)": c["ty_5"],
            "Ăn thông": c["streak_cur"],
            "Xịt liên tiếp": c["miss_streak"],
            "Đúng/Tổng": f"{c['dung']}/{tong_soi}",
            "Số quân dải": len(c["str_cuoi"]),
            "Dải số": c["str_cuoi"],
            "_w": w,
            "_mask": c["m_cuoi"],
            "_vt_idx": c["vt_idx"],
            "_tien": c["tien"],
            "_lui": c["lui"],
            "_bong_idx": c["bong_idx"],
        }
        ung_vien.append(row_item)
        if c["ty_le"] >= nguong_cham_chuan and ok_not_broken:
            cau_dat_cham_chuan.append(row_item)
            cau_cham_tuples_cuoi.append((c["cd"], c["m_cuoi"], w, c["ty_le"]))
        if ok_tl and ok_st and ok_not_broken:
            bang_cau.append(row_item)
            tin_hieu.append(row_item)

    bang_cau.sort(key=lambda x: (x["Điểm chuẩn"], x["Tỷ lệ ăn (%)"], x["Ăn thông"]), reverse=True)
    tin_hieu_chuan = sorted(tin_hieu, key=lambda x: (x["Điểm chuẩn"], x["Tỷ lệ ăn (%)"], x["Ăn thông"]), reverse=True)[:45]

    if not tin_hieu_chuan and cho_phep_du_phong and ung_vien:
        ung_vien_loc = [x for x in ung_vien if (x["Xịt liên tiếp"] < 2 or not loai_cau_truot_2ngay)]
        pool_uv = ung_vien_loc if ung_vien_loc else ung_vien
        pool_uv.sort(key=lambda x: (x["Điểm chuẩn"], x["Tỷ lệ ăn (%)"], x["Ăn thông"]), reverse=True)
        tin_hieu_chuan = pool_uv[:25]
        if not bang_cau:
            bang_cau = tin_hieu_chuan

    dan_ky_toi = _chon_dan_tu_tin_hieu(tin_hieu_chuan, so_luong_dan)
    df_cau = pd.DataFrame([{k: v for k, v in x.items() if not k.startswith("_")} for x in bang_cau])

    df_cham_map = {}
    xep_hang_cham_map = {}
    for tc in CAC_CHE_DO:
        df_tc, xh_tc = thong_ke_che_do_tren_nguong_tuples(cau_cham_tuples_cuoi, tc, nguong_cham_chuan)
        df_cham_map[tc] = df_tc
        xep_hang_cham_map[tc] = xh_tc

    cham_ghep_ky_toi = xep_hang_cham_map.get("Chạm", [])[:so_cham_ghep_trong]
    dan_ghep_trong_ky_toi = tao_dan_ghep_trong(cham_ghep_ky_toi)

    dan_lich_su_goc: dict[int, set[str]] = {}
    dan_lich_su_rieng: dict[int, set[str]] = {}
    dan_lich_su_gop: dict[int, set[str]] = {}
    dan_lich_su_ghep_trong: dict[int, set[str]] = {}

    for k in range(2, n - 1):
        sig_k = []
        uv_k = []
        cau_cham_k_tuples = []

        for c in active_combos:
            h_slice = c["hits"][:k]
            dung_k = sum(h_slice)
            st_k = 0
            for h in reversed(h_slice):
                if h == 1:
                    st_k += 1
                else:
                    break
            tl_k = round((dung_k / k) * 100, 2)
            _, _, miss_k, dc_k = _tinh_chi_so_cau(h_slice, tl_k, st_k, c["hs_bong"])
            m_k, str_k = DAI_LOOKUP[c["vt_seq"][k]][c["tien"]][c["lui"]][c["bong_idx"]]
            if len(str_k) >= 10:
                continue
            w_k = max(1.0, dc_k)
            ok_nb_k = (miss_k < 2) if loai_cau_truot_2ngay else True

            it = {"Chế độ": c["cd"], "_w": w_k, "_mask": m_k, "dc": dc_k, "tl": tl_k, "st": st_k, "miss": miss_k}
            uv_k.append(it)
            if tl_k >= nguong_cham_chuan and ok_nb_k:
                cau_cham_k_tuples.append((c["cd"], m_k, w_k, tl_k))
            if tl_k >= nguong_ty_le and ((st_k >= 1) if yeu_cau_an_thong else True) and ok_nb_k:
                sig_k.append(it)

        sig_k = sorted(sig_k, key=lambda x: (x["dc"], x["tl"], x["st"]), reverse=True)[:45]
        if not sig_k and cho_phep_du_phong and uv_k:
            uv_loc = [x for x in uv_k if (x["miss"] < 2 or not loai_cau_truot_2ngay)]
            pool_k = uv_loc if uv_loc else uv_k
            pool_k.sort(key=lambda x: (x["dc"], x["tl"], x["st"]), reverse=True)
            sig_k = pool_k[:25]

        dan_goc_k = _chon_dan_tu_tin_hieu(sig_k, so_luong_dan)
        dan_lich_su_goc[k] = set(dan_goc_k)

        if cau_cham_k_tuples:
            xh_k_map = {}
            for tc in CAC_CHE_DO:
                _, xh_tc_k = thong_ke_che_do_tren_nguong_tuples(cau_cham_k_tuples, tc, nguong_cham_chuan)
                xh_k_map[tc] = xh_tc_k
            d_rieng_k, d_gop_k = tao_dan_rieng_va_dan_gop_tuples(
                cau_tuples=cau_cham_k_tuples,
                xep_hang_map=xh_k_map,
                nguong_cham_chuan=nguong_cham_chuan,
                so_cham_lay=so_cham_lay,
                top_n_moi_che_do=top_n_moi_che_do,
                so_quan_dan_rieng=so_quan_dan_rieng,
                dan_goc=dan_goc_k,
                chi_lay_trong_dan_goc_cho_rieng=chi_lay_trong_dan_goc_cho_rieng,
            )
            dan_lich_su_rieng[k] = set(d_rieng_k)
            dan_lich_su_gop[k] = set(d_gop_k)

            cham_ghep_k = xh_k_map.get("Chạm", [])[:so_cham_ghep_trong]
            dan_lich_su_ghep_trong[k] = set(tao_dan_ghep_trong(cham_ghep_k))
        else:
            dan_lich_su_rieng[k] = set()
            dan_lich_su_gop[k] = set()
            dan_lich_su_ghep_trong[k] = set()

    return {
        "n_days": n,
        "tong_soi": tong_soi,
        "best_bong": best_bong,
        "che_do_bong_thuc_te": che_do_bong_thuc_te,
        "tong_cau_xet": len(active_combos),
        "df_cau": df_cau,
        "cau_dat_cham_chuan": cau_dat_cham_chuan,
        "cau_cham_tuples": cau_cham_tuples_cuoi,
        "df_cham_map": df_cham_map,
        "xep_hang_cham_map": xep_hang_cham_map,
        "dan_ky_toi": dan_ky_toi,
        "cham_ghep_ky_toi": cham_ghep_ky_toi,
        "dan_ghep_trong_ky_toi": dan_ghep_trong_ky_toi,
        "dan_lich_su_goc": dan_lich_su_goc,
        "dan_lich_su_rieng": dan_lich_su_rieng,
        "dan_lich_su_gop": dan_lich_su_gop,
        "dan_lich_su_ghep_trong": dan_lich_su_ghep_trong,
        "target_2so_list": target_2so_list,
        "target_label_list": target_label_list,
        "ngay_list": ngay_list,
    }


def tinh_diem_go_reset(
    so_luong_so: int,
    lo_don_hien_tai: int,
    so_tay_thua_lien_tiep: int,
    diem_khoi_dau: int,
    lai_bu_toi_thieu: int,
    so_cua_danh: int = 1,
) -> dict:
    so_cua_danh = max(1, int(so_cua_danh))
    if so_luong_so <= 0:
        return {"diem": 0, "goc": 0, "trung": 0, "lai_neu_an": 0, "loai": "Nghỉ"}

    chi_phi_1_diem = so_luong_so * so_cua_danh * GIA_1_DIEM
    chenh_1_diem = TIEN_TRUNG_1_DIEM - chi_phi_1_diem

    if lo_don_hien_tai <= 0 or so_tay_thua_lien_tiep <= 0:
        diem = diem_khoi_dau
        loai = "Mức gốc"
    else:
        if chenh_1_diem > 0:
            diem_go = math.ceil((lo_don_hien_tai + lai_bu_toi_thieu) / chenh_1_diem)
        else:
            diem_go = diem_khoi_dau
        diem = max(diem_khoi_dau, diem_go)
        loai = f"Gỡ thua #{so_tay_thua_lien_tiep}"

    goc = diem * chi_phi_1_diem
    trung_1_nhay = diem * TIEN_TRUNG_1_DIEM
    lai_neu_an = trung_1_nhay - goc - lo_don_hien_tai
    return {"diem": diem, "goc": goc, "trung": trung_1_nhay, "lai_neu_an": lai_neu_an, "loai": loai}


def dung_bang_lich_su_va_von(
    ds_ngay: tuple[dict, ...],
    dan_lich_su: dict[int, set[str]],
    target_2so_list: tuple[tuple[str, ...], ...],
    target_label_list: tuple[str, ...],
    ngay_list: tuple[str, ...],
    diem_khoi_dau: int,
    lai_bu_toi_thieu: int,
    von_ban_dau: int,
    moc_chot_lai: int,
    so_cua_danh: int = 1,
):
    rows = []
    von_hien_tai = von_ban_dau
    lo_don = 0
    thua_lien_tiep = 0
    max_thua_lien_tiep = 0
    so_lan_vuot_2ngay_truot = 0
    an_cnt = 0
    truot_cnt = 0
    so_cua_danh = max(1, int(so_cua_danh))

    for k in range(2, len(ds_ngay) - 1):
        dan_k = dan_lich_su.get(k, set())
        ky_label = f"{ngay_list[k + 1]} (#{k + 2})"
        ds_nhay_sau = target_2so_list[k + 1]
        mo_ta_sau = target_label_list[k + 1] or "-"

        if not dan_k:
            rows.append({
                "Ngày": ky_label, "Số dàn": 0, "Nhân giải": f"x{so_cua_danh}", "Giải đã chọn": mo_ta_sau,
                "Điểm": 0, "Gốc": "0đ", "Trúng": "0đ",
                "Lãi/Lỗ ngày": "+0đ", "Vốn": f"{von_hien_tai:,}đ", "Lũy kế": f"{von_hien_tai - von_ban_dau:+,}đ",
                "KQ": "NGHỈ", "Chốt": "ĐẠT" if (von_hien_tai - von_ban_dau) >= moc_chot_lai else "-",
            })
            continue

        plan = tinh_diem_go_reset(
            len(dan_k), lo_don, thua_lien_tiep, diem_khoi_dau, lai_bu_toi_thieu, so_cua_danh=so_cua_danh
        )
        goc_tay = plan["goc"]
        nhay_trung = [s for s in ds_nhay_sau if s in dan_k]
        so_nhay = len(nhay_trung)

        if so_nhay > 0:
            an_cnt += 1
            trung_tay = plan["diem"] * TIEN_TRUNG_1_DIEM * so_nhay
            lai_tay = trung_tay - goc_tay - lo_don
            von_hien_tai = von_hien_tai - goc_tay + trung_tay
            lo_don = 0
            thua_lien_tiep = 0
            kq = f"ĂN {so_nhay} nháy ({','.join(nhay_trung)}) - Reset"
        else:
            truot_cnt += 1
            trung_tay = 0
            lai_tay = -goc_tay
            von_hien_tai -= goc_tay
            lo_don += goc_tay
            thua_lien_tiep += 1
            if thua_lien_tiep > max_thua_lien_tiep:
                max_thua_lien_tiep = thua_lien_tiep
            if thua_lien_tiep > 2:
                so_lan_vuot_2ngay_truot += 1
            kq = f"TRƯỢT (Chuỗi {thua_lien_tiep})"

        luy_ke = von_hien_tai - von_ban_dau
        rows.append({
            "Ngày": ky_label, "Số dàn": len(dan_k), "Nhân giải": f"x{so_cua_danh}",
            "Giải đã chọn": mo_ta_sau, "Điểm": plan["diem"],
            "Gốc": f"{goc_tay:,}đ", "Trúng": f"{trung_tay:,}đ", "Lãi/Lỗ ngày": f"{lai_tay:+,}đ",
            "Vốn": f"{von_hien_tai:,}đ", "Lũy kế": f"{luy_ke:+,}đ", "KQ": kq,
            "Chốt": "ĐẠT" if luy_ke >= moc_chot_lai else "-",
        })

    tong = an_cnt + truot_cnt
    return pd.DataFrame(rows), {
        "an": an_cnt,
        "truot": truot_cnt,
        "ty_le": round((an_cnt / tong) * 100, 2) if tong else 0.0,
        "von": von_hien_tai,
        "luy_ke": von_hien_tai - von_ban_dau,
        "chot": (von_hien_tai - von_ban_dau) >= moc_chot_lai,
        "lo_don": lo_don,
        "thua_lien_tiep": thua_lien_tiep,
        "max_thua": max_thua_lien_tiep,
        "vuot_2ngay": so_lan_vuot_2ngay_truot,
    }


if "raw_multi_text" not in st.session_state:
    st.session_state.raw_multi_text = doc_du_lieu_tu_may()
if "quick_add_multi" not in st.session_state:
    st.session_state.quick_add_multi = ""
if "bang_dan_loai" not in st.session_state:
    st.session_state.bang_dan_loai = []
if "cap_vt_co_dinh_text" not in st.session_state:
    st.session_state.cap_vt_co_dinh_text = ", ".join(
        f"{a + 1:03d}-{b + 1:03d}" for a, b in CAP_VI_TRI_CO_DINH_MAC_DINH
    )
if "chuan_100_selected_keys" not in st.session_state:
    st.session_state.chuan_100_selected_keys = []
if "chuan_100_ms_widget" not in st.session_state:
    st.session_state.chuan_100_ms_widget = []
if "chuan_100_last_top_n" not in st.session_state:
    st.session_state.chuan_100_last_top_n = None


def them_va_luu_du_lieu():
    val = st.session_state.quick_add_multi.strip()
    if val:
        current = st.session_state.raw_multi_text.rstrip()
        updated = f"{current}\n{val}" if current else val
        st.session_state.raw_multi_text = updated
        luu_du_lieu_ra_may(updated)
    st.session_state.quick_add_multi = ""


def luu_danh_sach_hien_tai():
    luu_du_lieu_ra_may(st.session_state.raw_multi_text)


st.title("⚡ Soi Cầu 27 Giải / 105 Vị Trí — Dàn Chuẩn Nhất & Tab Soi Lô")

st.text_area(
    "⚡ Dán dữ liệu nhiều dòng theo từng giải (hoặc dòng Tab-separated), app tự chia giải & tự lưu máy:",
    key="quick_add_multi",
    height=130,
    placeholder=(
        "Đặc biệt\n94495\n"
        "Giải nhất\n61045\n"
        "Giải nhì\n3712328361\n"
        "Giải ba\n651513713602163342249646190071\n"
        "Giải tư\n6889259422500000\n"
        "Giải năm\n692648095179102891214735\n"
        "Giải sáu\n512375889\n"
        "Giải bảy\n50515257"
    ),
)

d_col1, d_col2, d_col3 = st.columns([1.2, 1.4, 1.4])
with d_col1:
    ngay_chon_nhieu_dong_dt = st.date_input(
        "Ngày cho dữ liệu (nếu chưa ghi ngày):",
        value=datetime.date(2026, 11, 23),
        format="DD/MM/YYYY",
    )
with d_col2:
    st.write("")
    st.button("💾 Thêm & Tự lưu vào máy", on_click=them_va_luu_du_lieu, type="primary")
with d_col3:
    st.write("")
    st.caption(f"File lưu máy: `{os.path.basename(FILE_LUU_MAY)}`")

ngay_chon_str = ngay_chon_nhieu_dong_dt.strftime("%d/%m/%Y")

with st.expander("📥 Danh sách dữ liệu đã lưu trên máy / Tải file", expanded=False):
    st.text_area(
        "Danh sách các ngày (cũ -> mới):",
        key="raw_multi_text",
        height=150,
        on_change=luu_danh_sach_hien_tai,
    )
    up_file = st.file_uploader("Tải .txt / .csv", type=["txt", "csv"])
    if up_file is not None:
        content_up = up_file.getvalue().decode("utf-8", errors="ignore")
        st.session_state.raw_multi_text = content_up
        luu_du_lieu_ra_may(content_up)
        st.rerun()

ds_ngay = chuan_hoa_du_lieu_tong_hop(st.session_state.raw_multi_text, ngay_chon_str)
if len(ds_ngay) < 2:
    st.warning("Cần ít nhất 2 ngày dữ liệu hợp lệ để phân tích lịch sử.")
    st.stop()

st.subheader("🎯 Chọn giải để đánh & kiểm chứng lịch sử")
all_mt_keys = list(DANH_SACH_MUC_TIEU_GIAI.keys())
default_mt_keys = ["duoi_db", "dau_db", "dau_g1", "duoi_g1"]

selected_mt_keys = st.multiselect(
    "Chọn các mục tiêu giải muốn soi & kiểm chứng lịch sử (tiền cược tự động nhân đúng theo tổng số giải đã chọn):",
    options=all_mt_keys,
    default=default_mt_keys,
    format_func=lambda k: DANH_SACH_MUC_TIEU_GIAI[k][0],
)
muc_tieu_tuple = tuple(selected_mt_keys) if selected_mt_keys else ("duoi_db",)
so_cua_danh = tinh_so_cua_danh(muc_tieu_tuple)

st.info(
    f"💰 Hệ số nhân tiền: **x{so_cua_danh} cửa/giải** | "
    f"Tổng số ngày dữ liệu: **{len(ds_ngay)} ngày** (soi được **{len(ds_ngay) - 1} kỳ chuyển tiếp**)"
)

c1, c2, c3, c4, c5 = st.columns(5)
with c1:
    so_vitri_dung = int(st.number_input("Số vị trí phân tích", min_value=1, max_value=105, value=105, step=1))
with c2:
    so_luong_dan = int(st.selectbox("Số lượng Dàn Gốc", [45, 50, 55, 60, 65, 70, 75, 80, 85], index=4))
with c3:
    diem_khoi_dau = int(st.number_input("Điểm khởi đầu (1đ = 1,000đ)", min_value=1, max_value=10000, value=5, step=1))
with c4:
    von_ban_dau = int(st.number_input("Vốn ban đầu (đ)", min_value=1000, max_value=100_000_000_000, value=5_000_000, step=100_000))
with c5:
    moc_chot_lai = int(st.number_input("Mốc chốt lãi (đ)", min_value=0, max_value=10_000_000_000, value=200_000, step=10_000))

with st.expander("⚙️ Bộ lọc cầu chuẩn, nhịp ≤2 ngày trượt & gỡ lãi", expanded=True):
    f1, f2, f3 = st.columns(3)
    with f1:
        nguong_ty_le = float(st.slider("Tỷ lệ ăn tối thiểu (%)", 50.0, 100.0, 95.0, 1.0))
    with f2:
        nguong_cham_chuan = float(st.slider("Ngưỡng Chạm chuẩn (95% – 100%)", 95.0, 100.0, 95.0, 0.5))
    with f3:
        lai_bu_toi_thieu = int(st.number_input("Lãi cộng thêm khi gỡ (đ)", min_value=0, max_value=100_000_000, value=10_000, step=1000))

    o1, o2, o3, o4 = st.columns(4)
    with o1:
        che_do_bong_ui = st.selectbox(
            "Bóng",
            ["Tự động (Gom mọi bóng ăn cao)", "Tự động chọn 1 bóng ăn cao nhất", "Không", "Bóng dương", "Bóng âm"],
        )
    with o2:
        yeu_cau_an_thong = st.checkbox("Chỉ lấy cầu đang ăn thông", value=True)
    with o3:
        loai_cau_truot_2ngay = st.checkbox("Loại cầu đang trượt ≥2 ngày", value=True)
    with o4:
        cho_phep_du_phong = st.checkbox("Lấy dự phòng khi chưa đủ ngưỡng", value=True)

with st.expander("🎯 Thiết lập Dàn Riêng, Dàn Ghép Trong & Dàn Gộp", expanded=True):
    rc1, rc2, rc3, rc4, rc5 = st.columns([1.0, 1.1, 1.2, 1.2, 1.1])
    with rc1:
        so_cham_lay = int(st.number_input("Số chạm lọc Riêng/Gộp", min_value=1, max_value=9, value=7, step=1))
    with rc2:
        so_cham_ghep_trong = int(st.number_input("Số chạm Ghép Trong", min_value=2, max_value=9, value=8, step=1))
    with rc3:
        top_n_moi_che_do = int(st.slider("Top mỗi chế độ", min_value=1, max_value=9, value=9, step=1))
    with rc4:
        so_quan_dan_rieng = int(
            st.selectbox(
                "Số lượng Dàn Riêng",
                [25, 35, 45, 50, 55, 60, 65, 70, 75, 80, 85],
                index=6,
            )
        )
    with rc5:
        st.write("")
        chi_lay_trong_dan_goc_cho_rieng = st.checkbox("Riêng chỉ lấy trong Gốc", value=False)

kq_pt = phan_tich_105_vitri_theo_giai(
    ds_ngay=ds_ngay,
    so_vitri_dung=so_vitri_dung,
    muc_tieu_keys=muc_tieu_tuple,
    che_do_bong_ui=che_do_bong_ui,
    nguong_ty_le=nguong_ty_le,
    nguong_cham_chuan=nguong_cham_chuan,
    yeu_cau_an_thong=yeu_cau_an_thong,
    loai_cau_truot_2ngay=loai_cau_truot_2ngay,
    cho_phep_du_phong=cho_phep_du_phong,
    so_luong_dan=so_luong_dan,
    so_cham_lay=so_cham_lay,
    so_cham_ghep_trong=so_cham_ghep_trong,
    top_n_moi_che_do=top_n_moi_che_do,
    so_quan_dan_rieng=so_quan_dan_rieng,
    chi_lay_trong_dan_goc_cho_rieng=chi_lay_trong_dan_goc_cho_rieng,
)

dan_chon = kq_pt["dan_ky_toi"]
df_cau = kq_pt["df_cau"]
cau_dat_cham_chuan = kq_pt["cau_dat_cham_chuan"]
df_cham_map = kq_pt["df_cham_map"]
xep_hang_cham_map = kq_pt["xep_hang_cham_map"]
cham_ghep_ky_toi = kq_pt["cham_ghep_ky_toi"]
dan_ghep_trong = kq_pt["dan_ghep_trong_ky_toi"]

dan_rieng, dan_gop = tao_dan_rieng_va_dan_gop_tuples(
    cau_tuples=kq_pt["cau_cham_tuples"],
    xep_hang_map=xep_hang_cham_map,
    nguong_cham_chuan=nguong_cham_chuan,
    so_cham_lay=so_cham_lay,
    top_n_moi_che_do=top_n_moi_che_do,
    so_quan_dan_rieng=so_quan_dan_rieng,
    dan_goc=dan_chon,
    chi_lay_trong_dan_goc_cho_rieng=chi_lay_trong_dan_goc_cho_rieng,
)

df_ls_goc, tom_tat_goc = dung_bang_lich_su_va_von(
    ds_ngay=ds_ngay,
    dan_lich_su=kq_pt["dan_lich_su_goc"],
    target_2so_list=kq_pt["target_2so_list"],
    target_label_list=kq_pt["target_label_list"],
    ngay_list=kq_pt["ngay_list"],
    diem_khoi_dau=diem_khoi_dau,
    lai_bu_toi_thieu=lai_bu_toi_thieu,
    von_ban_dau=von_ban_dau,
    moc_chot_lai=moc_chot_lai,
    so_cua_danh=so_cua_danh,
)

df_ls_rieng, tom_tat_rieng = dung_bang_lich_su_va_von(
    ds_ngay=ds_ngay,
    dan_lich_su=kq_pt["dan_lich_su_rieng"],
    target_2so_list=kq_pt["target_2so_list"],
    target_label_list=kq_pt["target_label_list"],
    ngay_list=kq_pt["ngay_list"],
    diem_khoi_dau=diem_khoi_dau,
    lai_bu_toi_thieu=lai_bu_toi_thieu,
    von_ban_dau=von_ban_dau,
    moc_chot_lai=moc_chot_lai,
    so_cua_danh=so_cua_danh,
)

df_ls_gop, tom_tat_gop = dung_bang_lich_su_va_von(
    ds_ngay=ds_ngay,
    dan_lich_su=kq_pt["dan_lich_su_gop"],
    target_2so_list=kq_pt["target_2so_list"],
    target_label_list=kq_pt["target_label_list"],
    ngay_list=kq_pt["ngay_list"],
    diem_khoi_dau=diem_khoi_dau,
    lai_bu_toi_thieu=lai_bu_toi_thieu,
    von_ban_dau=von_ban_dau,
    moc_chot_lai=moc_chot_lai,
    so_cua_danh=so_cua_danh,
)

df_ls_ghep, tom_tat_ghep = dung_bang_lich_su_va_von(
    ds_ngay=ds_ngay,
    dan_lich_su=kq_pt["dan_lich_su_ghep_trong"],
    target_2so_list=kq_pt["target_2so_list"],
    target_label_list=kq_pt["target_label_list"],
    ngay_list=kq_pt["ngay_list"],
    diem_khoi_dau=diem_khoi_dau,
    lai_bu_toi_thieu=lai_bu_toi_thieu,
    von_ban_dau=von_ban_dau,
    moc_chot_lai=moc_chot_lai,
    so_cua_danh=so_cua_danh,
)

next_plan_goc = tinh_diem_go_reset(
    so_luong_so=len(dan_chon),
    lo_don_hien_tai=tom_tat_goc["lo_don"],
    so_tay_thua_lien_tiep=tom_tat_goc["thua_lien_tiep"],
    diem_khoi_dau=diem_khoi_dau,
    lai_bu_toi_thieu=lai_bu_toi_thieu,
    so_cua_danh=so_cua_danh,
)

next_plan_rieng = tinh_diem_go_reset(
    so_luong_so=len(dan_rieng),
    lo_don_hien_tai=tom_tat_rieng["lo_don"],
    so_tay_thua_lien_tiep=tom_tat_rieng["thua_lien_tiep"],
    diem_khoi_dau=diem_khoi_dau,
    lai_bu_toi_thieu=lai_bu_toi_thieu,
    so_cua_danh=so_cua_danh,
)

next_plan_gop = tinh_diem_go_reset(
    so_luong_so=len(dan_gop),
    lo_don_hien_tai=tom_tat_gop["lo_don"],
    so_tay_thua_lien_tiep=tom_tat_gop["thua_lien_tiep"],
    diem_khoi_dau=diem_khoi_dau,
    lai_bu_toi_thieu=lai_bu_toi_thieu,
    so_cua_danh=so_cua_danh,
)

next_plan_ghep = tinh_diem_go_reset(
    so_luong_so=len(dan_ghep_trong),
    lo_don_hien_tai=tom_tat_ghep["lo_don"],
    so_tay_thua_lien_tiep=tom_tat_ghep["thua_lien_tiep"],
    diem_khoi_dau=diem_khoi_dau,
    lai_bu_toi_thieu=lai_bu_toi_thieu,
    so_cua_danh=so_cua_danh,
)

ngay_cuoi = ds_ngay[-1]
ds_ten_mt_chon = ", ".join(DANH_SACH_MUC_TIEU_GIAI[k][0] for k in muc_tieu_tuple)
st.caption(
    f"Ngày cuối: **{ngay_cuoi['ngay']}** | "
    f"Giải kiểm chứng: **{ds_ten_mt_chon}** (x{so_cua_danh} cửa) | "
    f"Cầu ≥{nguong_cham_chuan:g}%: **{len(cau_dat_cham_chuan)}** | Cầu đạt dùng: **{len(df_cau)}**"
)

with st.expander("📋 Xem chi tiết 27 giải sau khi tự chia & 105 vị trí của ngày cuối", expanded=False):
    giai_pairs = [f"{TEN_27_GIAI[i]}: {ngay_cuoi['giai_27'][i]}" for i in range(27)]
    st.code(" | ".join(giai_pairs), language="text")
    st.caption(f"Chuỗi {so_vitri_dung} vị trí: {''.join(str(x) for x in ngay_cuoi['vi_tri_105'][:so_vitri_dung])}")

tong_hop_cac_dan = []
if dan_chon:
    st_goc_nhip = danh_gia_nhip_dan_lich_su(ds_ngay, muc_tieu_tuple, dan_theo_ky=kq_pt["dan_lich_su_goc"])
    tong_hop_cac_dan.append({"Tên dàn": f"Dàn Gốc ({len(dan_chon)}s)", "dan": dan_chon, **st_goc_nhip})
if dan_rieng:
    st_rieng_nhip = danh_gia_nhip_dan_lich_su(ds_ngay, muc_tieu_tuple, dan_theo_ky=kq_pt["dan_lich_su_rieng"])
    tong_hop_cac_dan.append({"Tên dàn": f"Dàn Riêng ({len(dan_rieng)}s)", "dan": dan_rieng, **st_rieng_nhip})
if dan_ghep_trong:
    st_ghep_nhip = danh_gia_nhip_dan_lich_su(ds_ngay, muc_tieu_tuple, dan_theo_ky=kq_pt["dan_lich_su_ghep_trong"])
    tong_hop_cac_dan.append({"Tên dàn": f"Dàn Ghép Trong ({len(dan_ghep_trong)}s)", "dan": dan_ghep_trong, **st_ghep_nhip})
if dan_gop:
    st_gop_nhip = danh_gia_nhip_dan_lich_su(ds_ngay, muc_tieu_tuple, dan_theo_ky=kq_pt["dan_lich_su_gop"])
    tong_hop_cac_dan.append({"Tên dàn": f"Dàn Gộp ({len(dan_gop)}s)", "dan": dan_gop, **st_gop_nhip})

for idx_l, item_l in enumerate(st.session_state.bang_dan_loai):
    st_l_nhip = danh_gia_nhip_dan_lich_su(ds_ngay, muc_tieu_tuple, dan_co_dinh=set(item_l["dan"]))
    tong_hop_cac_dan.append({
        "Tên dàn": f"#{idx_l+1} {item_l['Tên dàn']} ({len(item_l['dan'])}s)",
        "dan": item_l["dan"],
        **st_l_nhip,
    })

ds_chuan_100, ds_du_phong_truot = quet_toan_bo_cau_va_dan_chuan_nhat(
    ds_ngay=ds_ngay,
    muc_tieu_keys=muc_tieu_tuple,
    so_vitri_dung=so_vitri_dung,
    tong_hop_cac_dan=tuple(tong_hop_cac_dan),
)

st.markdown("## 🏆 DÀN CHUẨN NHẤT (KHÓA CỨNG KHÔNG XỊT >2N = 100%)")
if ds_chuan_100:
    st.success(
        f"Đã lọc ra **{len(ds_chuan_100)}** ứng viên đạt tuyệt đối **Không xịt >2N = 100%**. "
        "Tự động chọn dàn Top theo số lượng muốn lấy, ghép theo trọng số điểm và xuất ngay dàn tối ưu."
    )

    cn_ctrl1, cn_ctrl2, cn_ctrl3 = st.columns([1.2, 1.3, 1.5])
    with cn_ctrl1:
        so_luong_ung_vien_lay = int(
            st.number_input(
                "Số lượng dàn Top muốn lấy",
                min_value=1,
                max_value=len(ds_chuan_100),
                value=min(5, len(ds_chuan_100)),
                step=1,
                key="cn_num_candidates",
            )
        )
    with cn_ctrl2:
        kieu_ghep_chuan_100 = st.radio(
            "Cách ghép các dàn đã chọn",
            ["Gom chung theo trọng số (∪ — xếp hạng điểm)", "Lấy trùng (Giao nhau ∩ — siết gọn)"],
            index=0,
            key="cn_merge_mode",
        )
    with cn_ctrl3:
        st.write("")
        b_all, b_top1, b_clr = st.columns(3)
        with b_all:
            if st.button(f"⚡ Chọn Top {so_luong_ung_vien_lay}", key="btn_cn_sel_n"):
                keys_n = [
                    f"{i+1}. {r['Tên cầu / Dàn']} ({len(r['_dan'])}s)"
                    for i, r in enumerate(ds_chuan_100[:so_luong_ung_vien_lay])
                ]
                st.session_state.chuan_100_selected_keys = keys_n
                st.session_state.chuan_100_ms_widget = keys_n
                st.session_state.chuan_100_last_top_n = so_luong_ung_vien_lay
                st.rerun()
        with b_top1:
            if st.button("🥇 Chỉ Top 1", key="btn_cn_sel_1"):
                key_1 = [f"1. {ds_chuan_100[0]['Tên cầu / Dàn']} ({len(ds_chuan_100[0]['_dan'])}s)"]
                st.session_state.chuan_100_selected_keys = key_1
                st.session_state.chuan_100_ms_widget = key_1
                st.rerun()
        with b_clr:
            if st.button("🧹 Bỏ chọn", key="btn_cn_clr"):
                st.session_state.chuan_100_selected_keys = []
                st.session_state.chuan_100_ms_widget = []
                st.rerun()

    cand_pool = ds_chuan_100[:so_luong_ung_vien_lay]
    key_to_row = {}
    ordered_keys = []
    for i, r in enumerate(cand_pool):
        k_str = f"{i+1}. {r['Tên cầu / Dàn']} ({len(r['_dan'])}s)"
        key_to_row[k_str] = r
        ordered_keys.append(k_str)

    if st.session_state.chuan_100_last_top_n != so_luong_ung_vien_lay:
        st.session_state.chuan_100_last_top_n = so_luong_ung_vien_lay
        st.session_state.chuan_100_selected_keys = list(ordered_keys)
        st.session_state.chuan_100_ms_widget = list(ordered_keys)
    else:
        valid_cur = [k for k in st.session_state.chuan_100_selected_keys if k in key_to_row]
        if not valid_cur and ordered_keys:
            valid_cur = list(ordered_keys)
        st.session_state.chuan_100_selected_keys = valid_cur
        st.session_state.chuan_100_ms_widget = valid_cur

    def _on_chuan_100_ms_change():
        st.session_state.chuan_100_selected_keys = list(st.session_state.chuan_100_ms_widget)

    st.markdown("**Bấm chọn / bỏ chọn trực tiếp từng dàn Top bên dưới:**")
    btn_cols = st.columns(min(4, len(ordered_keys)) if ordered_keys else 1)
    for idx_k, k_str in enumerate(ordered_keys):
        r_item = key_to_row[k_str]
        is_picked = k_str in st.session_state.chuan_100_selected_keys
        btn_lbl = f"{'✅' if is_picked else '⬜'} {idx_k+1}. {r_item['Tên cầu / Dàn']} ({len(r_item['_dan'])}s)"
        with btn_cols[idx_k % len(btn_cols)]:
            if st.button(btn_lbl, key=f"cn_toggle_btn_{idx_k}", use_container_width=True):
                cur_set = list(st.session_state.chuan_100_selected_keys)
                if k_str in cur_set:
                    cur_set.remove(k_str)
                else:
                    cur_set.append(k_str)
                st.session_state.chuan_100_selected_keys = cur_set
                st.session_state.chuan_100_ms_widget = cur_set
                st.rerun()

    selected_keys_final = st.multiselect(
        "Danh sách dàn Top đang được chọn để ghép:",
        options=ordered_keys,
        key="chuan_100_ms_widget",
        on_change=_on_chuan_100_ms_change,
    )

    ts_c1, ts_c2, ts_c3 = st.columns(3)
    with ts_c1:
        thuong_kep_ts = float(st.number_input("Điểm thưởng số kép", min_value=0.0, max_value=100.0, value=15.0, step=5.0, key="ts_kep_bonus"))
    with ts_c2:
        gioi_han_so_quan_ts = int(st.number_input("Giới hạn số quân lấy theo trọng số (0 = lấy hết)", min_value=0, max_value=100, value=0, step=5, key="ts_max_nums"))
    with ts_c3:
        hien_kem_trong_so = st.checkbox("Copy kèm trọng số điểm từng số", value=True, key="ts_copy_with_score")

    picked_rows = [key_to_row[k] for k in selected_keys_final if k in key_to_row]
    picked_sets = [set(r["_dan"]) for r in picked_rows if r.get("_dan")]

    if kieu_ghep_chuan_100.startswith("Lấy trùng") and len(picked_sets) >= 2:
        common_nums = set.intersection(*picked_sets)
        filtered_rows = []
        for r in picked_rows:
            r_copy = dict(r)
            r_copy["_dan"] = [s for s in r.get("_dan", []) if s in common_nums]
            filtered_rows.append(r_copy)
        rows_trong_so, dan_chuan_nhat, dan_kem_ts = tinh_trong_so_dan_ghep(
            filtered_rows,
            cong_thuong_kep=thuong_kep_ts,
            top_so_quan=gioi_han_so_quan_ts if gioi_han_so_quan_ts > 0 else None,
        )
    else:
        rows_trong_so, dan_chuan_nhat, dan_kem_ts = tinh_trong_so_dan_ghep(
            picked_rows,
            cong_thuong_kep=thuong_kep_ts,
            top_so_quan=gioi_han_so_quan_ts if gioi_han_so_quan_ts > 0 else None,
        )

    _, stat_chuan_nhat = kiem_tra_lich_su_dan_tap_hop(ds_ngay, muc_tieu_tuple, set(dan_chuan_nhat))
    plan_chuan_nhat = tinh_diem_go_reset(
        so_luong_so=len(dan_chuan_nhat),
        lo_don_hien_tai=tom_tat_goc["lo_don"],
        so_tay_thua_lien_tiep=tom_tat_goc["thua_lien_tiep"],
        diem_khoi_dau=diem_khoi_dau,
        lai_bu_toi_thieu=lai_bu_toi_thieu,
        so_cua_danh=so_cua_danh,
    )

    m_cn1, m_cn2, m_cn3, m_cn4 = st.columns(4)
    m_cn1.metric("Số dàn Top đã ghép", f"{len(picked_rows)}/{len(ordered_keys)} dàn", kieu_ghep_chuan_100.split(" (")[0])
    m_cn2.metric("Ăn LS dàn ghép", f"{stat_chuan_nhat['ty_le_an']}%", f"{stat_chuan_nhat['dung']}/{stat_chuan_nhat['tong']} kỳ")
    m_cn3.metric("Không xịt >2N", f"{stat_chuan_nhat['ty_le_khong_xit_qua_2n']}%", f"Max trượt: {stat_chuan_nhat['max_miss']}N ({stat_chuan_nhat['so_lan_vuot_2n']} lần >2N)")
    m_cn4.metric("Số quân & Vào tiền", f"{len(dan_chuan_nhat)} số", f"{plan_chuan_nhat['diem']}đ/số (Gốc {plan_chuan_nhat['goc']:,}đ)")

    if dan_chuan_nhat:
        chuoi_copy_cn = " ".join(dan_kem_ts) if hien_kem_trong_so else " ".join(dan_chuan_nhat)
        render_copy_button(
            chuoi_copy_cn,
            label=f"📋 COPY DÀN TOP KÈM TRỌNG SỐ ({len(dan_chuan_nhat)} SỐ)" if hien_kem_trong_so else f"📋 COPY DÀN TOP ĐÃ GHÉP ({len(dan_chuan_nhat)} SỐ)",
            key_suffix="dan_chuan_nhat_top1",
        )
        render_dan_co_dong(dan_kem_ts if hien_kem_trong_so else dan_chuan_nhat, delimiter=" ", chip_class="chuan-nhat-chip")

        with st.expander("📊 Bảng trọng số điểm chi tiết từng số trong Dàn Top", expanded=True):
            st.dataframe(pd.DataFrame(rows_trong_so), use_container_width=True, hide_index=True, height=260)
    else:
        st.warning("Dàn ghép hiện đang rỗng. Hãy chọn thêm dàn Top hoặc chuyển sang 'Gom chung theo trọng số (∪)'.")

    with st.expander(f"🔎 Xem bảng {len(cand_pool)} ứng viên Top đang xét (Không xịt >2N = 100%)", expanded=False):
        df_top25 = pd.DataFrame([
            {"STT": idx + 1, "Đã chọn": ("✅" if f"{idx+1}. {row['Tên cầu / Dàn']} ({len(row['_dan'])}s)" in selected_keys_final else "⬜"), **{k: v for k, v in row.items() if not k.startswith("_")}}
            for idx, row in enumerate(cand_pool)
        ])
        st.dataframe(df_top25, use_container_width=True, hide_index=True, height=340)
else:
    st.warning(
        "Không có ứng viên nào đạt **Không xịt >2N = 100%** với bộ ngày & mục tiêu giải hiện tại. "
        "Dưới đây là các ứng viên ít lần xịt >2N nhất để tham khảo (không đưa vào Dàn Chuẩn Nhất):"
    )
    if ds_du_phong_truot:
        df_dp = pd.DataFrame([
            {k: v for k, v in row.items() if not k.startswith("_")}
            for row in ds_du_phong_truot[:15]
        ])
        st.dataframe(df_dp, use_container_width=True, hide_index=True, height=280)

if dan_chon:
    kep_goc = [s for s in dan_chon if s[0] == s[1]]
    st.markdown(f"**0. Dàn Gốc (Đúng {len(dan_chon)}/{so_luong_dan} số chọn | Có {len(kep_goc)} kép):**")
    render_copy_button(" ".join(dan_chon), label=f"📋 COPY DÀN GỐC {len(dan_chon)} SỐ", key_suffix="main")
    render_dan_co_dong(dan_chon, delimiter=" ", chip_class="so-chip")

    cham_str = ", ".join(str(x) for x in xep_hang_cham_map.get("Chạm", [])[:so_cham_lay])
    tong_str = ", ".join(str(x) for x in xep_hang_cham_map.get("Tổng", [])[:top_n_moi_che_do])
    dau_str = ", ".join(str(x) for x in xep_hang_cham_map.get("Đầu", [])[:top_n_moi_che_do])
    duoi_str = ", ".join(str(x) for x in xep_hang_cham_map.get("Đuôi", [])[:top_n_moi_che_do])

    st.caption(
        f"**Chế độ lấy từ cầu ≥{nguong_cham_chuan:g}% ({len(cau_dat_cham_chuan)} cầu):** "
        f"Chạm [{cham_str}] | Tổng [{tong_str}] | Đầu [{dau_str}] | Đuôi [{duoi_str}]"
    )

    kep_rieng = [s for s in dan_rieng if s[0] == s[1]]
    st.markdown(f"**1. Dàn Riêng (≥{nguong_cham_chuan:g}%) — Đúng {len(dan_rieng)}/{so_quan_dan_rieng} số chọn | Có {len(kep_rieng)} kép:**")
    if dan_rieng:
        render_copy_button(" ".join(dan_rieng), label=f"📋 COPY DÀN RIÊNG {len(dan_rieng)} SỐ", key_suffix="rieng")
        render_dan_co_dong(dan_rieng, delimiter=" ", chip_class="cham-chip")
    else:
        st.info(f"Chưa có cầu ≥{nguong_cham_chuan:g}% đạt chuẩn để tạo Dàn Riêng.")

    cham_ghep_str = ", ".join(str(x) for x in cham_ghep_ky_toi) if cham_ghep_ky_toi else "Không có"
    st.markdown(
        f"**2. Dàn Ghép Trong (Đầu + Đuôi từ {len(cham_ghep_ky_toi)}/{so_cham_ghep_trong} chạm chuẩn [{cham_ghep_str}]) — {len(dan_ghep_trong)} số:**"
    )
    if dan_ghep_trong:
        render_copy_button(
            " ".join(dan_ghep_trong),
            label=f"📋 COPY DÀN GHÉP TRONG {len(dan_ghep_trong)} SỐ",
            key_suffix="ghep_trong",
        )
        render_dan_co_dong(dan_ghep_trong, delimiter=" ", chip_class="ghep-chip")
    else:
        st.info(f"Chưa có đủ chạm đạt ngưỡng ≥{nguong_cham_chuan:g}% để tạo Dàn Ghép Trong.")

    kep_gop = [s for s in dan_gop if s[0] == s[1]]
    st.markdown(
        f"**3. Dàn Gộp (Dàn Gốc ∩ Dàn Riêng) — Còn {len(dan_gop)} số chung | Có {len(kep_gop)} kép:**"
    )
    if dan_gop:
        render_copy_button(" ".join(dan_gop), label=f"📋 COPY DÀN GỘP {len(dan_gop)} SỐ CHUNG", key_suffix="gop")
        render_dan_co_dong(dan_gop, delimiter=" ", chip_class="gop-chip")
    else:
        st.info("Hiện chưa có số nào trùng nhau giữa Dàn Gốc và Dàn Riêng.")

    st.markdown(f"#### 📊 Kế hoạch ngày tới theo từng dàn (Đã nhân x{so_cua_danh} giải)")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric(
        f"Dàn Gốc ({len(dan_chon)} số × {so_cua_danh})",
        f"{next_plan_goc['diem']}đ/số ({next_plan_goc['loai']})",
        f"Gốc: {next_plan_goc['goc']:,}đ | Lãi 1 nháy: {next_plan_goc['lai_neu_an']:+,}đ",
    )
    k2.metric(
        f"Dàn Riêng ({len(dan_rieng)} số × {so_cua_danh})",
        f"{next_plan_rieng['diem']}đ/số ({next_plan_rieng['loai']})",
        f"Gốc: {next_plan_rieng['goc']:,}đ | Lãi 1 nháy: {next_plan_rieng['lai_neu_an']:+,}đ",
    )
    k3.metric(
        f"Dàn Ghép Trong ({len(dan_ghep_trong)} số × {so_cua_danh})",
        f"{next_plan_ghep['diem']}đ/số ({next_plan_ghep['loai']})",
        f"Gốc: {next_plan_ghep['goc']:,}đ | Lãi 1 nháy: {next_plan_ghep['lai_neu_an']:+,}đ",
    )
    k4.metric(
        f"Dàn Gộp ({len(dan_gop)} số × {so_cua_danh})",
        f"{next_plan_gop['diem']}đ/số ({next_plan_gop['loai']})",
        f"Gốc: {next_plan_gop['goc']:,}đ | Lãi 1 nháy: {next_plan_gop['lai_neu_an']:+,}đ",
    )
else:
    st.info("Chưa có cầu đạt chuẩn để xuất dàn.")

st.markdown("#### 💰 Kiểm chứng chuỗi trượt & vốn lịch sử")
t_c1, t_c2, t_c3, t_c4 = st.columns(4)
t_c1.metric(
    "Lịch sử Dàn Gốc",
    f"{tom_tat_goc['ty_le']}% ({tom_tat_goc['an']}A/{tom_tat_goc['truot']}T)",
    f"Max trượt: {tom_tat_goc['max_thua']}N | >2N: {tom_tat_goc['vuot_2ngay']} | Lũy kế: {tom_tat_goc['luy_ke']:+,}đ",
)
t_c2.metric(
    f"Lịch sử Dàn Riêng (≥{nguong_cham_chuan:g}%)",
    f"{tom_tat_rieng['ty_le']}% ({tom_tat_rieng['an']}A/{tom_tat_rieng['truot']}T)",
    f"Max trượt: {tom_tat_rieng['max_thua']}N | >2N: {tom_tat_rieng['vuot_2ngay']} | Lũy kế: {tom_tat_rieng['luy_ke']:+,}đ",
)
t_c3.metric(
    "Lịch sử Dàn Ghép Trong",
    f"{tom_tat_ghep['ty_le']}% ({tom_tat_ghep['an']}A/{tom_tat_ghep['truot']}T)",
    f"Max trượt: {tom_tat_ghep['max_thua']}N | >2N: {tom_tat_ghep['vuot_2ngay']} | Lũy kế: {tom_tat_ghep['luy_ke']:+,}đ",
)
t_c4.metric(
    "Lịch sử Dàn Gộp (Giao điểm)",
    f"{tom_tat_gop['ty_le']}% ({tom_tat_gop['an']}A/{tom_tat_gop['truot']}T)",
    f"Max trượt: {tom_tat_gop['max_thua']}N | >2N: {tom_tat_gop['vuot_2ngay']} | Lũy kế: {tom_tat_gop['luy_ke']:+,}đ",
)

st.subheader("🔬 Kiểm Chứng Chi Tiết Toàn Bộ Vị Trí (VT001–VT105) & Dự Đoán Ngày Tiếp Theo")

st.markdown("**1. Tự động lọc vị trí theo trạng thái kỳ gần nhất (`Đang ăn` / `Vừa xịt` / `Xịt >= 2 ngày`) & tạo dự đoán ngày tới:**")
tt_c1, tt_c2, tt_c3, tt_c4, tt_c5 = st.columns(5)
with tt_c1:
    trang_thai_chon = st.selectbox(
        "Trạng thái kỳ gần nhất",
        ["Vừa xịt", "Đang ăn", "Xịt >= 2 ngày"],
        index=0,
    )
with tt_c2:
    cd_quet = st.selectbox("Chế độ lọc", list(CAC_CHE_DO), index=3)
with tt_c3:
    bong_quet = st.selectbox("Bóng lọc", ["Bóng dương", "Không", "Bóng âm", "Tất cả bóng"], index=0)
with tt_c4:
    khoa_tien_lui = st.checkbox("Khóa theo Tiến/Lùi bên dưới", value=True)
with tt_c5:
    top_vt_du_doan = int(st.number_input("Số vị trí lấy dự đoán", min_value=1, max_value=30, value=6, step=1))

kc1, kc2, kc3, kc4, kc5 = st.columns(5)
with kc1:
    kc_vt_num = int(st.number_input("Chọn vị trí kiểm chứng", min_value=1, max_value=105, value=4, step=1))
with kc2:
    kc_cd = st.selectbox("Chế độ kiểm chứng", list(CAC_CHE_DO), index=3)
with kc3:
    kc_bong = st.selectbox("Bóng kiểm chứng", list(CAC_CHE_DO_BONG), index=1)
with kc4:
    kc_tien = int(st.number_input("Tiến kiểm chứng", min_value=0, max_value=8, value=4, step=1))
with kc5:
    kc_lui = int(st.number_input("Lùi kiểm chứng", min_value=0, max_value=8, value=4, step=1))

ds_quet_all = quet_vi_tri_theo_trang_thai_ky_cuoi(
    ds_ngay=ds_ngay,
    muc_tieu_keys=muc_tieu_tuple,
    so_vitri_dung=so_vitri_dung,
    cd_name=cd_quet,
    bong_ui=bong_quet,
    tien_fixed=kc_tien if khoa_tien_lui else None,
    lui_fixed=kc_lui if khoa_tien_lui else None,
)
ds_quet_loc = [r for r in ds_quet_all if r["Trạng thái"] == trang_thai_chon]

loai_tu_dong = []
if ds_quet_loc:
    st.caption(
        f"Tìm thấy **{len(ds_quet_loc)}** cầu/vị trí có trạng thái **{trang_thai_chon}** ở kỳ cuối "
        f"(tính từ ngày cuối **{ngay_cuoi['ngay']}** để dự đoán cho ngày tiếp theo):"
    )
    df_quet_show = pd.DataFrame([
        {k: v for k, v in r.items() if not k.startswith("_")}
        for r in ds_quet_loc
    ])
    st.dataframe(df_quet_show, use_container_width=True, hide_index=True, height=240)

    top_chon_vt = ds_quet_loc[:top_vt_du_doan]
    dan_2so_tong_hop = sorted({s for r in top_chon_vt for s in r["_dan_2so"]})
    dai_tong_hop = sorted({ch for r in top_chon_vt for ch in r["Dải dự đoán ngày tới"]})
    loai_tu_dong = sorted({d for r in top_chon_vt for d in r["_so_loai"]})

    st.markdown(
        f"**🔮 Dải số / Dàn 2 số dự đoán ngày tiếp theo từ Top {len(top_chon_vt)} vị trí [{trang_thai_chon}]:**"
    )
    st.caption(
        f"Dải chữ số ({cd_quet}): **{' '.join(dai_tong_hop)}** ({len(dai_tong_hop)} số) | "
        f"Dàn 2 số tương ứng: **{len(dan_2so_tong_hop)} số**"
    )
    if dan_2so_tong_hop:
        render_copy_button(
            " ".join(dan_2so_tong_hop),
            label=f"📋 COPY DÀN 2 SỐ DỰ ĐOÁN ({len(dan_2so_tong_hop)} SỐ)",
            key_suffix="du_doan_2so",
        )
        render_dan_co_dong(dan_2so_tong_hop, delimiter=" ", chip_class="so-chip")
else:
    st.info(f"Không có vị trí/cầu nào ở trạng thái **{trang_thai_chon}** với bộ lọc hiện tại.")

st.markdown("**🚫 Tạo Dàn Loại (Đuôi / Đầu / Tổng / Chạm), Bảng Dàn Loại & Nhận Diện Dàn Vừa Mới Xịt:**")
lt_c1, lt_c2, lt_c3, lt_c4 = st.columns([2.2, 1.3, 1.2, 1.3])
with lt_c1:
    loai_chon_tay = st.multiselect(
        f"Các {cd_quet} bị loại (tự nhận diện từ bảng, có thể chỉnh trực tiếp):",
        options=list(range(10)),
        default=loai_tu_dong,
        format_func=lambda x: str(x),
    )
with lt_c2:
    st.write("")
    if st.button("➕ Thêm vào bảng dàn loại", type="primary"):
        dan_moi = tao_dan_loai_tru(cd_quet, loai_chon_tay)
        loai_sorted = sorted({int(x) for x in loai_chon_tay})
        ten_dan = f"Loại {cd_quet} [{','.join(str(x) for x in loai_sorted) if loai_sorted else '-'}]"
        st.session_state.bang_dan_loai.append({
            "Tên dàn": ten_dan,
            "Chế độ": cd_quet,
            "Số bị loại": ",".join(str(x) for x in loai_sorted) if loai_sorted else "-",
            "Số quân": len(dan_moi),
            "dan": dan_moi,
        })
        st.rerun()
with lt_c3:
    st.write("")
    if st.button("⚡ Thêm Đuôi + Đầu + Tổng"):
        for cd_auto in ("Đuôi", "Đầu", "Tổng"):
            ds_q_auto = quet_vi_tri_theo_trang_thai_ky_cuoi(
                ds_ngay=ds_ngay,
                muc_tieu_keys=muc_tieu_tuple,
                so_vitri_dung=so_vitri_dung,
                cd_name=cd_auto,
                bong_ui=bong_quet,
                tien_fixed=kc_tien if khoa_tien_lui else None,
                lui_fixed=kc_lui if khoa_tien_lui else None,
            )
            loc_auto = [r for r in ds_q_auto if r["Trạng thái"] == trang_thai_chon][:top_vt_du_doan]
            loai_auto = sorted({d for r in loc_auto for d in r["_so_loai"]})
            dan_auto = tao_dan_loai_tru(cd_auto, loai_auto)
            ten_auto = f"Loại {cd_auto} [{','.join(str(x) for x in loai_auto) if loai_auto else '-'}]"
            st.session_state.bang_dan_loai.append({
                "Tên dàn": ten_auto,
                "Chế độ": cd_auto,
                "Số bị loại": ",".join(str(x) for x in loai_auto) if loai_auto else "-",
                "Số quân": len(dan_auto),
                "dan": dan_auto,
            })
        st.rerun()
with lt_c4:
    st.write("")
    if st.button("🗑️ Xóa bảng dàn loại"):
        st.session_state.bang_dan_loai = []
        st.rerun()

dan_loai_hien_tai = tao_dan_loai_tru(cd_quet, loai_chon_tay)
loai_label_str = ", ".join(str(x) for x in sorted(loai_chon_tay)) if loai_chon_tay else "Không loại"
st.markdown(
    f"**Dàn loại {cd_quet} [{loai_label_str}] — Còn {len(dan_loai_hien_tai)} số (không chứa {cd_quet} [{loai_label_str}]):**"
)
if dan_loai_hien_tai:
    render_copy_button(
        " ".join(dan_loai_hien_tai),
        label=f"📋 COPY DÀN LOẠI {cd_quet.upper()} ({len(dan_loai_hien_tai)} SỐ)",
        key_suffix="dan_loai_tru",
    )
    render_dan_co_dong(dan_loai_hien_tai, delimiter=" ", chip_class="loai-chip")

tong_hop_cac_dan.sort(
    key=lambda x: (x["uu_tien"], -x["ty_le_khong_xit_qua_2n"], -x["ty_le_an"], x["max_miss"])
)

st.markdown("### 🔥 Theo Dõi Nhịp Trượt Các Dàn & Gộp Dàn 'Vừa Mới Xịt' Ra Dàn Duy Nhất Để Chơi")
col_nhip_left, col_nhip_right = st.columns([1.35, 1.25])

with col_nhip_left:
    st.markdown("**1. Bảng trạng thái nhịp của tất cả các dàn (Ưu tiên dàn 🔥 Vừa mới xịt 1N & không xịt > 2N):**")
    if tong_hop_cac_dan:
        df_nhip_all = pd.DataFrame([
            {
                "Tên dàn": d["Tên dàn"],
                "Trạng thái kỳ cuối": d["trang_thai"],
                "Số quân": len(d["dan"]),
                "Tỷ lệ ăn (%)": d["ty_le_an"],
                "Không xịt >2N (%)": d["ty_le_khong_xit_qua_2n"],
                "Lần xịt >2N": d["so_lan_vuot_2n"],
                "Max trượt": f"{d['max_miss']}N",
            }
            for d in tong_hop_cac_dan
        ])
        st.dataframe(df_nhip_all, use_container_width=True, hide_index=True, height=260)

        if st.session_state.bang_dan_loai:
            idx_xoa = st.selectbox(
                "Xóa bớt 1 dàn loại khỏi bảng (nếu muốn):",
                options=[0] + list(range(1, len(st.session_state.bang_dan_loai) + 1)),
                format_func=lambda i: "-- Không xóa --" if i == 0 else f"#{i}: {st.session_state.bang_dan_loai[i-1]['Tên dàn']}",
            )
            if idx_xoa > 0 and st.button("❌ Xóa dàn loại đã chọn"):
                st.session_state.bang_dan_loai.pop(idx_xoa - 1)
                st.rerun()

with col_nhip_right:
    st.markdown("**2. Chọn các dàn để gộp ra Dàn Duy Nhất & kiểm tra % lịch sử:**")
    dan_vua_xit_list = [d["Tên dàn"] for d in tong_hop_cac_dan if d["uu_tien"] == 1]
    tat_ca_ten_dan = [d["Tên dàn"] for d in tong_hop_cac_dan]

    che_do_gop_choi = st.radio(
        "Cách gộp các dàn đã chọn:",
        ["Lấy trùng (Giao nhau ∩ — siết gọn số quân)", "Gom chung (Hợp nhất ∪ — phủ rộng an toàn)"],
        index=0,
        horizontal=True,
    )
    chi_lay_vua_xit = st.checkbox(
        f"Tự động chọn chỉ các dàn VỪA MỚI XỊT ({len(dan_vua_xit_list)} dàn)",
        value=bool(dan_vua_xit_list),
    )

    mac_dinh_gop = dan_vua_xit_list if (chi_lay_vua_xit and dan_vua_xit_list) else tat_ca_ten_dan
    ten_dan_chon_gop = st.multiselect(
        "Danh sách dàn đang được gộp vào Dàn Duy Nhất:",
        options=tat_ca_ten_dan,
        default=mac_dinh_gop,
    )

    map_dan_by_name = {d["Tên dàn"]: set(d["dan"]) for d in tong_hop_cac_dan}
    sets_duoc_chon = [map_dan_by_name[name] for name in ten_dan_chon_gop if name in map_dan_by_name and map_dan_by_name[name]]

    if sets_duoc_chon:
        if che_do_gop_choi.startswith("Lấy trùng"):
            dan_duy_nhat_set = set.intersection(*sets_duoc_chon)
        else:
            dan_duy_nhat_set = set.union(*sets_duoc_chon)
        dan_duy_nhat = sorted(dan_duy_nhat_set)
    else:
        dan_duy_nhat_set = set()
        dan_duy_nhat = []

    df_ls_duynhat, stat_duynhat = kiem_tra_lich_su_dan_tap_hop(
        ds_ngay=ds_ngay,
        muc_tieu_keys=muc_tieu_tuple,
        dan_tap_hop=dan_duy_nhat_set,
    )
    st.metric(
        f"Độ chính xác lịch sử của Dàn Duy Nhất ({len(dan_duy_nhat)} số)",
        f"Ăn: {stat_duynhat['ty_le_an']}% ({stat_duynhat['dung']}/{stat_duynhat['tong']}) | Không xịt >2N: {stat_duynhat['ty_le_khong_xit_qua_2n']}%",
        f"Max trượt: {stat_duynhat['max_miss']}N | Lần trượt >2N: {stat_duynhat['so_lan_vuot_2n']} lần",
    )
    if not df_ls_duynhat.empty:
        st.dataframe(df_ls_duynhat, use_container_width=True, hide_index=True, height=180)

st.markdown(
    f"**✅ DÀN DUY NHẤT ĐỂ CHƠI NGÀY HÔM SAU (Gộp từ {len(sets_duoc_chon)} dàn) — {len(dan_duy_nhat)} số:**"
)
if dan_duy_nhat:
    render_copy_button(
        " ".join(dan_duy_nhat),
        label=f"📋 COPY DÀN DUY NHẤT ĐỂ CHƠI ({len(dan_duy_nhat)} SỐ)",
        key_suffix="dan_duy_nhat_final",
    )
    render_dan_co_dong(dan_duy_nhat, delimiter=" ", chip_class="duynhat-chip")
else:
    st.warning("Chưa có số nào trong Dàn Duy Nhất (nếu chọn 'Lấy trùng ∩' bị rỗng, hãy chuyển sang 'Gom chung ∪' hoặc bỏ bớt dàn loại quá chặt).")

st.markdown("**2. Chi tiết từng ngày của vị trí đang chọn:**")
df_kc_chitiet, kc_stat = kiem_chung_chi_tiet_1_cau(
    ds_ngay=ds_ngay,
    muc_tieu_keys=muc_tieu_tuple,
    vt_idx=kc_vt_num - 1,
    tien=kc_tien,
    lui=kc_lui,
    bong_idx=CAC_CHE_DO_BONG.index(kc_bong),
    cd_name=kc_cd,
)

m_kc1, m_kc2, m_kc3, m_kc4 = st.columns(4)
m_kc1.metric(
    f"Thực tế VT{kc_vt_num:03d} (T{kc_tien}-L{kc_lui} | {kc_bong})",
    f"{kc_stat['ty_le_thuc']}% ({kc_stat['dung']}/{kc_stat['tong_soi']} kỳ)",
    f"Số quân dải TB: {kc_stat['avg_len']} số",
)
m_kc2.metric(
    "Kỳ vọng ngẫu nhiên lý thuyết",
    f"{kc_stat['ky_vong_tb']}%",
    f"Chênh lệch: {kc_stat['chenh_lech']:+.2f}%",
)
m_kc3.metric(
    "Chuỗi ăn / trượt hiện tại",
    f"Ăn {kc_stat['streak_hien_tai']}N" if kc_stat["streak_hien_tai"] > 0 else f"Xịt {kc_stat['miss_hien_tai']}N",
    f"Max ăn: {kc_stat['max_streak']}N | Max xịt: {kc_stat['max_miss']}N",
)
m_kc4.metric(
    f"Dự đoán ngày tới (VT{kc_vt_num:03d} = {kc_stat['val_vt_cuoi']})",
    f"{kc_stat['str_dai_tiep']} ({len(kc_stat['str_dai_tiep'])} số)",
    f"Loại {kc_cd}: {', '.join(str(x) for x in kc_stat['so_loai_tiep']) if kc_stat['so_loai_tiep'] else '-'}",
)

if kc_stat["dan_2so_tiep"]:
    render_copy_button(
        " ".join(kc_stat["dan_2so_tiep"]),
        label=f"📋 COPY DÀN 2S VT{kc_vt_num:03d} NGÀY TỚI ({len(kc_stat['dan_2so_tiep'])} SỐ)",
        key_suffix="vt_single_next",
    )

st.dataframe(df_kc_chitiet, use_container_width=True, hide_index=True, height=320)

chieu_cao_bang = int(st.slider("Chiều cao khung bảng cuộn (px)", min_value=250, max_value=1200, value=500, step=50))

tab1, tab2, tab3, tab4, tab5, tab6, tab7, tab8, tab9, tab10 = st.tabs([
    f"🎯 Chạm (≥{nguong_cham_chuan:g}%)",
    f"➕ Tổng (≥{nguong_cham_chuan:g}%)",
    f"🅰️ Đầu (≥{nguong_cham_chuan:g}%)",
    f"🅱️ Đuôi (≥{nguong_cham_chuan:g}%)",
    "📜 Lịch Sử Dàn Gốc",
    f"🟢 Lịch Sử Dàn Riêng (≥{nguong_cham_chuan:g}%)",
    "🟣 Lịch Sử Dàn Ghép Trong",
    "🟡 Lịch Sử Dàn Gộp",
    "🏆 Toàn Bộ Cầu Chuẩn Đang Dùng",
    "🎲 Soi Lô",
])

with tab1:
    st.dataframe(df_cham_map["Chạm"], use_container_width=True, hide_index=True, height=chieu_cao_bang)

with tab2:
    st.dataframe(df_cham_map["Tổng"], use_container_width=True, hide_index=True, height=chieu_cao_bang)

with tab3:
    st.dataframe(df_cham_map["Đầu"], use_container_width=True, hide_index=True, height=chieu_cao_bang)

with tab4:
    st.dataframe(df_cham_map["Đuôi"], use_container_width=True, hide_index=True, height=chieu_cao_bang)

with tab5:
    st.dataframe(df_ls_goc, use_container_width=True, hide_index=True, height=chieu_cao_bang)

with tab6:
    st.dataframe(df_ls_rieng, use_container_width=True, hide_index=True, height=chieu_cao_bang)

with tab7:
    st.dataframe(df_ls_ghep, use_container_width=True, hide_index=True, height=chieu_cao_bang)

with tab8:
    st.dataframe(df_ls_gop, use_container_width=True, hide_index=True, height=chieu_cao_bang)

with tab9:
    if not df_cau.empty:
        st.dataframe(df_cau, use_container_width=True, hide_index=True, height=chieu_cao_bang)
    else:
        st.info("Không có cầu đạt ngưỡng.")

with tab10:
    st.markdown("### 🎲 Soi Lô — Chỉ Ghép Các Vị Trí Cố Định & Xuất Cặp Lô Đánh Ngày Hôm Sau")

    add_c1, add_c2, add_c3, add_c4 = st.columns([1.0, 1.0, 1.0, 1.0])
    with add_c1:
        vt_a_fix = int(st.number_input("Vị trí cố định A", min_value=1, max_value=105, value=1, step=1, key="fix_vt_a"))
    with add_c2:
        vt_b_fix = int(st.number_input("Vị trí cố định B", min_value=1, max_value=105, value=2, step=1, key="fix_vt_b"))
    with add_c3:
        st.write("")
        if st.button("➕ Thêm cặp VT cố định", type="primary"):
            if vt_a_fix != vt_b_fix:
                new_pair_str = f"{vt_a_fix:03d}-{vt_b_fix:03d}"
                cur_pairs = parse_cap_vitri_co_dinh(st.session_state.cap_vt_co_dinh_text, so_vitri_dung)
                if (vt_a_fix - 1, vt_b_fix - 1) not in cur_pairs:
                    st.session_state.cap_vt_co_dinh_text = (
                        f"{st.session_state.cap_vt_co_dinh_text}, {new_pair_str}"
                        if st.session_state.cap_vt_co_dinh_text.strip()
                        else new_pair_str
                    )
                    st.rerun()
    with add_c4:
        st.write("")
        if st.button("♻️ Reset cặp VT mặc định"):
            st.session_state.cap_vt_co_dinh_text = ", ".join(
                f"{a + 1:03d}-{b + 1:03d}" for a, b in CAP_VI_TRI_CO_DINH_MAC_DINH
            )
            st.rerun()

    st.text_input(
        "Danh sách cặp vị trí cố định (chỉ ghép đúng các cặp này, định dạng `001-002, 001-005...`):",
        key="cap_vt_co_dinh_text",
    )

    lo_c1, lo_c2, lo_c3, lo_c4, lo_c5 = st.columns(5)
    with lo_c1:
        khung_nuoi_lo = int(st.selectbox("Khung nuôi lô (ngày)", [2, 3, 5, 7], index=1))
    with lo_c2:
        khung_bn_lo = int(st.selectbox("Khung bạc nhớ (ngày)", [1, 2, 3, 5, 7], index=1))
    with lo_c3:
        bong_co_dinh_ui = st.selectbox(
            "Bóng ghép VT cố định",
            ["Tất cả bóng", "Không", "Bóng dương", "Bóng âm"],
            index=0,
        )
    with lo_c4:
        st.write("")
        lay_ca_cap_dao_lo = st.checkbox("Lấy cả cặp đảo (AB-BA)", value=True)
    with lo_c5:
        st.write("")
        loc_khung_100 = st.checkbox("Lọc lô khung 100%", value=False)

    parsed_fixed_pairs = parse_cap_vitri_co_dinh(st.session_state.cap_vt_co_dinh_text, so_vitri_dung)
    if not parsed_fixed_pairs:
        st.warning("Chưa có cặp vị trí cố định hợp lệ (cần 2 vị trí khác nhau nằm trong phạm vi 001..105).")
        st.stop()

    kq_lo = phan_tich_lo_chuyen_sau(
        ds_ngay=ds_ngay,
        so_vitri_dung=so_vitri_dung,
        khung_nuoi=khung_nuoi_lo,
        khung_bac_nho=khung_bn_lo,
        lay_ca_cap_dao=lay_ca_cap_dao_lo,
        cap_vitri_co_dinh=parsed_fixed_pairs,
        bong_co_dinh_ui=bong_co_dinh_ui,
    )

    st.caption(
        f"Đang ghép **{len(kq_lo['valid_pairs'])}** cặp vị trí cố định | "
        f"Bảng 27 lô ngày cuối (**{ngay_cuoi['ngay']}**): **{' '.join(kq_lo['lo_ky_cuoi'])}**"
    )

    st.markdown("#### 1. Các Cặp Lô Cho Ngày Hôm Sau (Từ Các Cặp Vị Trí Cố Định)")
    if kq_lo["cap_lo_ngay_mai"]:
        render_copy_button(
            " ".join(kq_lo["cap_lo_ngay_mai"]),
            label=f"📋 COPY CÁC CẶP LÔ NGÀY HÔM SAU ({len(kq_lo['cap_lo_ngay_mai'])} CẶP)",
            key_suffix="cap_lo_ngay_mai_copy",
        )
        render_dan_co_dong(kq_lo["cap_lo_ngay_mai"], delimiter=" ", chip_class="lo-chip")

        dan_lo_don_ngay_mai = sorted({
            num
            for cap_str in kq_lo["cap_lo_ngay_mai"]
            for num in re.findall(r"\d{2}", cap_str)
        })
        if dan_lo_don_ngay_mai:
            st.caption(f"Danh sách từng con lô lẻ tương ứng ({len(dan_lo_don_ngay_mai)} số):")
            render_copy_button(
                " ".join(dan_lo_don_ngay_mai),
                label=f"📋 COPY TỪNG CON LÔ LẺ ({len(dan_lo_don_ngay_mai)} SỐ)",
                key_suffix="lo_le_ngay_mai_copy",
            )
            render_dan_co_dong(dan_lo_don_ngay_mai, delimiter=" ", chip_class="so-chip")

    if kq_lo["cau_co_dinh"]:
        df_fix_show = pd.DataFrame([
            {k: v for k, v in r.items() if not k.startswith("_")}
            for r in kq_lo["cau_co_dinh"]
        ])
        st.dataframe(df_fix_show, use_container_width=True, hide_index=True, height=250)

        top_fix_item = kq_lo["cau_co_dinh"][0]
        rows_kc_fix = []
        for idx_ky in range(len(ds_ngay) - 1):
            nhay_ky = top_fix_item["_nhay_counts"][idx_ky]
            va = ds_ngay[idx_ky]["vi_tri_105"][top_fix_item["_vt_a"]]
            vb = ds_ngay[idx_ky]["vi_tri_105"][top_fix_item["_vt_b"]]
            dan_ky = _ghep_2_vitri_thanh_lo(va, vb, top_fix_item["_bong_idx"], lay_ca_cap_dao_lo)
            dan_ky_set = set(dan_ky)
            trung_ky = [s for s in trich_27_lo_cuoi_giai(ds_ngay[idx_ky + 1]["giai_27"]) if s in dan_ky_set]
            rows_kc_fix.append({
                "Kỳ soi": f"{ds_ngay[idx_ky]['ngay']} -> {ds_ngay[idx_ky + 1]['ngay']}",
                "Cặp VT": f"VT{top_fix_item['_vt_a'] + 1:03d}={va} & VT{top_fix_item['_vt_b'] + 1:03d}={vb}",
                "Cặp lô kỳ đó": "-".join(dan_ky),
                "Số nháy": nhay_ky,
                "Lô trúng": ", ".join(trung_ky) if trung_ky else "-",
                "Kết quả": f"ĂN {nhay_ky} NHÁY" if nhay_ky > 0 else "TRƯỢT",
            })
        st.caption(
            f"Kiểm chứng lịch sử cặp cố định #1: **{top_fix_item['Cặp VT cố định']} ({top_fix_item['Bóng']})**"
        )
        st.dataframe(pd.DataFrame(rows_kc_fix), use_container_width=True, hide_index=True, height=200)

    st.markdown("#### 2. Cặp Vị Trí Cố Định Ăn 2 Nháy Trở Lên")
    if kq_lo["cau_nhieu_nhay"]:
        df_lo_2nhay = pd.DataFrame([
            {k: v for k, v in r.items() if not k.startswith("_")}
            for r in kq_lo["cau_nhieu_nhay"]
        ])
        st.dataframe(df_lo_2nhay, use_container_width=True, hide_index=True, height=220)
    else:
        st.info("Chưa ghi nhận cặp vị trí cố định nào có ≥ 2 nháy trong lịch sử hiện tại.")

    col_khung_name = f"Đỗ khung {khung_nuoi_lo}N (%)"
    ds_khung_hien_thi = (
        [r for r in kq_lo["cau_nuoi_khung"] if r[col_khung_name] >= 100.0]
        if loc_khung_100
        else kq_lo["cau_nuoi_khung"]
    )

    st.markdown(
        f"#### 3. Cặp Vị Trí Cố Định Nuôi Theo Khung {khung_nuoi_lo} Ngày "
        f"{'(ĐÃ LỌC 100%)' if loc_khung_100 else '(ĐỘ CHÍNH XÁC CAO NHẤT)'}"
    )
    if ds_khung_hien_thi:
        df_lo_khung = pd.DataFrame([
            {k: v for k, v in r.items() if not k.startswith("_")}
            for r in ds_khung_hien_thi
        ])
        st.dataframe(df_lo_khung, use_container_width=True, hide_index=True, height=230)
        cap_khung_mai = list(dict.fromkeys(r["Cặp lô ngày mai"] for r in ds_khung_hien_thi))
        if cap_khung_mai:
            render_copy_button(
                " ".join(cap_khung_mai),
                label=f"📋 COPY CẶP LÔ KHUNG {khung_nuoi_lo}N ({len(cap_khung_mai)} CẶP)",
                key_suffix="cap_lo_khung_copy",
            )
            render_dan_co_dong(cap_khung_mai, delimiter=" ", chip_class="lo-chip")
    else:
        if loc_khung_100:
            st.warning(
                f"Không có cặp vị trí cố định nào đạt **100% đỗ khung {khung_nuoi_lo}N** với lịch sử hiện tại. "
                "Tắt 'Lọc lô khung 100%' hoặc tăng khung nuôi (3N / 5N / 7N) để xem các cặp xếp hạng cao nhất."
            )
        else:
            st.info("Không đủ dữ liệu kỳ để đánh giá khung nuôi.")

    st.markdown(f"#### 4. Cầu Bạc Nhớ Lô & Bạc Nhớ Theo Tổng Lô (Khung {khung_bn_lo} Ngày)")
    bn_col1, bn_col2 = st.columns(2)
    with bn_col1:
        st.caption(f"Bạc nhớ lô 2 số từ ngày cuối ({ngay_cuoi['ngay']}) trong khung {khung_bn_lo} ngày:")
        if kq_lo["bn_rows"]:
            st.dataframe(pd.DataFrame(kq_lo["bn_rows"]), use_container_width=True, hide_index=True, height=220)
        else:
            st.info("Chưa có dữ liệu bạc nhớ lô.")
        if kq_lo["bn_dan_ky_toi"]:
            render_copy_button(
                " ".join(kq_lo["bn_dan_ky_toi"]),
                label=f"📋 COPY LÔ BẠC NHỚ KHUNG {khung_bn_lo}N ({len(kq_lo['bn_dan_ky_toi'])} SỐ)",
                key_suffix="lo_bac_nho_dan",
            )
            render_dan_co_dong(kq_lo["bn_dan_ky_toi"], delimiter=" ", chip_class="lo-chip")

    with bn_col2:
        bn_tong_info = kq_lo["bn_tong"]
        st.metric(
            f"Bạc nhớ Tổng lô Khung {khung_bn_lo}N",
            f"{bn_tong_info['ty_le_khung']}% ({bn_tong_info['khung_dung']}/{bn_tong_info['khung_tong']} khung)",
            f"Tổng dự đoán: {', '.join(str(x) for x in bn_tong_info['totals_ky_toi']) or '-'} ({len(bn_tong_info['dan_ky_toi'])} lô)",
        )
        if not bn_tong_info["df_bn"].empty:
            st.dataframe(bn_tong_info["df_bn"], use_container_width=True, hide_index=True, height=180)
        if not bn_tong_info["df_hist"].empty:
            st.dataframe(bn_tong_info["df_hist"], use_container_width=True, hide_index=True, height=150)
        if bn_tong_info["dan_ky_toi"]:
            render_copy_button(
                " ".join(bn_tong_info["dan_ky_toi"]),
                label=f"📋 COPY LÔ THEO TỔNG BẠC NHỚ ({len(bn_tong_info['dan_ky_toi'])} LÔ)",
                key_suffix="bn_tong_lo_dan",
            )
            render_dan_co_dong(bn_tong_info["dan_ky_toi"], delimiter=" ", chip_class="lo-chip")

    st.markdown(f"#### 5. Lô Xiên Bạc Nhớ — Cặp Lô Ngày Hôm Sau (Khung {khung_bn_lo} Ngày)")
    xien_info = kq_lo["lo_xien_bn"]
    x_col1, x_col2 = st.columns(2)
    with x_col1:
        st.metric(
            f"Tỷ lệ đỗ Xiên 2 theo khung {khung_bn_lo}N",
            f"{xien_info['ty_le_xien_khung']}% ({xien_info['xien_khung_dung']}/{xien_info['xien_khung_tong']} khung)",
            f"Cặp xiên kỳ tới: {len(xien_info['xien_pairs_ky_toi'])} cặp",
        )
        if not xien_info["df_xien_bn"].empty:
            st.dataframe(xien_info["df_xien_bn"], use_container_width=True, hide_index=True, height=220)
        if not xien_info["df_hist_xien"].empty:
            st.dataframe(xien_info["df_hist_xien"], use_container_width=True, hide_index=True, height=160)
    with x_col2:
        st.caption(f"Top cặp lô xiên 2 thường cùng xuất hiện trong khung {khung_bn_lo} ngày lịch sử:")
        if not xien_info["df_cung_ve"].empty:
            st.dataframe(xien_info["df_cung_ve"], use_container_width=True, hide_index=True, height=250)
        else:
            st.info("Chưa đủ dữ liệu khung để thống kê cặp lô cùng khung.")

    if xien_info["xien_pairs_ky_toi"]:
        render_copy_button(
            " ".join(xien_info["xien_pairs_ky_toi"]),
            label=f"📋 COPY LÔ XIÊN BẠC NHỚ ({len(xien_info['xien_pairs_ky_toi'])} CẶP)",
            key_suffix="lo_xien_bn_copy",
        )
        render_dan_co_dong(xien_info["xien_pairs_ky_toi"], delimiter=" ", chip_class="xien-chip")