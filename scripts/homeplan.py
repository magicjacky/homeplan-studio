#!/usr/bin/env python3
"""HomePlan Studio v1.3.0 — Zero-dependency Universal Floorplan Audit, 2D Lighting Plan, Offline 3D Simulator, Camera Capture, Native ImageGen Photoreal & Budget CLI."""

import argparse
import base64
import csv
import html
import json
import math
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SKILL_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = SKILL_ROOT / "assets"


def rect_intersection(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]) -> Tuple[float, float, float, float]:
    ax1, ay1, aw, ah = a
    bx1, by1, bw, bh = b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax1 + aw, bx1 + bw), min(ay1 + ah, by1 + bh)
    if ix2 > ix1 and iy2 > iy1:
        return (ix1, iy1, ix2 - ix1, iy2 - iy1)
    return (0.0, 0.0, 0.0, 0.0)


def infer_role(f: Dict[str, Any]) -> str:
    r = (f.get("role") or "").strip().lower()
    if r:
        return r
    txt = f"{f.get('id', '')} {f.get('name', '')}".lower()
    rules = [
        ("sofa", ["sofa", "沙发"]),
        ("coffee_table", ["coffee", "茶几"]),
        ("tv_console", ["tv_cab", "tv_console", "电视柜"]),
        ("dining_table", ["dining_tbl", "dining_table", "餐桌"]),
        ("sideboard", ["sideboard", "餐边", "水吧"]),
        ("wash_tower", ["wash", "洗烘", "洗衣", "家政柜"]),
        ("wardrobe", ["wardrobe", "衣柜"]),
        ("shoe_cabinet", ["entry_cab", "shoe", "鞋柜", "玄关柜"]),
        ("bed", ["bed", "床"]),
        ("kitchen_cabinet", ["kit_l1", "kitchen_cab", "橱柜", "地柜"]),
        ("fridge", ["fridge", "冰箱", "操作台"]),
        ("vanity", ["vanity", "浴室柜", "洗漱", "台盆"]),
        ("toilet", ["toilet", "马桶", "花洒", "淋浴"]),
        ("desk", ["desk", "书桌", "办公桌", "学习桌"]),
        ("plant", ["plant", "绿植", "橄榄", "琴叶榕"]),
    ]
    for role, keys in rules:
        if any(k in txt for k in keys):
            return role
    return "cabinet" if f.get("category") == "custom_cabinet" else "furniture"


def find_room(plan: Dict[str, Any], keywords: List[str]) -> Optional[Dict[str, Any]]:
    for r in plan.get("rooms", []):
        txt = f"{r.get('id', '')} {r.get('name', '')}".lower()
        if any(k in txt for k in keywords):
            return r
    return None


def default_materials() -> Dict[str, Any]:
    return {
        "walls": [
            {"id": "warm_white", "name": "珍珠暖白（立邦汝窑）", "hex": "#f3eee6", "price_per_sqm": 52},
            {"id": "cashmere", "name": "奶杏羊绒（可可蛋奶）", "hex": "#e9dcc9", "price_per_sqm": 58},
            {"id": "sage", "name": "淡鼠尾草绿（莫兰迪灰绿）", "hex": "#d7e0d6", "price_per_sqm": 64},
            {"id": "micro_cement", "name": "暖灰艺术微水泥漆", "hex": "#dad5cd", "price_per_sqm": 118},
        ],
        "floors": [
            {"id": "light_oak", "name": "浅橡木三层实木地板", "hex": "#cfa97c", "price_per_sqm": 245},
            {"id": "walnut", "name": "暖胡桃鱼骨拼木地板", "hex": "#9b724f", "price_per_sqm": 325},
            {"id": "matte_tile", "name": "浅米灰 750×1500 柔光砖", "hex": "#dcd7ce", "price_per_sqm": 268},
        ],
    }


def ensure_smart_cameras(plan: Dict[str, Any]) -> None:
    """Validate existing cameras or synthesize 3 unobstructed architectural wide-angle cameras."""
    cams = plan.get("cameras") or []
    fp = plan["meta"]["footprint_mm"]
    W, H = float(fp["width"]), float(fp["depth"])
    valid = []
    for c in cams:
        pos = c.get("pos")
        tgt = c.get("target")
        if isinstance(pos, list) and len(pos) == 3 and isinstance(tgt, list) and len(tgt) == 3:
            if 50 <= pos[0] <= W - 50 and 50 <= pos[2] <= H - 50:
                c.setdefault("fov", 60)
                valid.append(c)
    if len(valid) >= 3:
        plan["cameras"] = valid[:3]
        return

    liv = find_room(plan, ["living", "客厅", "起居"])
    din = find_room(plan, ["dining", "餐厅"])
    bal = find_room(plan, ["balcony", "阳台"])
    mb = find_room(plan, ["master", "主卧"])
    synthesized: List[Dict[str, Any]] = []

    if liv:
        lx, ly, lw, lh = liv["x"], liv["y"], liv["w"], liv["h"]
        # Cam 1: north edge of living looking south toward living + balcony
        c1_z = max(250, ly - 350) if din and din["y"] < ly else ly + 280
        c1_tz = (bal["y"] + bal["h"] * 0.65) if bal and bal["y"] >= ly + lh - 100 else (ly + lh - 150)
        synthesized.append({
            "id": "cam1",
            "name": "机位一 · 客餐厅全景",
            "pos": [round(lx + lw * 0.50), 1380, round(c1_z)],
            "target": [round(lx + lw * 0.49), 1100, round(c1_tz)],
            "fov": 60,
            "desc": "正望客厅沙发、茶几、悬浮电视柜与南向采光窗，锁定全屋主视角与软装材质",
        })
        # Cam 2: south balcony/window looking back across living toward dining & entry
        has_bal_divider = any(
            d.get("type") == "sliding" and abs((d["y1"] + d["y2"]) / 2 - (ly + lh)) < 180
            for d in plan.get("doors", [])
        )
        if bal and bal["y"] >= ly + lh - 100 and not has_bal_divider:
            c2_z = bal["y"] + bal["h"] * 0.70
        else:
            c2_z = ly + lh - 180
        c2_tz = (din["y"] + din["h"] * 0.25) if din else max(300, ly - 800)
        synthesized.append({
            "id": "cam2",
            "name": "机位二 · 阳台回望客餐厅",
            "pos": [round(lx + lw * 0.54), 1400, round(c2_z)],
            "target": [round(lx + lw * 0.48), 1120, round(c2_tz)],
            "fov": 60,
            "desc": "从阳台/客厅南沿反视角回望客厅、餐厅与入户区域，验证同款家具与动线一致性",
        })
    if mb:
        mx, my, mw, mh = mb["x"], mb["y"], mb["w"], mb["h"]
        # Place camera near east/inner doorway side looking across bed, wardrobe & south window
        bed = next((f for f in plan["furniture"] if f.get("room") == mb["id"] and infer_role(f) == "bed"), None)
        if bed and (bed["x"] + bed["w"] / 2) < (mx + mw / 2):
            px, pz = mx + mw - 180, my + mh * 0.45
            tx, tz = mx + mw * 0.28, my + mh * 0.52
        else:
            px, pz = mx + 220, my + mh * 0.45
            tx, tz = mx + mw * 0.72, my + mh * 0.52
        synthesized.append({
            "id": "cam3",
            "name": "机位三 · 主卧暖光全景",
            "pos": [round(px), 1380, round(pz)],
            "target": [round(tx), 980, round(tz)],
            "fov": 60,
            "desc": "平视主卧大床、通顶衣柜与采光大窗，核对衣柜门前净距与卧室氛围",
        })

    # Fallback generic cameras if rooms are unusual
    while len(synthesized) < 3:
        idx = len(synthesized) + 1
        synthesized.append({
            "id": f"cam{idx}",
            "name": f"机位 {idx} · 全屋透视",
            "pos": [round(W * 0.5), 1400, round(H * (0.25 if idx == 1 else 0.78))],
            "target": [round(W * 0.5), 1100, round(H * (0.80 if idx == 1 else 0.25))],
            "fov": 60,
            "desc": "建筑室内广角透视机位",
        })
    plan["cameras"] = synthesized[:3]


