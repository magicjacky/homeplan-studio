---
name: homeplan-studio
display_name: "户型图3D装修设计工作台"
display_name_en: "HomePlan Studio — 3D Floorplan & Renovation Workbench"
version: "1.2.1"
license: MIT
author: "丰泽AI"
category: productivity
visibility: "public"
homepage: https://github.com/magicjacky/homeplan-studio
description: "户型图3D装修设计工作台（HomePlan Studio v1.2，纯 Python 标准库零外部依赖 + 系统原生 OCR 读图 + 离线 Three.js 引擎）。上传任意带尺寸户型图，1 条命令提取房间名、毫米尺寸与窗洞位置；按毫米级单一数据源建模并运行 6 项硬核几何防撞体检（门扇 90° 扫描弧撞柜、客厅净宽深度公式、餐厅拉椅占过道、衣柜平开门净距、家具零重叠、承重墙锁定与大件入户）；1 条命令打包输出建筑级 2D 彩平与三色温灯光分层图、三层全屋透明预算 CSV、单文件离线 3D 样板间模拟器（漫游、500mm 网格、换墙漆/地板色卡实时跳预算、家具三档换款）、3 机位锁定白模 PNG 抓拍与双图一致性写实提示词，并支持写实图回填生成 ↔ 卷帘对比网页。触发词：户型图、装修设计、3D样板间、户型体检、防撞检查、彩平图、装修预算、homeplan-studio、户型图3D装修设计工作台。"
description_zh: "纯 Python 零外部依赖把任意户型图变成可体检防撞、可换色算预算的离线 3D 装修样板间，内置原生读图、一键全量生成、3 机位白模抓拍与 ↔ 写实卷帘对比"
description_en: "Turn any floorplan image into a millimeter-accurate JSON model with built-in OCR scan, 6-point collision audit, offline Three.js 3D walkthrough, live 3-tier budget, automated 3-camera clay capture, and photoreal curtain comparison."
examples_zh:
  - "用户型图3D装修设计工作台技能，先读取这张户型图并跑一遍 6 项防撞体检，看看门和过道有没有踩坑"
  - "把体检通过后的户型方案一键生成 2D 彩平灯光图、单文件离线 3D 样板间、三层预算表和 3 机位白模图"
  - "把生成的 3 张写实实景图回填到 3D 样板间，导出带 ↔ 卷帘对比的单文件网页"
examples_en:
  - "Use HomePlan Studio to scan this floorplan image and run a 6-point collision audit to catch door and corridor conflicts"
  - "Generate the 2D lighting plan, 3-tier budget CSV, offline 3D walkthrough simulator, and 3 clean camera clay renders in one command"
  - "Embed the 3 photorealistic interior renders back into the offline 3D simulator for interactive curtain comparison"
---

# 户型图 3D 装修设计工作台（HomePlan Studio v1.2）

> **高效执行铁律（必读，避免空耗轮次）**：
> 1. **黑盒调用 CLI，严禁通读脚本源码**：`scripts/homeplan.py` 和 `assets/template_3d.html` 已封装完毕，**不要**去读取或 grep 它们的源码；只需读本文件与 `references/plan_schema.md` 即可直接产出完整 JSON 并调用命令。
> 2. **读图只跑 1 次 `inspect-image`，严禁自己写任何 PIL/OpenCV/Tesseract 像素扫描脚本**：`inspect-image` 在 2 秒内直接吐出 `48×34` ASCII 承重墙/隔墙/蓝窗/门弧透视网格、外墙窗洞坐标、门洞区域和全部房间中文名与相对坐标 `rel_xy`，足够直接写出完整 JSON。
> 3. **先体检、再一键出全套**：初稿必跑 `check`；全部修复到 `6/6 ALL PASS`（退出码 `0`）后，直接用 1 条 `build-all` 命令一次性产出 2D 彩平、预算 CSV、离线 3D 样板间、写实提示词和 3 机位白模 PNG。
> 4. **单一数据源与承重墙红线**：所有产出只认同一份毫米级 JSON；黑色实心承重剪力墙标 `"structural": true` 严禁拆改；全程禁止执行任何 `git` 命令。