def normalize_plan(plan: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize arbitrary LLM-generated floorplan JSON so every CLI subcommand & 3D template works cleanly."""
    plan = json.loads(json.dumps(plan))
    meta = plan.setdefault("meta", {})
    rooms = plan.setdefault("rooms", [])
    walls = plan.setdefault("walls", [])
    windows = plan.setdefault("windows", [])
    doors = plan.setdefault("doors", [])
    furniture = plan.setdefault("furniture", [])

    if "footprint_mm" not in meta or not meta["footprint_mm"].get("width"):
        max_x = max([r["x"] + r["w"] for r in rooms] + [max(w["x1"], w["x2"]) for w in walls] + [9600])
        max_y = max([r["y"] + r["h"] for r in rooms] + [max(w["y1"], w["y2"]) for w in walls] + [7800])
        meta["footprint_mm"] = {"width": int(round(max_x)), "depth": int(round(max_y))}

    net_area = sum(r["w"] * r["h"] for r in rooms) / 1_000_000.0
    meta.setdefault("net_area_sqm", round(net_area, 1))
    meta.setdefault("gross_area_sqm", round(net_area / 0.80, 1))
    meta.setdefault("project_name", f"{meta['gross_area_sqm']:.0f}㎡ 住宅户型方案")
    meta.setdefault("version", "v1")
    meta.setdefault("ceiling_height_mm", 2800)
    meta.setdefault("style_name", "原木暖白极简")
    meta.setdefault("assumptions", [])

    for r in rooms:
        fl = (r.get("floor") or "").strip().lower()
        nm = r.get("name", "")
        if not fl or fl == "tile":
            if any(k in nm for k in ("卫", "浴", "干区")):
                r["floor"] = "tile_wet"
            elif "厨" in nm:
                r["floor"] = "tile_kitchen"
            elif "玄关" in nm or "过道" in nm:
                r["floor"] = "tile_entry"
            elif "阳台" in nm:
                r["floor"] = "tile_balcony"
            else:
                r["floor"] = "wood" if not fl else "tile_entry"

    for w in walls:
        w.setdefault("thickness", 200 if w.get("structural") else 120)

    for win in windows:
        win.setdefault("sill_mm", 850)
        win.setdefault("height_mm", 1550)

    for d in doors:
        d.setdefault("width", int(round(math.hypot(d["x2"] - d["x1"], d["y2"] - d["y1"]))))
        d.setdefault("name", d.get("id", "室内门"))

    default_colors = {
        "sofa": "#6b7068", "coffee_table": "#cfa97e", "tv_console": "#d8c3a5",
        "dining_table": "#d2b48c", "sideboard": "#ebe3d5", "wardrobe": "#f0ebe1",
        "shoe_cabinet": "#efe9df", "bed": "#dfd7cb", "kitchen_cabinet": "#e6e2da",
        "fridge": "#cfd4d8", "vanity": "#e9e5de", "toilet": "#f6f7f8",
        "desk": "#cfa97e", "wash_tower": "#f2eee6", "plant": "#5c7c58",
    }
    cab_roles = {"wardrobe", "shoe_cabinet", "sideboard", "tv_console", "kitchen_cabinet", "vanity", "wash_tower"}
    for i, f in enumerate(furniture):
        f.setdefault("id", f"F_ITEM_{i+1}")
        role = infer_role(f)
        f["role"] = role
        f.setdefault("h", 2500 if role in ("wardrobe", "shoe_cabinet", "wash_tower") else (760 if role in ("sofa", "dining_table", "desk") else 520))
        raw_cat = str(f.get("category") or "").lower()
        if role in cab_roles or any(k in raw_cat for k in ("custom", "cab", "定制")):
            f["category"] = "custom_cabinet"
        else:
            f["category"] = "furniture"
        f.setdefault("color", default_colors.get(role, "#ded8ce"))
        if not f.get("price_tiers"):
            base_p = float(f.get("price", 3800 if f["category"] == "custom_cabinet" else 2800))
            f["price_tiers"] = [
                {"tier": "性价比", "label": f"基础实用款 {f['name'][:8]}", "price": round(base_p * 0.65, -2)},
                {"tier": "主推款", "label": f"品质主推款 {f['name'][:8]}", "price": round(base_p, -2)},
                {"tier": "质感款", "label": f"高定升级款 {f['name'][:8]}", "price": round(base_p * 1.65, -2)},
            ]
        f.setdefault("default_tier", 1 if len(f["price_tiers"]) > 1 else 0)
        f.setdefault("tip", f"外廓尺寸锁定 {f['w']}×{f['d']}mm，采购前请复核现场净距。")

    mats = plan.get("materials")
    if not mats or not mats.get("walls") or not mats.get("floors"):
        plan["materials"] = default_materials()

    hr = plan.get("hard_renovation")
    if not hr or not hr.get("items"):
        na = float(meta["net_area_sqm"])
        wood_sqm = round(sum(r["w"] * r["h"] for r in rooms if r.get("floor") == "wood") / 1_000_000.0, 1) or round(na * 0.78, 1)
        wet_sqm = round(max(14.0, na - wood_sqm) * 1.6, 1)
        wall_sqm = round(na * 2.6, 1)
        plan["hard_renovation"] = {
            "description": f"基础硬装按 {na:.1f}㎡ 套内面积估算（水电改造、防水贴砖、找平腻子乳胶漆、吊顶无主灯、室内门与封窗）",
            "items": [
                {"name": "水电改造与全屋强弱电（含材料人工）", "unit": "㎡", "qty": na, "unit_price": 155},
                {"name": "客餐厅+卧室木地板/瓷砖及铺贴辅料", "unit": "㎡", "qty": wood_sqm, "unit_price": 245, "linked_to": "floor"},
                {"name": "厨卫防水+墙地砖铺贴与美缝", "unit": "㎡", "qty": wet_sqm, "unit_price": 280},
                {"name": "全屋石膏找平、耐水腻子与乳胶漆（含面漆）", "unit": "㎡", "qty": wall_sqm, "unit_price": 52, "linked_to": "wall"},
                {"name": "客餐厅局部双眼皮吊顶+无主灯筒射灯", "unit": "项", "qty": 1, "unit_price": 8600},
                {"name": "室内实木复合门+厨卫极窄移门+踢脚线", "unit": "项", "qty": 1, "unit_price": 10800},
                {"name": "断桥铝阳台封窗与窗台石", "unit": "㎡", "qty": round(max(6.0, na * 0.16), 1), "unit_price": 780},
            ],
        }

    ensure_smart_cameras(plan)
    return plan


def load_plan(path: Path) -> Dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return normalize_plan(raw)


def compute_budget(plan: Dict[str, Any], wall_id: Optional[str] = None, floor_id: Optional[str] = None) -> Dict[str, Any]:
    mats = plan.get("materials", {})
    walls_m = mats.get("walls", [])
    floors_m = mats.get("floors", [])
    wall_mat = next((m for m in walls_m if m["id"] == wall_id), walls_m[0] if walls_m else {"name": "乳胶漆", "price_per_sqm": 52})
    floor_mat = next((m for m in floors_m if m["id"] == floor_id), floors_m[0] if floors_m else {"name": "木地板", "price_per_sqm": 245})

    hard_rows, hard_total = [], 0.0
    for item in plan.get("hard_renovation", {}).get("items", []):
        up = float(item["unit_price"])
        name = item["name"]
        if item.get("linked_to") == "wall":
            up = float(wall_mat["price_per_sqm"])
            name = f"全屋墙面：{wall_mat['name']}（含找平腻子人工）"
        elif item.get("linked_to") == "floor":
            up = float(floor_mat["price_per_sqm"])
            name = f"客餐厅及卧室地面：{floor_mat['name']}（含铺贴辅料）"
        sub = round(float(item["qty"]) * up, 2)
        hard_total += sub
        hard_rows.append({"layer": "基础硬装", "room": "全屋", "name": name, "spec": f"{item['qty']} {item['unit']} × ¥{up:.0f}", "amount": sub})

    custom_rows, custom_total = [], 0.0
    furn_rows, furn_total = [], 0.0
    room_map = {r["id"]: r["name"] for r in plan.get("rooms", [])}
    for f in plan.get("furniture", []):
        tiers = f.get("price_tiers", [])
        idx = int(f.get("default_tier", 1))
        chosen = tiers[idx] if 0 <= idx < len(tiers) else (tiers[0] if tiers else {"tier": "主推款", "label": f["name"], "price": 0})
        amt = float(chosen["price"])
        row = {
            "layer": "全屋定制柜" if f.get("category") == "custom_cabinet" else "成品家具与家电",
            "room": room_map.get(f.get("room", ""), f.get("room", "")),
            "name": f["name"],
            "spec": f"{f['w']}×{f['d']}×{f['h']}mm | {chosen['tier']}：{chosen['label']}",
            "amount": amt,
        }
        if f.get("category") == "custom_cabinet":
            custom_total += amt
            custom_rows.append(row)
        else:
            furn_total += amt
            furn_rows.append(row)

    grand = round(hard_total + custom_total + furn_total, 2)
    return {
        "wall_material": wall_mat["name"],
        "floor_material": floor_mat["name"],
        "hard_total": round(hard_total, 2),
        "custom_total": round(custom_total, 2),
        "furniture_total": round(furn_total, 2),
        "grand_total": grand,
        "rows": hard_rows + custom_rows + furn_rows,
    }


def run_audit(plan: Dict[str, Any]) -> Dict[str, Any]:
    rooms = {r["id"]: r for r in plan.get("rooms", [])}
    furniture = plan.get("furniture", [])
    doors = plan.get("doors", [])
    walls = plan.get("walls", [])

    checks: List[Dict[str, Any]] = []
    issues: List[Dict[str, Any]] = []

    # 1. Door 90-degree swing sweep collisions
    door_fail = []
    for d in doors:
        if not d.get("sweep_box") or d.get("type") == "swing_out":
            continue
        sb = tuple(float(v) for v in d["sweep_box"])
        for f in furniture:
            fb = (float(f["x"]), float(f["y"]), float(f["w"]), float(f["d"]))
            inter = rect_intersection(sb, fb)
            if inter[2] > 20 and inter[3] > 20:
                overlap_mm = int(max(inter[2], inter[3]))
                msg = f"{d['name']}90°开启弧与「{f['name']}」发生碰撞（重叠约 {overlap_mm}mm）"
                door_fail.append(msg)
                issues.append({
                    "code": "DOOR_SWEEP_COLLISION", "severity": "FAIL", "room": d.get("room", ""),
                    "title": f"门扇撞柜：{d['name']}", "detail": msg,
                    "box": [round(v) for v in inter], "focus_box": [round(v) for v in sb],
                })
    checks.append({
        "id": "CHK_01_DOOR_SWEEP", "name": "室内门 90° 开启弧防撞检查",
        "status": "PASS" if not door_fail else "FAIL",
        "summary": "全部内开门扇 90° 开启弧线 0 碰撞" if not door_fail else "；".join(door_fail),
    })

    # 2. Living room depth clearance formula (supports both East-West & North-South living layouts!)
    liv = find_room(plan, ["living", "客厅", "起居"])
    liv_fail, liv_note = [], "未检出客厅三件套，跳过深度公式"
    if liv:
        sofa = next((f for f in furniture if infer_role(f) == "sofa"), None)
        coffee = next((f for f in furniture if infer_role(f) == "coffee_table"), None)
        tv = next((f for f in furniture if infer_role(f) == "tv_console"), None)
        if sofa and coffee and tv:
            # Determine axis: East-West if TV & sofa separated more along X than Y
            scx, scy = sofa["x"] + sofa["w"] / 2, sofa["y"] + sofa["h"] / 2 if False else sofa["y"] + sofa["d"] / 2
            tcx, tcy = tv["x"] + tv["w"] / 2, tv["y"] + tv["d"] / 2
            horiz = abs(scx - tcx) >= abs(scy - tcy)
            if horiz:
                span = liv["w"]
                s_dep, c_dep, t_dep = sofa["w"], coffee["w"], tv["w"]
                if tcx < scx:
                    gap_tv = coffee["x"] - (tv["x"] + tv["w"])
                    gap_sf = sofa["x"] - (coffee["x"] + coffee["w"])
                    box = [tv["x"] + tv["w"], coffee["y"], sofa["x"] - (tv["x"] + tv["w"]), coffee["d"]]
                else:
                    gap_sf = coffee["x"] - (sofa["x"] + sofa["w"])
                    gap_tv = tv["x"] - (coffee["x"] + coffee["w"])
                    box = [sofa["x"] + sofa["w"], coffee["y"], tv["x"] - (sofa["x"] + sofa["w"]), coffee["d"]]
            else:
                span = liv["h"]
                s_dep, c_dep, t_dep = sofa["d"], coffee["d"], tv["d"]
                if tcy < scy:
                    gap_tv = coffee["y"] - (tv["y"] + tv["d"])
                    gap_sf = sofa["y"] - (coffee["y"] + coffee["d"])
                    box = [coffee["x"], tv["y"] + tv["d"], coffee["w"], sofa["y"] - (tv["y"] + tv["d"])]
                else:
                    gap_sf = coffee["y"] - (sofa["y"] + sofa["d"])
                    gap_tv = tv["y"] - (coffee["y"] + coffee["d"])
                    box = [coffee["x"], sofa["y"] + sofa["d"], coffee["w"], tv["y"] - (sofa["y"] + sofa["d"])]
            total_occ = int(round(s_dep + c_dep + t_dep))
            gap_tv, gap_sf = int(round(gap_tv)), int(round(gap_sf))
            liv_note = f"客厅净宽 {span}mm，家具总占 {total_occ}mm（沙发{s_dep}+茶几{c_dep}+电视柜{t_dep}），电视柜前通道 {gap_tv}mm，沙发前通道 {gap_sf}mm"
            if gap_tv < 550 or gap_sf < 550:
                min_g = min(gap_tv, gap_sf)
                liv_fail.append(f"{liv_note}（最小净距 {min_g}mm < 550mm 红线）")
                issues.append({
                    "code": "LIVING_DEPTH_TIGHT", "severity": "FAIL", "room": liv["id"],
                    "title": f"客厅过道卡深度（仅 {min_g}mm）", "detail": liv_fail[-1],
                    "box": [round(max(0, v)) for v in box],
                    "focus_box": [liv["x"], liv["y"], liv["w"], liv["h"]],
                })
    checks.append({
        "id": "CHK_02_LIVING_DEPTH", "name": "客厅净宽深度公式校验（双侧通行 ≥550mm）",
        "status": "PASS" if not liv_fail else "FAIL",
        "summary": liv_note if not liv_fail else liv_fail[0],
    })

    # 3. Dining chair pull-out & main corridor clearance (>= 900mm)
    din = find_room(plan, ["dining", "餐厅"])
    din_fail, din_note = [], "未检出独立餐桌，跳过餐厅通道校验"
    if din:
        tbl = next((f for f in furniture if infer_role(f) == "dining_table"), None)
        if tbl:
            chair_pull = 550
            # Find the widest free circulation side along west/east of dining room (closest to corridor/walkway)
            west_sp = tbl["x"] - din["x"]
            east_sp = (din["x"] + din["w"]) - (tbl["x"] + tbl["w"])
            # Check if sideboard blocks east -> main corridor is west; otherwise pick whichever side faces corridor
            cor = find_room(plan, ["corridor", "走廊", "过道"])
            if cor and cor["x"] + cor["w"] <= din["x"] + 200:
                side_lbl, free_sp = "西侧", west_sp
                box = [din["x"], tbl["y"], max(200, west_sp), tbl["d"]]
            elif cor and cor["x"] >= din["x"] + din["w"] - 200:
                side_lbl, free_sp = "东侧", east_sp
                box = [tbl["x"] + tbl["w"], tbl["y"], max(200, east_sp), tbl["d"]]
            else:
                if west_sp >= east_sp:
                    side_lbl, free_sp = "西侧", west_sp
                    box = [din["x"], tbl["y"], max(200, west_sp), tbl["d"]]
                else:
                    side_lbl, free_sp = "东侧", east_sp
                    box = [tbl["x"] + tbl["w"], tbl["y"], max(200, east_sp), tbl["d"]]
            aisle = int(round(free_sp - chair_pull))
            din_note = f"餐桌{side_lbl}距过道边界 {int(round(free_sp))}mm，扣除拉椅 550mm 后主通道净宽 {aisle}mm"
            if aisle < 900:
                din_fail.append(f"{din_note}（< 900mm 主过道红线）")
                issues.append({
                    "code": "DINING_AISLE_BLOCKED", "severity": "FAIL", "room": din["id"],
                    "title": f"餐厅拉椅堵主过道（剩 {aisle}mm）", "detail": din_fail[-1],
                    "box": [round(v) for v in box],
                    "focus_box": [din["x"], tbl["y"] - 100, din["w"], tbl["d"] + 200],
                })
    checks.append({
        "id": "CHK_03_MAIN_CORRIDOR", "name": "餐厅拉椅与卧室主过道净宽校验（≥900mm）",
        "status": "PASS" if not din_fail else "FAIL",
        "summary": din_note if not din_fail else din_fail[0],
    })

    # 4. Wardrobe / Cabinet swing-door front opening clearance (>= 600mm)
    ward_fail, ward_notes = [], []
    for f in furniture:
        role = infer_role(f)
        side = f.get("door_open_side")
        req = int(f.get("clearance_req_mm", 600 if role == "wardrobe" else (500 if role == "shoe_cabinet" else 0)))
        if not side and role == "wardrobe":
            # Auto-infer open side toward room interior
            r = rooms.get(f.get("room", ""))
            if r:
                rcx, rcy = r["x"] + r["w"] / 2, r["y"] + r["h"] / 2
                fcx, fcy = f["x"] + f["w"] / 2, f["y"] + f["d"] / 2
                if f["w"] >= f["d"]:
                    side = "south" if rcy > fcy else "north"
                else:
                    side = "east" if rcx > fcx else "west"
        if not side or req <= 0:
            continue
        fx, fy, fw, fd = float(f["x"]), float(f["y"]), float(f["w"]), float(f["d"])
        if side == "south":
            zone = (fx, fy + fd, fw, req)
        elif side == "north":
            zone = (fx, fy - req, fw, req)
        elif side == "east":
            zone = (fx + fw, fy, req, fd)
        else:
            zone = (fx - req, fy, req, fd)
        blocked_by = None
        for other in furniture:
            if other["id"] == f["id"] or other.get("room") != f.get("room"):
                continue
            ob = (float(other["x"]), float(other["y"]), float(other["w"]), float(other["d"]))
            inter = rect_intersection(zone, ob)
            if inter[2] > 10 and inter[3] > 10:
                if side == "south":
                    actual_gap = int(ob[1] - (fy + fd))
                elif side == "north":
                    actual_gap = int(fy - (ob[1] + ob[3]))
                elif side == "east":
                    actual_gap = int(ob[0] - (fx + fw))
                else:
                    actual_gap = int(fx - (ob[0] + ob[2]))
                blocked_by = other["name"]
                ward_fail.append(f"「{f['name']}」开门侧被「{other['name']}」阻挡（实留 {actual_gap}mm < 要求 {req}mm）")
                issues.append({
                    "code": "WARDROBE_CLEARANCE_LOW", "severity": "FAIL", "room": f.get("room", ""),
                    "title": f"衣柜门打不开（实留 {actual_gap}mm）", "detail": ward_fail[-1],
                    "box": [round(v) for v in zone], "focus_box": [round(fx), round(fy), round(fw), round(fd + req)],
                })
                break
        if not blocked_by:
            ward_notes.append(f"{f['name'].split('（')[0]}≥{req}mm")
    checks.append({
        "id": "CHK_04_CABINET_CLEARANCE", "name": "全屋定制柜平开门操作净距校验（≥600mm）",
        "status": "PASS" if not ward_fail else "FAIL",
        "summary": ("全部衣柜/玄关柜门前净空达标（" + "、".join(ward_notes) + "）") if not ward_fail else "；".join(ward_fail),
    })

    # 5. Furniture-to-furniture physical overlap & room boundary check
    ov_fail = []
    for i, a in enumerate(furniture):
        ab = (float(a["x"]), float(a["y"]), float(a["w"]), float(a["d"]))
        r = rooms.get(a.get("room", ""))
        if r:
            if ab[0] < r["x"] - 15 or ab[1] < r["y"] - 15 or ab[0] + ab[2] > r["x"] + r["w"] + 15 or ab[1] + ab[3] > r["y"] + r["h"] + 15:
                ov_fail.append(f"「{a['name']}」超出所在房间「{r['name']}」边界")
                issues.append({
                    "code": "FURNITURE_OOB", "severity": "FAIL", "room": a.get("room", ""),
                    "title": f"家具穿墙越界：{a['name'][:8]}", "detail": ov_fail[-1],
                    "box": [round(v) for v in ab], "focus_box": [r["x"], r["y"], r["w"], r["h"]],
                })
        for b in furniture[i + 1:]:
            bb = (float(b["x"]), float(b["y"]), float(b["w"]), float(b["d"]))
            inter = rect_intersection(ab, bb)
            if inter[2] > 15 and inter[3] > 15:
                ov_fail.append(f"「{a['name']}」与「{b['name']}」实体重叠")
                issues.append({
                    "code": "FURNITURE_OVERLAP", "severity": "FAIL", "room": a.get("room", ""),
                    "title": "家具实体重叠", "detail": ov_fail[-1],
                    "box": [round(v) for v in inter], "focus_box": [round(v) for v in inter],
                })
    checks.append({
        "id": "CHK_05_BOUNDS_OVERLAP", "name": "全屋家具边界与实体零重叠校验",
        "status": "PASS" if not ov_fail else "FAIL",
        "summary": f"{len(furniture)} 件家具与定制柜全部在房间净边界内、零重叠" if not ov_fail else "；".join(ov_fail),
    })

    # 6. Structural wall integrity & entry door delivery check
    struct_cnt = sum(1 for w in walls if w.get("structural"))
    entry_door = next((d for d in doors if d.get("type") == "swing_out" or "入户" in d.get("name", "") or "entry" in d.get("id", "").lower()), None)
    sofa = next((f for f in furniture if infer_role(f) == "sofa"), None)
    deliv_ok = struct_cnt > 0
    deliv_msg = f"承重剪力墙 {struct_cnt} 段全部锁定未拆改" if struct_cnt > 0 else "未标记承重剪力墙（请核对原图黑色实心墙体）"
    if entry_door and sofa:
        s_len = max(sofa["w"], sofa["d"])
        if sofa["h"] > 850:
            deliv_ok = False
            deliv_msg += f"；沙发高度 {sofa['h']}mm 通过 {entry_door['width']}mm 入户门过紧"
        else:
            deliv_msg += f"；直排沙发（高 {sofa['h']}mm × 长 {s_len}mm）可顺利通过 {entry_door['width']}mm 入户门"
    checks.append({
        "id": "CHK_06_STRUCTURAL_DELIVERY", "name": "承重墙红线锁定与大件入户路径核查",
        "status": "PASS" if deliv_ok else "FAIL", "summary": deliv_msg,
    })

    return {
        "project_name": plan["meta"]["project_name"],
        "version": plan["meta"]["version"],
        "passed": all(c["status"] == "PASS" for c in checks),
        "pass_count": sum(1 for c in checks if c["status"] == "PASS"),
        "fail_count": sum(1 for c in checks if c["status"] == "FAIL"),
        "checks": checks,
        "issues": issues,
    }


def compute_dynamic_dims(plan: Dict[str, Any]) -> Tuple[List[Tuple[float, float, float, float, str]], List[Tuple[float, float, float, float, str]]]:
    """Compute outer X/Y architectural dimension chains directly from room edges."""
    fp = plan["meta"]["footprint_mm"]
    W, H = float(fp["width"]), float(fp["depth"])
    rooms = plan.get("rooms", [])
    # Top row edges (rooms touching y <= 100)
    top_xs = sorted({0, int(W)} | {int(r["x"]) for r in rooms if r["y"] <= 100} | {int(r["x"] + r["w"]) for r in rooms if r["y"] <= 100})
    # Filter tiny slivers < 350mm
    clean_xs = [top_xs[0]]
    for x in top_xs[1:]:
        if x - clean_xs[-1] >= 450:
            clean_xs.append(x)
        else:
            clean_xs[-1] = x
    left_ys = sorted({0, int(H)} | {int(r["y"]) for r in rooms if r["x"] <= 100} | {int(r["y"] + r["h"]) for r in rooms if r["x"] <= 100})
    clean_ys = [left_ys[0]]
    for y in left_ys[1:]:
        if y - clean_ys[-1] >= 450:
            clean_ys.append(y)
        else:
            clean_ys[-1] = y
    right_ys = sorted({0, int(H)} | {int(r["y"]) for r in rooms if r["x"] + r["w"] >= W - 150} | {int(r["y"] + r["h"]) for r in rooms if r["x"] + r["w"] >= W - 150})
    clean_rys = [right_ys[0]]
    for y in right_ys[1:]:
        if y - clean_rys[-1] >= 450:
            clean_rys.append(y)
        else:
            clean_rys[-1] = y

    raw_dims = []
    for a, b in zip(clean_xs, clean_xs[1:]):
        raw_dims.append((a, -640, b, -640, f"{b - a}"))
    raw_dims.append((0, -1060, W, -1060, f"总宽 {int(W)} mm"))
    for a, b in zip(clean_ys, clean_ys[1:]):
        raw_dims.append((-480, a, -480, b, f"{b - a}"))
    raw_dims.append((-920, 0, -920, H, f"总深 {int(H)} mm"))
    for a, b in zip(clean_rys, clean_rys[1:]):
        raw_dims.append((W + 480, a, W + 480, b, f"{b - a}"))

    liv = find_room(plan, ["living", "客厅", "起居"])
    plan2d_dims = []
    for a, b in zip(clean_xs, clean_xs[1:]):
        lbl = f"客厅净宽 {b - a}" if (liv and abs(a - liv["x"]) < 100 and abs(b - (liv["x"] + liv["w"])) < 100) else f"{b - a}"
        plan2d_dims.append((a, -400, b, -400, lbl))
    for a, b in zip(clean_ys, clean_ys[1:]):
        plan2d_dims.append((-400, a, -400, b, f"{b - a}"))
    return raw_dims, plan2d_dims


def render_raw_floorplan_html(plan: Dict[str, Any]) -> str:
    fp = plan["meta"]["footprint_mm"]
    W, H = fp["width"], fp["depth"]
    gross = plan["meta"]["gross_area_sqm"]
    net = plan["meta"]["net_area_sqm"]
    pad = 1420
    vb_w, vb_h = W + pad * 2, H + pad * 2
    ox, oy = pad, pad

    room_svg = []
    for r in plan["rooms"]:
        cx, cy = ox + r["x"] + r["w"] / 2, oy + r["y"] + r["h"] / 2
        area = r["w"] * r["h"] / 1_000_000
        narrow = r["w"] < 1200
        fs_name, fs_dim, fs_area = (150, 112, 105) if narrow else (245, 165, 145)
        dy1, dy2, dy3 = (-75, 105, 250) if narrow else (-90, 160, 370)
        short_name = r["name"][:2] if (narrow and len(r["name"]) > 3) else r["name"]
        room_svg.append(
            f'<rect x="{ox+r["x"]}" y="{oy+r["y"]}" width="{r["w"]}" height="{r["h"]}" fill="#fcfcfd" stroke="#cbd5e1" stroke-width="10"/>'
            f'<text x="{cx}" y="{cy + dy1}" text-anchor="middle" font-size="{fs_name}" font-weight="700" fill="#1e293b">{html.escape(short_name)}</text>'
            f'<text x="{cx}" y="{cy + dy2}" text-anchor="middle" font-size="{fs_dim}" fill="#64748b">{r["w"]}×{r["h"]}</text>'
            f'<text x="{cx}" y="{cy + dy3}" text-anchor="middle" font-size="{fs_area}" fill="#94a3b8">{area:.1f}㎡</text>'
        )

    wall_svg = [
        f'<line x1="{ox+w["x1"]}" y1="{oy+w["y1"]}" x2="{ox+w["x2"]}" y2="{oy+w["y2"]}" stroke="{"#0f172a" if w.get("structural") else "#64748b"}" stroke-width="{w["thickness"]}" stroke-linecap="square"/>'
        for w in plan["walls"]
    ]
    win_svg = [
        f'<line x1="{ox+win["x1"]}" y1="{oy+win["y1"]}" x2="{ox+win["x2"]}" y2="{oy+win["y2"]}" stroke="#ffffff" stroke-width="240"/>'
        f'<line x1="{ox+win["x1"]}" y1="{oy+win["y1"]}" x2="{ox+win["x2"]}" y2="{oy+win["y2"]}" stroke="#0284c7" stroke-width="70"/>'
        for win in plan["windows"]
    ]
    door_svg = []
    for d in plan["doors"]:
        if d.get("type") == "sliding":
            door_svg.append(f'<line x1="{ox+d["x1"]}" y1="{oy+d["y1"]}" x2="{ox+d["x2"]}" y2="{oy+d["y2"]}" stroke="#0f766e" stroke-width="65" stroke-dasharray="140,80"/>')
        elif d.get("type") == "swing_out":
            mx = ox + (d["x1"] + d["x2"]) / 2
            door_svg.append(
                f'<line x1="{ox+d["x1"]}" y1="{oy+d["y1"]}" x2="{ox+d["x2"]}" y2="{oy+d["y2"]}" stroke="#ffffff" stroke-width="230"/>'
                f'<rect x="{ox+min(d["x1"],d["x2"])}" y="{oy+min(d["y1"],d["y2"])-280}" width="{d["width"]}" height="280" fill="rgba(14,165,233,0.10)" stroke="#0ea5e9" stroke-width="24" stroke-dasharray="60,50"/>'
                f'<text x="{mx}" y="{oy+min(d["y1"],d["y2"])-90}" text-anchor="middle" font-size="130" font-weight="700" fill="#0284c7">入户门 {d["width"]}</text>'
            )
        elif d.get("sweep_box"):
            sx, sy, sw, sh = d["sweep_box"]
            door_svg.append(
                f'<rect x="{ox+sx}" y="{oy+sy}" width="{sw}" height="{sh}" fill="rgba(14,165,233,0.06)" stroke="#0ea5e9" stroke-width="22" stroke-dasharray="70,60"/>'
                f'<line x1="{ox+d["x1"]}" y1="{oy+d["y1"]}" x2="{ox+d["x2"]}" y2="{oy+d["y2"]}" stroke="#ffffff" stroke-width="220"/>'
            )

    raw_dims, _ = compute_dynamic_dims(plan)
    dim_svg = []
    for x1, y1, x2, y2, lbl in raw_dims:
        mx, my = ox + (x1 + x2) / 2, oy + (y1 + y2) / 2
        vert = (x1 == x2)
        rot = f' transform="rotate(-90 {mx} {my})"' if vert else ""
        bw = 1320 if len(lbl) > 6 else 740
        dim_svg.append(
            f'<line x1="{ox+x1}" y1="{oy+y1}" x2="{ox+x2}" y2="{oy+y2}" stroke="#475569" stroke-width="24"/>'
            f'<circle cx="{ox+x1}" cy="{oy+y1}" r="42" fill="#475569"/>'
            f'<circle cx="{ox+x2}" cy="{oy+y2}" r="42" fill="#475569"/>'
            f'<rect x="{mx-bw/2}" y="{my-135}" width="{bw}" height="250" fill="#ffffff" rx="30"{rot}/>'
            f'<text x="{mx}" y="{my+55}" text-anchor="middle" font-size="185" font-weight="700" fill="#334155"{rot}>{lbl}</text>'
        )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<title>{gross:.0f}㎡ 原始带尺寸户型图</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: "Microsoft YaHei", "PingFang SC", sans-serif; background: #f8fafc; padding: 28px; color: #0f172a; }}
  .sheet {{ max-width: 1120px; margin: 0 auto; background: #fff; border: 1px solid #e2e8f0; border-radius: 16px; padding: 28px 34px; box-shadow: 0 12px 32px rgba(15,23,42,0.06); }}
  .hdr {{ display: flex; justify-content: space-between; align-items: flex-end; border-bottom: 2px solid #0f172a; padding-bottom: 14px; margin-bottom: 18px; }}
  .hdr h1 {{ font-size: 26px; font-weight: 800; letter-spacing: 0.5px; }}
  .hdr .sub {{ font-size: 14px; color: #475569; margin-top: 4px; }}
  .badge {{ background: #0f172a; color: #fff; font-size: 13px; padding: 6px 14px; border-radius: 999px; font-weight: 600; }}
  .legend {{ display: flex; gap: 22px; font-size: 13px; color: #475569; margin-top: 12px; justify-content: center; }}
  .dot {{ display: inline-block; width: 14px; height: 10px; vertical-align: middle; margin-right: 6px; border-radius: 2px; }}
</style>
</head>
<body>
<div class="sheet">
  <div class="hdr">
    <div>
      <h1>{html.escape(plan['meta']['project_name'].split('·')[0].strip())} · 原始建筑户型图（带毫米净尺寸）</h1>
      <div class="sub">建筑面积约 {gross:.1f}㎡ · 套内使用面积约 {net:.1f}㎡ · 单位：mm</div>
    </div>
    <div class="badge">原始底图 · SCALE 1:65</div>
  </div>
  <svg viewBox="0 0 {vb_w} {vb_h}" width="100%" style="display:block;max-height:760px;">
    {''.join(room_svg)}{''.join(wall_svg)}{''.join(win_svg)}{''.join(door_svg)}{''.join(dim_svg)}
    <g transform="translate({vb_w - 580}, 420)">
      <circle cx="0" cy="0" r="230" fill="#f8fafc" stroke="#0f172a" stroke-width="24"/>
      <polygon points="0,-165 82,95 0,42 -82,95" fill="#0f172a"/>
      <text x="0" y="390" text-anchor="middle" font-size="165" font-weight="800" fill="#0f172a">N 北</text>
    </g>
  </svg>
  <div class="legend">
    <span><i class="dot" style="background:#0f172a"></i>黑色实心：承重剪力墙（严禁拆改）</span>
    <span><i class="dot" style="background:#64748b"></i>深灰细线：非承重轻质隔墙</span>
    <span><i class="dot" style="background:#0284c7"></i>蓝线：采光窗 / 落地窗</span>
    <span><i class="dot" style="background:#0ea5e9;opacity:0.45"></i>虚线框：室内门 90° 开启弧线区</span>
  </div>
</div>
</body>
</html>"""


def render_plan2d_html(plan: Dict[str, Any], audit: Optional[Dict[str, Any]] = None) -> str:
    fp = plan["meta"]["footprint_mm"]
    W, H = fp["width"], fp["depth"]
    gross = plan["meta"]["gross_area_sqm"]
    net = plan["meta"]["net_area_sqm"]
    pad = 920
    vb_w, vb_h = W + pad * 2, H + pad * 2
    ox, oy = pad, pad
    budget = compute_budget(plan)
    audit = audit or run_audit(plan)

    floor_fills = {
        "wood": "#f2e5d3", "tile_wet": "#e3ecef", "tile_entry": "#e8e4dc",
        "tile_kitchen": "#e5eaec", "tile_balcony": "#ece9e1",
    }

    parts = []
    for r in plan["rooms"]:
        fill = floor_fills.get(r.get("floor", "wood"), "#f2e5d3")
        parts.append(f'<rect x="{ox+r["x"]}" y="{oy+r["y"]}" width="{r["w"]}" height="{r["h"]}" fill="{fill}" stroke="#cbd5e1" stroke-width="8"/>')
        cx, cy = ox + r["x"] + r["w"] / 2, oy + r["y"] + r["h"] / 2
        if r["w"] >= 1100:
            rfs = 150 if r["w"] < 1400 else 195
            parts.append(f'<text x="{cx}" y="{cy - 40}" text-anchor="middle" font-size="{rfs}" font-weight="700" fill="rgba(51,65,85,0.34)">{html.escape(r["name"])}</text>')

    for f in plan["furniture"]:
        fx, fy, fw, fd = ox + f["x"], oy + f["y"], f["w"], f["d"]
        is_cab = f.get("category") == "custom_cabinet"
        stroke = "#7c5c3e" if is_cab else "#475569"
        fill = f.get("color", "#e2e8f0")
        parts.append(f'<rect x="{fx}" y="{fy}" width="{fw}" height="{fd}" rx="40" fill="{fill}" stroke="{stroke}" stroke-width="26"/>')
        label = f["name"].split("（")[0][:6]
        cx, cy = fx + fw / 2, fy + fd / 2
        vertical = (fd > fw * 1.45 and fw < 920)
        span = fd if vertical else fw
        thick = fw if vertical else fd
        fs_l = min(132, max(82, int(span / max(len(label) + 1.2, 4.5))))
        fs_d = min(105, max(72, int(fs_l * 0.78)))
        rot = f' transform="rotate(-90 {cx} {cy})"' if vertical else ""
        is_dark = infer_role(f) == "sofa"
        tc1 = "#f8fafc" if is_dark else "#1e293b"
        tc2 = "#cbd5e1" if is_dark else "#475569"
        if thick < 440:
            compact_fs = min(100, max(68, int(span / max(len(label) + 4.8, 7.5))))
            parts.append(f'<text x="{cx}" y="{cy + compact_fs * 0.35:.0f}" text-anchor="middle" font-size="{compact_fs}" font-weight="700" fill="{tc1}"{rot}>{html.escape(label)} {f["w"]}×{f["d"]}</text>')
        else:
            parts.append(f'<text x="{cx}" y="{cy - fs_d * 0.25:.0f}" text-anchor="middle" font-size="{fs_l}" font-weight="700" fill="{tc1}"{rot}>{html.escape(label)}</text>')
            parts.append(f'<text x="{cx}" y="{cy + fs_d * 1.05:.0f}" text-anchor="middle" font-size="{fs_d}" fill="{tc2}"{rot}>{f["w"]}×{f["d"]}</text>')

    for w in plan["walls"]:
        col = "#1e293b" if w.get("structural") else "#64748b"
        parts.append(f'<line x1="{ox+w["x1"]}" y1="{oy+w["y1"]}" x2="{ox+w["x2"]}" y2="{oy+w["y2"]}" stroke="{col}" stroke-width="{w["thickness"]}" stroke-linecap="square"/>')

    for win in plan["windows"]:
        parts.append(f'<line x1="{ox+win["x1"]}" y1="{oy+win["y1"]}" x2="{ox+win["x2"]}" y2="{oy+win["y2"]}" stroke="#ffffff" stroke-width="220"/>')
        parts.append(f'<line x1="{ox+win["x1"]}" y1="{oy+win["y1"]}" x2="{ox+win["x2"]}" y2="{oy+win["y2"]}" stroke="#38bdf8" stroke-width="65"/>')

    for d in plan["doors"]:
        if d.get("type") == "sliding":
            parts.append(f'<line x1="{ox+d["x1"]}" y1="{oy+d["y1"]}" x2="{ox+d["x2"]}" y2="{oy+d["y2"]}" stroke="#0d9488" stroke-width="60" stroke-dasharray="120,70"/>')
        elif d.get("sweep_box") and d.get("type") != "swing_out":
            sx, sy, sw, sh = d["sweep_box"]
            parts.append(f'<rect x="{ox+sx}" y="{oy+sy}" width="{sw}" height="{sh}" fill="rgba(16,185,129,0.08)" stroke="#10b981" stroke-width="24" stroke-dasharray="70,55"/>')

    if audit.get("issues"):
        for idx, iss in enumerate(audit["issues"], 1):
            bx, by, bw, bh = iss["box"]
            parts.append(
                f'<rect x="{ox+bx}" y="{oy+by}" width="{bw}" height="{bh}" fill="rgba(239,68,68,0.28)" stroke="#dc2626" stroke-width="38" stroke-dasharray="90,60" rx="40"/>'
                f'<circle cx="{ox+bx+bw/2}" cy="{oy+by+bh/2}" r="165" fill="#dc2626"/>'
                f'<text x="{ox+bx+bw/2}" y="{oy+by+bh/2+58}" text-anchor="middle" font-size="180" font-weight="800" fill="#ffffff">{idx}</text>'
            )

    _, plan2d_dims = compute_dynamic_dims(plan)
    for x1, y1, x2, y2, lbl in plan2d_dims:
        mx, my = ox + (x1 + x2) / 2, oy + (y1 + y2) / 2
        vert = (x1 == x2)
        rot = f' transform="rotate(-90 {mx} {my})"' if vert else ""
        parts.append(
            f'<line x1="{ox+x1}" y1="{oy+y1}" x2="{ox+x2}" y2="{oy+y2}" stroke="#64748b" stroke-width="20"/>'
            f'<text x="{mx}" y="{my-60}" text-anchor="middle" font-size="175" font-weight="700" fill="#334155"{rot}>{lbl}</text>'
        )

    # Dynamic nighttime lighting map driven by actual room coordinates
    night_parts = [f'<rect x="{r["x"]}" y="{r["y"]}" width="{r["w"]}" height="{r["h"]}" fill="#1a1f28" stroke="#334155" stroke-width="30"/>' for r in plan["rooms"]]
    for r in plan["rooms"]:
        rcx, rcy = r["x"] + r["w"] / 2, r["y"] + r["h"] / 2
        rad = max(750, min(1750, int(max(r["w"], r["h"]) * 0.52)))
        nm = f"{r['id']} {r['name']}".lower()
        if any(k in nm for k in ("kitchen", "厨", "dining", "餐")):
            grad = "url(#glow3500)"
        elif any(k in nm for k in ("entry", "玄关", "dry", "干区", "balcony", "阳台")):
            grad = "url(#glow2700)"
        else:
            grad = "url(#glow3000)"
        night_parts.append(f'<circle cx="{rcx:.0f}" cy="{rcy:.0f}" r="{rad}" fill="{grad}"/>')
    for w in plan["walls"]:
        night_parts.append(f'<line x1="{w["x1"]}" y1="{w["y1"]}" x2="{w["x2"]}" y2="{w["y2"]}" stroke="#94a3b8" stroke-width="{w["thickness"]}"/>')

    status_badge = (
        '<span class="tag-pass">6/6 几何防撞体检全绿 PASS</span>'
        if audit["passed"]
        else f'<span class="tag-fail">检出 {audit["fail_count"]} 处高危碰撞 FAIL</span>'
    )

    if audit.get("issues"):
        lis = "".join(f'<li><b>#{i} {html.escape(it["title"])}</b>：{html.escape(it["detail"])}</li>' for i, it in enumerate(audit["issues"], 1))
        issue_list_html = f'<div class="alert-box"><h4>程序化体检拦截清单</h4><ul>{lis}</ul></div>'
    else:
        pass_lis = "".join(
            f'<li><b>{html.escape(c["name"].split("（")[0])}</b>：{html.escape(c["summary"])}</li>'
            for c in audit["checks"][:4]
        )
        issue_list_html = f'<div class="ok-box"><h4>空间尺寸与动线体检结论（实算直出）</h4><ul>{pass_lis}</ul></div>'

    site_checks = plan.get("site_checks") or [
        f"核实全屋 {sum(1 for w in plan['walls'] if w.get('structural'))} 段黑色承重剪力墙实际定位，水电开槽严禁横切钢筋。",
        "确认阳台及卫生间下水管与地漏位，提前预留洗烘套装冷热水及独立 16A 插座。",
        "卫生间外置干区/厨房台面提前确认墙排下水与镜柜/吊柜感应灯电源点位。",
        "按本页标注的毫米级家具外廓与过道净距锁死采购红线，收货前二次复核入户门宽。",
    ]
    site_lis = "".join(f"<li>{html.escape(s)}</li>" for s in site_checks)

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<title>{html.escape(plan['meta']['project_name'])} · 建筑彩平与灯光分层</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: "Microsoft YaHei", "PingFang SC", sans-serif; background: #f4f1ea; color: #1e293b; padding: 24px; }}
  .board {{ max-width: 1380px; margin: 0 auto; background: #fbfaf7; border: 1px solid #e5dfd3; border-radius: 18px; padding: 26px 32px; box-shadow: 0 18px 40px rgba(15,23,42,0.07); }}
  .top {{ display: flex; justify-content: space-between; align-items: flex-end; border-bottom: 1.5px solid #d6cfc2; padding-bottom: 14px; margin-bottom: 20px; }}
  .kicker {{ font-size: 12px; letter-spacing: 1.4px; color: #78716c; text-transform: uppercase; }}
  .top h1 {{ font-size: 27px; font-weight: 800; margin-top: 4px; }}
  .top .desc {{ font-size: 14px; color: #57534e; margin-top: 4px; }}
  .tag-pass {{ background: #dcfce7; color: #166534; border: 1px solid #86efac; padding: 7px 14px; border-radius: 999px; font-size: 13px; font-weight: 700; }}
  .tag-fail {{ background: #fee2e2; color: #991b1b; border: 1px solid #fca5a5; padding: 7px 14px; border-radius: 999px; font-size: 13px; font-weight: 700; }}
  .grid {{ display: grid; grid-template-columns: 1.32fr 1fr; gap: 26px; align-items: start; }}
  .panel-title {{ font-size: 14px; font-weight: 700; color: #44403c; margin-bottom: 10px; display: flex; justify-content: space-between; }}
  .map-wrap {{ background: #fff; border: 1px solid #e7e2d8; border-radius: 14px; padding: 14px; }}
  .night-row {{ display: grid; grid-template-columns: 1.15fr 1fr; gap: 16px; background: #fff; border: 1px solid #e7e2d8; border-radius: 14px; padding: 15px; margin-bottom: 14px; }}
  .lamp-item {{ margin-bottom: 10px; }}
  .lamp-item .t {{ font-size: 13px; font-weight: 700; color: #1e293b; display: flex; align-items: center; gap: 6px; }}
  .lamp-item .d {{ font-size: 12px; color: #64748b; margin-top: 2px; line-height: 1.48; }}
  .dot {{ width: 9px; height: 9px; border-radius: 50%; display: inline-block; }}
  .kpi3 {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-bottom: 14px; }}
  .kpi {{ background: #fff; border: 1px solid #e7e2d8; border-radius: 12px; padding: 11px 14px; }}
  .kpi .k {{ font-size: 12px; color: #78716c; }}
  .kpi .v {{ font-size: 20px; font-weight: 800; color: #0f172a; margin-top: 4px; }}
  .ok-box {{ background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 12px; padding: 13px 15px; margin-bottom: 12px; }}
  .alert-box {{ background: #fef2f2; border: 1px solid #fecaca; border-radius: 12px; padding: 13px 15px; margin-bottom: 12px; }}
  .ok-box h4, .alert-box h4, .chk-box h4 {{ font-size: 13.5px; margin-bottom: 7px; }}
  .ok-box ul, .alert-box ul, .chk-box ul {{ padding-left: 18px; font-size: 12px; line-height: 1.65; color: #334155; }}
  .chk-box {{ background: #fff; border: 1px solid #e7e2d8; border-radius: 12px; padding: 13px 15px; }}
</style>
</head>
<body>
<div class="board">
  <div class="top">
    <div>
      <div class="kicker">HOMEPLAN STUDIO · {gross:.0f}㎡ RESIDENTIAL STUDY</div>
      <h1>{html.escape(plan['meta']['project_name'])}</h1>
      <div class="desc">建筑面积约 {gross:.1f}㎡ · 套内约 {net:.1f}㎡ · 风格：{html.escape(plan['meta']['style_name'])} · 毫米级单一数据源直出</div>
    </div>
    <div>{status_badge}</div>
  </div>
  <div class="grid">
    <div>
      <div class="panel-title"><span>家具布局彩平与尺寸校验图</span><span style="color:#78716c;font-weight:500;">单位：mm（黑墙为承重墙）</span></div>
      <div class="map-wrap"><svg viewBox="0 0 {vb_w} {vb_h}" width="100%" style="display:block;">{''.join(parts)}</svg></div>
    </div>
    <div>
      <div class="panel-title"><span>开灯后的空间层次（3000K / 3500K / 2700K）</span><span style="color:#78716c;font-weight:500;">灯光氛围示意</span></div>
      <div class="night-row">
        <svg viewBox="-200 -200 {W+400} {H+400}" width="100%" style="background:#11161f;border-radius:10px;">
          <defs>
            <radialGradient id="glow3000"><stop offset="0%" stop-color="#fde68a" stop-opacity="0.72"/><stop offset="100%" stop-color="#fde68a" stop-opacity="0"/></radialGradient>
            <radialGradient id="glow3500"><stop offset="0%" stop-color="#fffbeb" stop-opacity="0.78"/><stop offset="100%" stop-color="#fef3c7" stop-opacity="0"/></radialGradient>
            <radialGradient id="glow2700"><stop offset="0%" stop-color="#f59e0b" stop-opacity="0.62"/><stop offset="100%" stop-color="#f59e0b" stop-opacity="0"/></radialGradient>
          </defs>
          {''.join(night_parts)}
        </svg>
        <div>
          <div class="lamp-item"><div class="t"><i class="dot" style="background:#f59e0b"></i>环境光 3000K</div><div class="d">客厅、主卧与书房采用暖白洗墙灯带与防眩射灯，柔和显层次不刺眼。</div></div>
          <div class="lamp-item"><div class="t"><i class="dot" style="background:#fde047"></i>任务光 3500K</div><div class="d">厨房切菜区、餐桌吊灯与书桌重点补光，显色指数 Ra≥95。</div></div>
          <div class="lamp-item"><div class="t"><i class="dot" style="background:#d97706"></i>低位光 2700K</div><div class="d">干区镜柜底、玄关悬浮鞋柜底与阳台留人来即亮感应低位灯。</div></div>
        </div>
      </div>
      <div class="kpi3">
        <div class="kpi"><div class="k">基础硬装参考</div><div class="v">¥{budget['hard_total']:,.0f}</div></div>
        <div class="kpi"><div class="k">全屋定制参考</div><div class="v">¥{budget['custom_total']:,.0f}</div></div>
        <div class="kpi"><div class="k">成品家具家电</div><div class="v">¥{budget['furniture_total']:,.0f}</div></div>
      </div>
      {issue_list_html}
      <div class="chk-box"><h4>开工前现场先确认这 4 件事</h4><ul>{site_lis}</ul></div>
    </div>
  </div>
</div>
</body>
</html>"""


def write_budget_csv(plan: Dict[str, Any], out_path: Path) -> Dict[str, Any]:
    b = compute_budget(plan)
    gross = plan["meta"]["gross_area_sqm"]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["预算层级", "所属空间", "项目名称", "规格与参考口径", "小计(元)", "占总预算"])
        for r in b["rows"]:
            pct = f"{r['amount'] / b['grand_total'] * 100:.1f}%" if b["grand_total"] else "0%"
            w.writerow([r["layer"], r["room"], r["name"], r["spec"], f"{r['amount']:.2f}", pct])
        w.writerow(["小计", "全屋", "第一层：基础硬装合计", b["wall_material"] + " / " + b["floor_material"], f"{b['hard_total']:.2f}", f"{b['hard_total']/b['grand_total']*100:.1f}%"])
        w.writerow(["小计", "全屋", "第二层：全屋定制柜合计", "全屋固定通顶柜体合计", f"{b['custom_total']:.2f}", f"{b['custom_total']/b['grand_total']*100:.1f}%"])
        w.writerow(["小计", "全屋", "第三层：成品家具与大家电合计", "主推品质档（可在3D模拟器内逐件切换三档）", f"{b['furniture_total']:.2f}", f"{b['furniture_total']/b['grand_total']*100:.1f}%"])
        w.writerow(["总计", f"{gross:.0f}㎡全屋", "硬装+定制+家具家电总预算参考", "不含软装窗帘摆件与不可预见增项（建议留10%备用金）", f"{b['grand_total']:.2f}", "100.0%"])
    return b


def build_3d_html(
    plan: Dict[str, Any],
    audit: Dict[str, Any],
    out_path: Path,
    flawed_plan: Optional[Dict[str, Any]] = None,
    flawed_audit: Optional[Dict[str, Any]] = None,
) -> Path:
    tpl = (ASSETS_DIR / "template_3d.html").read_text(encoding="utf-8")
    three_js = (ASSETS_DIR / "three.min.js").read_text(encoding="utf-8")
    payload = {
        "fixed": plan,
        "fixedAudit": audit,
        "flawed": flawed_plan,
        "flawedAudit": flawed_audit,
        "renders": [],
    }
    html_out = tpl.replace("/*__THREE_JS__*/", three_js)
    html_out = html_out.replace("/*__HOMEPLAN_DATA__*/", json.dumps(payload, ensure_ascii=False))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html_out, encoding="utf-8")
    return out_path


def _seg_intersect_pt(
    ax: float, ay: float, bx: float, by: float,
    cx: float, cy: float, dx: float, dy: float,
) -> Optional[Tuple[float, float]]:
    r_x, r_y = bx - ax, by - ay
    s_x, s_y = dx - cx, dy - cy
    denom = r_x * s_y - r_y * s_x
    if abs(denom) < 1e-6:
        return None
    t = ((cx - ax) * s_y - (cy - ay) * s_x) / denom
    u = ((cx - ax) * r_y - (cy - ay) * r_x) / denom
    if 0.02 < t < 0.98 and -0.01 <= u <= 1.01:
        return (ax + t * r_x, ay + t * r_y)
    return None


def _pt_near_open_passage(ix: float, iy: float, doors: List[Dict[str, Any]]) -> bool:
    for d in doors:
        if d.get("type") != "sliding":
            continue
        x1, y1, x2, y2 = d["x1"], d["y1"], d["x2"], d["y2"]
        dx, dy = x2 - x1, y2 - y1
        l2 = dx * dx + dy * dy
        if l2 < 1e-6:
            continue
        t = max(0.0, min(1.0, ((ix - x1) * dx + (iy - y1) * dy) / l2))
        px, py = x1 + t * dx, y1 + t * dy
        if math.hypot(ix - px, iy - py) <= 240:
            return True
    return False


def _ray_blocked(plan: Dict[str, Any], px: float, pz: float, cx: float, cz: float) -> bool:
    doors = plan.get("doors", [])
    for w in plan.get("walls", []):
        pt = _seg_intersect_pt(px, pz, cx, cz, w["x1"], w["y1"], w["x2"], w["y2"])
        if pt is not None and not _pt_near_open_passage(pt[0], pt[1], doors):
            return True
    return False


def _describe_cam_sides(plan: Dict[str, Any], cam: Dict[str, Any]) -> Tuple[List[str], List[str], List[str]]:
    """Use 3D right-vector projection + 2D wall occlusion to list visible furniture left / center / right."""
    px, pz = cam["pos"][0], cam["pos"][2]
    tx, tz = cam["target"][0], cam["target"][2]
    fx, fz = tx - px, tz - pz
    flen = math.hypot(fx, fz) or 1.0
    fx, fz = fx / flen, fz / flen
    # In Three.js (+X east, +Y up, +Z south): forward=(fx,0,fz), up=(0,1,0) -> right = forward × up = (-fz, 0, fx)
    rx, rz = -fz, fx
    left, center, right = [], [], []
    for f in plan.get("furniture", []):
        cx, cz = f["x"] + f["w"] / 2, f["y"] + f["d"] / 2
        vx, vz = cx - px, cz - pz
        fwd = vx * fx + vz * fz
        lat = vx * rx + vz * rz
        if fwd < 300 or fwd > 6200:
            continue
        ratio = lat / max(fwd, 1.0)
        if abs(ratio) > 1.05:
            continue
        if _ray_blocked(plan, px, pz, cx, cz):
            continue
        nm = f["name"].split("（")[0]
        if ratio < -0.18:
            left.append((fwd, nm))
        elif ratio > 0.18:
            right.append((fwd, nm))
        else:
            center.append((fwd, nm))
    left.sort()
    center.sort()
    right.sort()
    return [x[1] for x in left[:4]], [x[1] for x in center[:3]], [x[1] for x in right[:4]]


def write_prompts_md(plan: Dict[str, Any], out_path: Path) -> None:
    cams = plan.get("cameras", [])
    gross = plan["meta"]["gross_area_sqm"]
    style = plan["meta"]["style_name"]
    wname = plan["materials"]["walls"][0]["name"].split("（")[0]
    fname = plan["materials"]["floors"][0]["name"]

    c1_l, c1_c, c1_r = _describe_cam_sides(plan, cams[0])
    c2_l, c2_c, c2_r = _describe_cam_sides(plan, cams[1])
    c3_l, c3_c, c3_r = _describe_cam_sides(plan, cams[2])

    def fmt_side(l, c, r):
        bits = []
        if l:
            bits.append("画面左侧可见" + "、".join(l))
        if c:
            bits.append("中央为" + "、".join(c))
        if r:
            bits.append("右侧为" + "、".join(r))
        return "，".join(bits) if bits else "全部家具按白模原位自然呈现"

    content = f"""# {gross:.0f}㎡ 户型 3 机位一致 AI 写实摄影提示词

> 核心公式：**机位一先用单张白模定死全屋软装基调，机位二与机位三严格采用「构图、机位与墙体家具位置完全听图 1（Three.js 机位白模），家具款式、色调与材质细节完全听图 2（机位一写实主图）」双图锚定法。**

## 机位一｜{cams[0]['name']}（先出这张，定全屋软装标准）

**输入图**：图 1 = `{cams[0]['id']}_3d.png`（Three.js 机位一干净白模，16:9）

```text
将这张 Three.js 3D 样板间白模截图渲染为真实的室内建筑摄影实景图，严格保留原图的 16:9 构图、相机机位、视平线高度、透视比例与画面边界。所有墙体、门洞、窗框竖梃、通道宽度以及家具的位置与朝向完全以原图为准，严禁私自改墙或新增不存在的窗洞。{fmt_side(c1_l, c1_c, c1_r)}。全屋风格为{style}：{wname}哑光乳胶漆墙面、{fname}、隐形 3000K 暖白双眼皮吊顶灯带与柔和自然午后日光斜射入室，细腻棉麻布艺织纹与真实原木纹理，建筑摄影竖线笔直，干净无文字、无角标水印。
```

## 机位二｜{cams[1]['name']}（双图一致性渲染）

**输入图**：图 1 = `{cams[1]['id']}_3d.png`（Three.js 机位二白模），图 2 = `cam1_real.png`（机位一写实成品主图）

```text
将图 1 渲染为与图 2 同一套 {gross:.0f}㎡ 住宅、同一天拍摄的真实室内建筑摄影。严格遵循「构图、机位、窗洞与家具位置完全听图 1，家具款式、木色与材质光线完全听图 2」：{fmt_side(c2_l, c2_c, c2_r)}，凡图 2 出现过的同款沙发、茶几、电视柜、地板与墙面必须保持完全一致，仅按图 1 反视角自然呈现背面或侧面，严禁换款或乱加窗。延用图 2 的{wname}哑光墙面、{fname}与 3000K/3500K 自然暖光层次，竖线笔直，写实摄影质感，干净无任何文字与角标水印。
```

## 机位三｜{cams[2]['name']}（双图一致性渲染）

**输入图**：图 1 = `{cams[2]['id']}_3d.png`（Three.js 机位三白模），图 2 = `cam1_real.png`（机位一写实成品主图）

```text
将图 1 渲染为与图 2 同一套 {gross:.0f}㎡ 住宅、同一设计师打造的真实主卧室内建筑摄影。严格以图 1 的相机机位、墙体边界、采光窗洞与家具位置为准（{fmt_side(c3_l, c3_c, c3_r)}），严禁移动床位、缩小衣柜前过道或改变窗洞尺寸。墙面{wname}哑光乳胶漆、{fname}与{style}气质完全延续图 2；床上铺设米白与燕麦色水洗棉床品，窗洞配透光白纱帘，自然柔光斜洒木地板，床头配 2700K 暖色氛围台灯，竖线笔直、真实细腻，干净无任何水印或文字。
```
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(content, encoding="utf-8")


def find_chrome() -> Optional[str]:
    env = os.environ.get("HOMEPLAN_CHROME") or os.environ.get("CHROME_PATH")
    if env and Path(env).is_file():
        return env
    cands: List[Path] = []
    if sys.platform == "win32":
        pf = os.environ.get("PROGRAMFILES", r"C:\Program Files")
        pf86 = os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")
        local = os.environ.get("LOCALAPPDATA", "")
        cands = [
            Path(pf) / "Google/Chrome/Application/chrome.exe",
            Path(pf86) / "Google/Chrome/Application/chrome.exe",
            Path(local) / "Google/Chrome/Application/chrome.exe",
            Path(pf86) / "Microsoft/Edge/Application/msedge.exe",
            Path(pf) / "Microsoft/Edge/Application/msedge.exe",
        ]
    elif sys.platform == "darwin":
        cands = [
            Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
            Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
        ]
    else:
        for nm in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge"):
            w = shutil.which(nm)
            if w:
                cands.append(Path(w))
    for c in cands:
        if c and c.is_file():
            return str(c)
    return None


def capture_html_views(sim_html: Path, out_dir: Path, ui_previews: bool = False) -> Dict[str, Any]:
    chrome = find_chrome()
    if not chrome:
        raise RuntimeError("未在本机找到 Chrome 或 Edge，请安装浏览器或在模拟器内点击「📷 导出当前机位干净白模 PNG」。")
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs = [
        ("ver=fixed&capture=cam1", out_dir / "cam1_3d.png", 1280, 720, 3200),
        ("ver=fixed&capture=cam2", out_dir / "cam2_3d.png", 1280, 720, 3200),
        ("ver=fixed&capture=cam3", out_dir / "cam3_3d.png", 1280, 720, 3200),
    ]
    if ui_previews:
        jobs += [
            ("ver=fixed", out_dir / "preview_3d_fixed.png", 1440, 860, 3200),
            ("ver=fixed&view=grid", out_dir / "preview_3d_grid500.png", 1440, 860, 3200),
            ("ver=flawed&audit=1", out_dir / "preview_3d_flawed.png", 1440, 860, 3200),
        ]
    written = []
    base_uri = sim_html.resolve().as_uri()
    for hsh, out_png, w, h, budget_ms in jobs:
        cmd = [
            chrome, "--headless=new", "--disable-gpu-sandbox", "--enable-webgl", "--ignore-gpu-blocklist",
            f"--window-size={w},{h}", "--force-device-scale-factor=1",
            f"--virtual-time-budget={budget_ms}", "--hide-scrollbars",
            f"--screenshot={str(out_png.resolve())}",
            f"{base_uri}#{hsh}",
        ]
        subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
        if not out_png.is_file() or out_png.stat().st_size < 4000:
            raise RuntimeError(f"无头浏览器抓拍失败：{out_png.name}")
        written.append({"file": str(out_png), "bytes": out_png.stat().st_size})
    return {"chrome": chrome, "captured": written}


def img_to_data_uri(path: Path, match_size: Optional[Tuple[int, int]] = None, jpeg_quality: int = 90) -> str:
    """Encode image to data URI; when match_size is given and Pillow is available, center-crop to exact aspect ratio & resize."""
    if match_size is not None:
        try:
            import io
            from PIL import Image
            tw, th = match_size
            im = Image.open(path).convert("RGB")
            src_ratio = im.width / max(im.height, 1)
            dst_ratio = tw / max(th, 1)
            if abs(src_ratio - dst_ratio) > 0.02:
                if src_ratio < dst_ratio:
                    nh = int(round(im.width / dst_ratio))
                    top = max(0, (im.height - nh) // 2)
                    im = im.crop((0, top, im.width, min(im.height, top + nh)))
                else:
                    nw = int(round(im.height * dst_ratio))
                    left = max(0, (im.width - nw) // 2)
                    im = im.crop((left, 0, min(im.width, left + nw), im.height))
            if im.size != (tw, th):
                im = im.resize((tw, th), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=jpeg_quality, optimize=True)
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return f"data:image/jpeg;base64,{b64}"
        except Exception:
            pass
    ext = path.suffix.lower().lstrip(".")
    mime = "image/jpeg" if ext in ("jpg", "jpeg") else "image/png"
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _probe_img_size(path: Path) -> Optional[Tuple[int, int]]:
    try:
        from PIL import Image
        with Image.open(path) as im:
            return im.size
    except Exception:
        return None


def _split_pair(spec: str) -> Tuple[Path, Path]:
    for sep in ("|", "::"):
        if sep in spec:
            a, b = spec.split(sep, 1)
            return Path(a.strip()), Path(b.strip())
    raise ValueError(f"请使用 '|' 分隔 3D 白模与写实图路径，例如 cam1_3d.png|cam1_real.png，收到：{spec}")


def embed_renders_into_html(sim_html: Path, cam_pairs: List[Tuple[str, str, Path, Path]], out_html: Path) -> None:
    text = sim_html.read_text(encoding="utf-8")
    renders = []
    for cid, cname, p3d, preal in cam_pairs:
        sz = _probe_img_size(p3d)
        renders.append({
            "id": cid,
            "name": cname,
            "before": img_to_data_uri(p3d),
            "after": img_to_data_uri(preal, match_size=sz, jpeg_quality=90),
        })
    marker = '"renders": []'
    replacement = '"renders": ' + json.dumps(renders, ensure_ascii=False)
    if marker not in text:
        raise RuntimeError("未在模拟器 HTML 中找到 renders 注入标记，请确认由 build3d 生成")
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(text.replace(marker, replacement, 1), encoding="utf-8")


def inspect_floorplan_image(img_path: Path) -> Dict[str, Any]:
    """Extract Chinese room labels, mm dimensions, ASCII structural map, and wall/window/door coordinates from a floorplan image."""
    img_path = img_path.resolve()
    if not img_path.is_file():
        raise FileNotFoundError(f"找不到户型图文件：{img_path}")

    work_img = img_path
    tmp_up = None
    scale = 1.0
    width, height = 0, 0
    wall_bbox = None
    ascii_map: List[str] = []
    windows_det: List[Dict[str, Any]] = []
    doors_det: List[Dict[str, Any]] = []
    struct_walls_det: List[Dict[str, Any]] = []

    try:
        from PIL import Image
        im = Image.open(img_path).convert("RGB")
        width, height = im.size
        if width < 2000:
            scale = 2.0
            tmp_up = img_path.parent / "_tmp_homeplan_ocr_2x.png"
            im.resize((int(width * scale), int(height * scale)), Image.Resampling.LANCZOS).save(tmp_up)
            work_img = tmp_up

        px = im.load()

        def classify(r: int, g: int, b: int) -> str:
            # Blue window line (#0284c7)
            if b > 155 and r < 55 and g > 85:
                return "W"
            # Teal sliding door (#0f766e)
            if g > 95 and b > 90 and r < 45 and abs(g - b) < 35:
                return "S"
            # Cyan door swing tint/dashed box (#0ea5e9 or light cyan fill)
            if b > 215 and g > 205 and r < 235 and (b - r) > 12:
                return "D"
            if b > 195 and g > 140 and r < 70:
                return "D"
            # Thick black structural shear wall (#0f172a)
            if r < 38 and g < 46 and b < 62:
                return "#"
            # Gray non-structural partition wall (#64748b)
            if 78 <= r <= 125 and 95 <= g <= 140 and 115 <= b <= 165 and abs(b - r) < 48:
                return "="
            return "."

        # 1. Locate exact floorplan outer wall frame via dense dark/blue horizontal & vertical spans (ignores header/dim text)
        y_top_lim, y_bot_lim = int(height * 0.18), int(height * 0.89)
        x_l_lim, x_r_lim = int(width * 0.08), int(width * 0.92)
        row_cnt = {}
        col_cnt = {}
        for y in range(y_top_lim, y_bot_lim):
            rc = 0
            for x in range(x_l_lim, x_r_lim, 2):
                c = classify(*px[x, y])
                if c in ("#", "W"):
                    rc += 2
            row_cnt[y] = rc
        for x in range(x_l_lim, x_r_lim):
            cc = 0
            for y in range(y_top_lim, y_bot_lim, 2):
                c = classify(*px[x, y])
                if c in ("#", "W"):
                    cc += 2
            col_cnt[x] = cc

        dense_ys = [y for y, c in row_cnt.items() if c >= width * 0.28]
        dense_xs = [x for x, c in col_cnt.items() if c >= height * 0.28]
        if dense_xs and dense_ys:
            bx1, bx2 = min(dense_xs), max(dense_xs)
            by1, by2 = min(dense_ys), max(dense_ys)
            wall_bbox = [bx1, by1, bx2, by2]
            bw, bh = max(1, bx2 - bx1), max(1, by2 - by1)

            # 2. Build crisp 48x34 ASCII structural map for instant LLM spatial vision
            GW, GH = 48, 34
            prio = {"#": 5, "W": 4, "S": 3, "=": 2, "D": 1, ".": 0}
            for gy in range(GH):
                row_ch = []
                y0 = by1 + int(gy * bh / GH)
                y1 = by1 + int((gy + 1) * bh / GH) + 1
                for gx in range(GW):
                    x0 = bx1 + int(gx * bw / GW)
                    x1 = bx1 + int((gx + 1) * bw / GW) + 1
                    best = "."
                    for yy in range(max(0, y0), min(height, y1), 2):
                        for xx in range(max(0, x0), min(width, x1), 2):
                            c = classify(*px[xx, yy])
                            if prio[c] > prio[best]:
                                best = c
                    row_ch.append(best)
                ascii_map.append(f"{gy/GH:0.2f}|{''.join(row_ch)}")

            # 3. Extract exterior window segments along all 4 outer edges
            def scan_edge_runs(is_horiz: bool, fixed_coord: int, target_cls: str) -> List[Tuple[float, float]]:
                hits = []
                span = bw if is_horiz else bh
                for d in range(span):
                    found = False
                    for off in range(-9, 10, 3):
                        xx = (bx1 + d) if is_horiz else (fixed_coord + off)
                        yy = (fixed_coord + off) if is_horiz else (by1 + d)
                        if 0 <= xx < width and 0 <= yy < height and classify(*px[xx, yy]) == target_cls:
                            found = True
                            break
                    if found:
                        hits.append(d / span)
                if len(hits) < 6:
                    return []
                segs = [[hits[0], hits[0]]]
                for v in hits[1:]:
                    if v - segs[-1][1] < 0.035:
                        segs[-1][1] = v
                    else:
                        segs.append([v, v])
                return [(round(a, 3), round(b, 3)) for a, b in segs if (b - a) > 0.045]

            for edge_name, is_h, fc in [("north", True, by1), ("south", True, by2), ("west", False, bx1), ("east", False, bx2)]:
                for a, b in scan_edge_runs(is_h, fc, "W"):
                    windows_det.append({"edge": edge_name, "from_ratio": a, "to_ratio": b})
                for a, b in scan_edge_runs(is_h, fc, "#"):
                    struct_walls_det.append({"edge": edge_name, "from_ratio": a, "to_ratio": b})

            # 4. Detect cyan door swing regions (connected coarse grid cells marked D or S)
            d_pts = []
            for gy in range(GH):
                for gx in range(GW):
                    ch = ascii_map[gy].split("|", 1)[1][gx]
                    if ch in ("D", "S"):
                        d_pts.append((gx, gy, ch))
            visited = set()
            for gx, gy, ch in d_pts:
                if (gx, gy) in visited:
                    continue
                stack = [(gx, gy)]
                comp = []
                while stack:
                    cx, cy = stack.pop()
                    if (cx, cy) in visited:
                        continue
                    visited.add((cx, cy))
                    comp.append((cx, cy))
                    for nx, ny, nch in d_pts:
                        if (nx, ny) not in visited and nch == ch and abs(nx - cx) <= 1 and abs(ny - cy) <= 1:
                            stack.append((nx, ny))
                if len(comp) >= 2:
                    xs = [p[0] for p in comp]
                    ys = [p[1] for p in comp]
                    doors_det.append({
                        "kind": "sliding" if ch == "S" else "swing_box",
                        "rel_box": [round(min(xs) / GW, 3), round(min(ys) / GH, 3), round((max(xs) - min(xs) + 1) / GW, 3), round((max(ys) - min(ys) + 1) / GH, 3)],
                    })
    except Exception:
        pass

    ocr_data = {"engine": "none", "lines": []}
    try:
        ps1 = SKILL_ROOT / "scripts" / "win_ocr.ps1"
        if sys.platform == "win32" and ps1.is_file():
            res = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1), "-ImagePath", str(work_img)],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=35
            )
            txt = res.stdout.strip()
            jstart = txt.find("{")
            if jstart >= 0:
                ocr_data = json.loads(txt[jstart:])
        elif shutil.which("tesseract"):
            res = subprocess.run(
                ["tesseract", str(work_img), "stdout", "-l", "chi_sim+eng", "tsv"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=35
            )
            lines_t = []
            for row in res.stdout.splitlines()[1:]:
                cols = row.split("\t")
                if len(cols) >= 12 and cols[11].strip():
                    x, y, w, h = int(cols[6]), int(cols[7]), int(cols[8]), int(cols[9])
                    lines_t.append({"text": cols[11].strip(), "x": x + w // 2, "y": y + h // 2, "box": [x, y, w, h]})
            ocr_data = {"engine": "tesseract", "lines": lines_t}
    finally:
        if tmp_up and tmp_up.exists():
            tmp_up.unlink(missing_ok=True)

    items = []
    for ln in ocr_data.get("lines", []):
        cx = round(ln["x"] / scale)
        cy = round(ln["y"] / scale)
        txt = ln["text"].replace(" ", "")
        rec: Dict[str, Any] = {"text": txt, "px": [cx, cy]}
        if wall_bbox:
            bx1, by1, bx2, by2 = wall_bbox
            rx = (cx - bx1) / max(1, bx2 - bx1)
            ry = (cy - by1) / max(1, by2 - by1)
            rec["rel_xy"] = [round(rx, 3), round(ry, 3)]
            rec["inside_plan"] = (-0.02 <= rx <= 1.02 and -0.02 <= ry <= 1.02)
        items.append(rec)

    items.sort(key=lambda r: (r["px"][1] // 35, r["px"][0]))
    return {
        "image": str(img_path),
        "size_px": [width, height],
        "ocr_engine": ocr_data.get("engine"),
        "floorplan_outer_bbox_px": wall_bbox,
        "ascii_legend": "#=黑色承重剪力墙, ==灰色非承重隔墙, W=蓝色采光窗, S=绿色推拉门, D=室内门90度弧线区, .=室内地面",
        "ascii_map": ascii_map,
        "detected_exterior_windows": windows_det,
        "detected_exterior_structural_walls": struct_walls_det,
        "detected_doors": doors_det,
        "text_items": items,
        "hint": "直接依据 ascii_map、detected_exterior_windows、detected_doors 与 text_items 换算毫米坐标，严禁再额外编写 PIL 像素扫描脚本！",
    }


def package_skill(zip_out: Path) -> Dict[str, Any]:
    zip_out.parent.mkdir(parents=True, exist_ok=True)
    files = []
    skip_top = {"docs", ".git", ".github", "__pycache__"}
    skip_names = {"README.md", "README.en.md", ".DS_Store"}
    with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(SKILL_ROOT.rglob("*")):
            if p.is_dir() or "__pycache__" in p.parts or p.suffix == ".pyc":
                continue
            rel = p.relative_to(SKILL_ROOT)
            if rel.parts[0] in skip_top or rel.name in skip_names:
                continue
            arc = Path("homeplan-studio") / rel
            zf.write(p, arc.as_posix())
            files.append(arc.as_posix())
    return {"zip": str(zip_out), "file_count": len(files), "bytes": zip_out.stat().st_size, "files": files}


def main() -> int:
    ap = argparse.ArgumentParser(description="HomePlan Studio v1.3.0 Universal CLI")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor", help="Environment self-check")

    p_chk = sub.add_parser("check", help="Run 6-point architectural collision & clearance audit")
    p_chk.add_argument("plan", type=Path)
    p_chk.add_argument("--out", type=Path, default=None)

    p_raw = sub.add_parser("raw-floorplan", help="Render CAD-style raw floorplan HTML")
    p_raw.add_argument("plan", type=Path)
    p_raw.add_argument("--out", type=Path, required=True)

    p_2d = sub.add_parser("plan2d", help="Render 2D colored floorplan + lighting sheet")
    p_2d.add_argument("plan", type=Path)
    p_2d.add_argument("--audit", type=Path, default=None)
    p_2d.add_argument("--out", type=Path, required=True)

    p_b = sub.add_parser("budget", help="Export 3-tier renovation budget CSV")
    p_b.add_argument("plan", type=Path)
    p_b.add_argument("--out", type=Path, required=True)

    p_3d = sub.add_parser("build3d", help="Generate single-file offline 3D simulator HTML")
    p_3d.add_argument("plan", type=Path)
    p_3d.add_argument("--audit", type=Path, default=None)
    p_3d.add_argument("--flawed", type=Path, default=None)
    p_3d.add_argument("--flawed-audit", type=Path, default=None)
    p_3d.add_argument("--out", type=Path, required=True)

    p_pr = sub.add_parser("prompts", help="Export 3-camera consistent photorealistic prompts")
    p_pr.add_argument("plan", type=Path)
    p_pr.add_argument("--out", type=Path, required=True)

    p_cap = sub.add_parser("capture", help="Capture 3 clean 16:9 3D camera white-model PNGs via installed Chrome/Edge")
    p_cap.add_argument("sim_html", type=Path)
    p_cap.add_argument("--out-dir", type=Path, required=True)
    p_cap.add_argument("--ui-previews", action="store_true", help="Also capture bird-eye, 500mm grid & flawed UI previews")

    p_em = sub.add_parser("embed-renders", help="Embed 3D vs photorealistic pairs into simulator HTML")
    p_em.add_argument("sim_html", type=Path)
    p_em.add_argument("--cam1", required=True, help="3d_path|real_path")
    p_em.add_argument("--cam2", required=True, help="3d_path|real_path")
    p_em.add_argument("--cam3", required=True, help="3d_path|real_path")
    p_em.add_argument("--out", type=Path, required=True)

    p_ins = sub.add_parser("inspect-image", help="Zero-dep OCR + outer wall/window layout scan on floorplan PNG/JPG")
    p_ins.add_argument("image", type=Path)
    p_ins.add_argument("--out", type=Path, default=None)

    p_all = sub.add_parser("build-all", help="One-command build: verify v2 PASS + plan2d + budget + build3d + prompts + capture plates")
    p_all.add_argument("plan", type=Path)
    p_all.add_argument("--flawed", type=Path, default=None)
    p_all.add_argument("--out-dir", type=Path, required=True)
    p_all.add_argument("--plates-dir", type=Path, default=None)

    p_pkg = sub.add_parser("package", help="Build distributable skill ZIP")
    p_pkg.add_argument("--out", type=Path, required=True)

    args = ap.parse_args()

    if args.cmd == "doctor":
        three_ok = (ASSETS_DIR / "three.min.js").is_file()
        tpl_ok = (ASSETS_DIR / "template_3d.html").is_file()
        chrome = find_chrome()
        ok = sys.version_info >= (3, 9) and three_ok and tpl_ok
        print(json.dumps({
            "ok": ok, "version": "1.3.0",
            "python": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "three_js_ready": three_ok, "template_3d_ready": tpl_ok,
            "headless_browser": chrome or "not_found", "zero_external_deps": True,
        }, ensure_ascii=False, indent=2))
        return 0 if ok else 1

    if args.cmd == "check":
        plan = load_plan(args.plan)
        rep = run_audit(plan)
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"=== HomePlan Studio 空间体检 [{rep['version']}] ===")
        for c in rep["checks"]:
            print(f"[{c['status']}] {c['name']} -> {c['summary']}")
        fc = rep["fail_count"]
        verdict = "ALL PASS (可出图建模)" if rep["passed"] else f"BLOCKED ({fc} 项不合格，请先修正布局)"
        print(f"结论: {verdict}")
        return 0 if rep["passed"] else 2

    if args.cmd == "raw-floorplan":
        plan = load_plan(args.plan)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(render_raw_floorplan_html(plan), encoding="utf-8")
        print(f"Wrote raw floorplan HTML -> {args.out}")
        return 0

    if args.cmd == "plan2d":
        plan = load_plan(args.plan)
        audit = json.loads(args.audit.read_text(encoding="utf-8")) if args.audit else run_audit(plan)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(render_plan2d_html(plan, audit), encoding="utf-8")
        print(f"Wrote 2D plan & lighting HTML -> {args.out}")
        return 0

    if args.cmd == "budget":
        plan = load_plan(args.plan)
        b = write_budget_csv(plan, args.out)
        print(json.dumps({
            "csv": str(args.out), "hard_total": b["hard_total"],
            "custom_total": b["custom_total"], "furniture_total": b["furniture_total"],
            "grand_total": b["grand_total"],
        }, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "build3d":
        plan = load_plan(args.plan)
        audit = json.loads(args.audit.read_text(encoding="utf-8")) if args.audit else run_audit(plan)
        flawed = load_plan(args.flawed) if args.flawed else None
        flawed_audit = json.loads(args.flawed_audit.read_text(encoding="utf-8")) if args.flawed_audit else (run_audit(flawed) if flawed else None)
        out = build_3d_html(plan, audit, args.out, flawed, flawed_audit)
        print(f"Built offline 3D simulator ({out.stat().st_size / 1024:.1f} KB) -> {out}")
        return 0

    if args.cmd == "prompts":
        plan = load_plan(args.plan)
        write_prompts_md(plan, args.out)
        print(f"Wrote 3-camera photoreal prompts -> {args.out}")
        return 0

    if args.cmd == "capture":
        res = capture_html_views(args.sim_html, args.out_dir, ui_previews=args.ui_previews)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "embed-renders":
        pairs = []
        labels = [("cam1", "机位一 · 客餐厅全景", args.cam1), ("cam2", "机位二 · 阳台回望客餐厅", args.cam2), ("cam3", "机位三 · 主卧暖光全景", args.cam3)]
        for cid, cname, spec in labels:
            p3d, preal = _split_pair(spec)
            pairs.append((cid, cname, p3d, preal))
        embed_renders_into_html(args.sim_html, pairs, args.out)
        print(f"Embedded 3 curtain pairs ({args.out.stat().st_size / 1024:.1f} KB) -> {args.out}")
        return 0

    if args.cmd == "inspect-image":
        info = inspect_floorplan_image(args.image)
        out_txt = json.dumps(info, ensure_ascii=False, indent=2)
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(out_txt, encoding="utf-8")
        print(out_txt)
        return 0

    if args.cmd == "build-all":
        out_dir: Path = args.out_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        plan_v2 = load_plan(args.plan)
        audit_v2 = run_audit(plan_v2)
        (out_dir / "audit_v2.json").write_text(json.dumps(audit_v2, ensure_ascii=False, indent=2), encoding="utf-8")
        if not audit_v2["passed"]:
            print(f"[BLOCKED] 定稿方案仍有 {audit_v2['fail_count']} 项碰撞未修复，中止批量生成：")
            for iss in audit_v2["issues"]:
                print(f"  - {iss['title']}: {iss['detail']}")
            return 2

        plan_v1 = load_plan(args.flawed) if args.flawed else None
        audit_v1 = run_audit(plan_v1) if plan_v1 else None
        created: Dict[str, Any] = {}
        if plan_v1 and audit_v1:
            (out_dir / "audit_v1.json").write_text(json.dumps(audit_v1, ensure_ascii=False, indent=2), encoding="utf-8")
            p2d_v1 = out_dir / "01_初版碰撞彩平.html"
            p2d_v1.write_text(render_plan2d_html(plan_v1, audit_v1), encoding="utf-8")
            created["plan2d_v1"] = str(p2d_v1)

        p2d_v2 = out_dir / "02_体检全绿彩平与灯光方案.html"
        p2d_v2.write_text(render_plan2d_html(plan_v2, audit_v2), encoding="utf-8")
        created["plan2d_v2"] = str(p2d_v2)

        csv_p = out_dir / "03_三层装修预算明细.csv"
        b = write_budget_csv(plan_v2, csv_p)
        created["budget_csv"] = str(csv_p)

        sim_p = out_dir / "04_3D装修样板间模拟器.html"
        build_3d_html(plan_v2, audit_v2, sim_p, plan_v1, audit_v1)
        created["sim_3d_html"] = str(sim_p)

        pr_p = out_dir / "05_写实摄影三机位提示词.md"
        write_prompts_md(plan_v2, pr_p)
        created["prompts_md"] = str(pr_p)

        if args.plates_dir:
            cap = capture_html_views(sim_p, args.plates_dir, ui_previews=True)
            created["captured_plates"] = cap["captured"]

        summary = {
            "status": "ALL_PASS_BUILT",
            "v1_fail_count": audit_v1["fail_count"] if audit_v1 else None,
            "v2_pass_count": audit_v2["pass_count"],
            "budget": {
                "hard_total": b["hard_total"],
                "custom_total": b["custom_total"],
                "furniture_total": b["furniture_total"],
                "grand_total": b["grand_total"],
            },
            "files": created,
        }
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "package":
        res = package_skill(args.out)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