## 标准 4 步高速流水线（建议 5~8 轮内全部交付）

### 第 0 步：1 秒自检 + 1 秒读户型图（并行或连续执行）

```bash
python "{skill_dir}/scripts/homeplan.py" doctor
python "{skill_dir}/scripts/homeplan.py" inspect-image "<户型图路径>" --out "<work_dir>/scan.json"
```

查看 `scan.json` 中的 `text_items`（带精确 `rel_xy = [西→东比例, 北→南比例]`）与 `detected_exterior_windows`，对照 `references/plan_schema.md` 准确还原每个房间坐标 `(x, y, w, h)`、9 段承重墙、门洞与窗洞，绝不左右颠倒房间。

### 第 1 步：写出初稿 JSON 并跑 6 项防撞体检门禁

参照 `{skill_dir}/references/plan_schema.md` 写出 `<work_dir>/floorplan_v1.json`（务必给每件家具写 `role`，给内开门写 `sweep_box`，给平开衣柜/鞋柜写 `door_open_side` 与 `clearance_req_mm`），运行体检：

```bash
python "{skill_dir}/scripts/homeplan.py" check "<work_dir>/floorplan_v1.json" --out "<work_dir>/audit_v1.json"
```

门禁自动校验 6 项硬指标：门扇 90° 扫描弧防撞、客厅净宽深度公式（双通道 ≥550mm）、餐厅拉椅后主过道 ≥900mm、衣柜/鞋柜开门净距（≥600mm / ≥500mm）、家具边界与实体零重叠、承重墙锁定与大件入户。

### 第 2 步：按体检清单纠偏至 `6/6 ALL PASS`

若上一步返回退出码 `2`（`BLOCKED`），保留 `floorplan_v1.json` 用于对比，按毫米修正冲突家具尺寸与摆位写入 `<work_dir>/floorplan_v2.json`，重跑 `check` 确认返回码 `0`（`6/6 ALL PASS`）：

```bash
python "{skill_dir}/scripts/homeplan.py" check "<work_dir>/floorplan_v2.json" --out "<work_dir>/audit_v2.json"
```

### 第 3 步：一条 `build-all` 命令生成全套交付物 + 自动抓拍 3 机位白模

```bash
python "{skill_dir}/scripts/homeplan.py" build-all "<work_dir>/floorplan_v2.json" \
  --flawed "<work_dir>/floorplan_v1.json" \
  --out-dir "<out_dir>" \
  --plates-dir "<work_dir>/plates"
```

这一条命令自动完成全部产出：
- `<out_dir>/01_初版碰撞彩平.html` & `02_体检全绿彩平与灯光方案.html`
- `<out_dir>/03_三层装修预算明细.csv`（UTF-8 BOM，Excel 双击直开）
- `<out_dir>/04_3D装修样板间模拟器.html`（单文件离线，支持初版/全绿切换、500mm 网格、试刷墙漆地板与三层总预算实时联动）
- `<out_dir>/05_写实摄影三机位提示词.md`（自动按相机向量计算左右家具排布的双图一致性提示词）
- `<work_dir>/plates/cam1_3d.png`、`cam2_3d.png`、`cam3_3d.png`（无 UI 的 16:9 锁定机位干净白模）及 `preview_3d_*.png`

### 第 4 步（可选）：3 机位写实图回填 `↔` 卷帘对比网页

用「构图位置听图 1（Three.js 白模），软装材质听图 2（机位一写实主图）」出齐 3 张无水印写实图后，使用 `|` 分隔路径一键打包回离线模拟器（**Windows 切勿用 `:` 分隔**）：

```bash
python "{skill_dir}/scripts/homeplan.py" embed-renders "<out_dir>/04_3D装修样板间模拟器.html" \
  --cam1 "<work_dir>/plates/cam1_3d.png|<work_dir>/plates/cam1_real.png" \
  --cam2 "<work_dir>/plates/cam2_3d.png|<work_dir>/plates/cam2_real.png" \
  --cam3 "<work_dir>/plates/cam3_3d.png|<work_dir>/plates/cam3_real.png" \
  --out "<out_dir>/04_3D装修样板间模拟器_含写实卷帘.html"
```
