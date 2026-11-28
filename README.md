<div align="center">

<img src="_icon.svg" alt="HomePlan Studio" width="76" height="76" />

<h1>HomePlan Studio · 户型图 3D 装修设计工作台</h1>

**面向 AI Agent 的零外部依赖户型防撞体检与离线 3D 样板间技能（纯 Python 标准库 · 零 pip / npm 依赖 · 全包 < 0.85 MB）**

上传任意带尺寸的户型图 PNG/JPG，通过单入口脚本 `scripts/homeplan.py` 串联完成 4 步可核验装修设计闭环：系统原生 OCR + 48×34 结构透视读图 · 毫米级单一数据源建模与 **6 项硬核几何防撞体检**（门扇 90° 扫描弧撞柜、客厅净宽公式、餐厅拉椅占过道、衣柜平开门净距、零重叠、承重墙锁定与大件入户） · 建筑级 2D 彩平与三色温灯光分层图 · 三层全屋透明预算 CSV · **单文件离线 Three.js 3D 样板间模拟器**（初版踩坑/体检全绿一键对比、500mm 俯视网格、试刷墙漆/地板色卡实时跳预算、家具三档换款） · 3 机位锁定白模抓拍、双图一致性写实提示词与 `↔` 写实卷帘对比网页。

[![GitHub stars](https://img.shields.io/github/stars/magicjacky/homeplan-studio?style=flat-square&color=E5B162&logo=github)](https://github.com/magicjacky/homeplan-studio/stargazers)
[![WorkBuddy](https://img.shields.io/badge/WorkBuddy-Native%20ZH-174A66?style=flat-square)](#安装方式)
[![Claude Code](https://img.shields.io/badge/Claude%20Code-Skill-D97757?style=flat-square)](#安装方式)
[![Codex](https://img.shields.io/badge/Codex-Skill-111111?style=flat-square)](#安装方式)
[![Zero Deps](https://img.shields.io/badge/Dependencies-Zero%20pip%20%2F%20npm-059669?style=flat-square)](#核心工程架构)
[![License](https://img.shields.io/badge/License-MIT-0D7A55?style=flat-square)](LICENSE)

**简体中文** · [English](./README.en.md)

[实测效果展示](#实测效果展示) · [30 秒快速开始](#30-秒快速开始) · [核心工程架构](#核心工程架构) · [4 步标准工作流](#4-步标准工作流) · [仓库结构](#仓库结构) · [常见问题](#常见问题) · [许可协议](#许可协议)

</div>

<p align="center">
  <img src="docs/images/hero-3d-walkthrough.webp" alt="WorkBuddy 真机实跑直出的 89㎡ 离线 3D 装修样板间模拟器与三层透明预算" width="920" />
</p>

---

## HomePlan Studio 是什么

直接把户型图发给通用大模型出装修效果图，往往会出现三类硬伤：私自砸掉承重墙、家具不按比例导致衣柜门打不开或客厅过道被堵死、以及不同角度效果图换沙发换墙色。

`homeplan-studio` 把**「先体检防撞、再出 3D 样板间、最后锁定机位出写实图」**写成了一套确定性代码引擎与 AI Agent Skill（未压缩全包不到 **0.85 MB**，零 `pip` / `npm` 依赖，内置 607 KB 离线 `three.min.js`）：

- **零依赖原生读图与结构透视（`inspect-image` + `scripts/win_ocr.ps1`）**：无需安装 PaddleOCR 或 Tesseract，2 秒内调用系统原生 OCR 与像素网格分析，直接输出所有房间中文名、精确相对坐标 `rel_xy`、`48×34` ASCII 承重墙/隔墙/窗洞/门弧透视网格，杜绝纯文本模型把主卧、客卧左右看反。
- **6 项毫米级几何防撞门禁（`check`）**：全部 2D 图纸、预算表和 3D 模型共用同一份毫米级 JSON；初稿自动校验 6 项硬指标——室内门 90° 扫描弧防撞、客厅净宽深度公式（双通道 ≥550mm）、餐厅拉椅后主过道 ≥900mm、衣柜/鞋柜平开门净距（≥600mm / ≥500mm）、家具零重叠、黑色承重剪力墙锁定与入户门大件核查；不达标自动返回退出码 `2` 并定位红区。
- **一条命令出全套交付（`build-all`）**：体检 `6/6 ALL PASS` 后，1 条命令一次性生成建筑级 2D 彩平与 3000K/3500K/2700K 灯光分层图、Excel UTF-8 BOM 三层透明预算 CSV、单文件离线 Three.js 3D 样板间模拟器、自动做墙体视线遮挡的 3 机位双图一致性写实提示词，以及无头 Chrome/Edge 自动抓拍的 3 张 16:9 干净白模 PNG。
- **原生 `ImageGen` 双图写实出图与 16:9 卷帘自动回填（`embed-renders`）**：在 WorkBuddy 中直接通过内置 `ImageGen`（支持 `image1` / `image2` 高保真多图参考）一步把 3 张白模渲染为同一套房的照片级室内实景，无需切出软件；`embed-renders` 自动按白模 16:9 比例居中裁切并压缩对齐，打包成约 1.3 MB 的单文件 `↔` 卷帘对比离线网页。

---

## 实测效果展示

以下画面由 **WorkBuddy CLI（DeepSeek-V4.1-Flash）** 在仅含一张原始 89㎡ 户型图 PNG 的全新空目录中零人工干预端到端实跑生成：

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/images/audit-flawed-vs-fixed.webp" alt="初版 4 项红框高危碰撞拦截 vs 纠偏后 500mm 网格 6/6 全绿通过" width="100%" /><br />
      <sub><b>初版 4 处碰撞红区拦截 vs 纠偏后 500mm 网格全绿</b>（同一网页右上角一键切换对比）</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/images/plan2d-lighting.webp" alt="建筑级 2D 彩平、尺寸校验与三色温灯光分层图" width="100%" /><br />
      <sub><b>建筑级 2D 彩平与 3000K/3500K/2700K 灯光分层</b>（附硬装/定制/家具三层预算与开工核验清单）</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/images/cam3-clay-plates.webp" alt="自动抓拍的 3 机位 16:9 干净 3D 白模图" width="100%" /><br />
      <sub><b>自动抓拍的 3 机位 16:9 干净白模</b>（客餐厅全景 · 阳台回望 · 主卧暖光，无 UI 遮挡）</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/images/photoreal-curtain.webp" alt="双图一致性 3 机位写实渲染与离线 ↔ 卷帘对比" width="100%" /><br />
      <sub><b>双图锚定 3 机位写实图与 ↔ 卷帘对比</b>（同一沙发、茶几、电视柜与木色 3 视角严丝合缝）</sub>
    </td>
  </tr>
</table>

---

## 30 秒快速开始

### 安装方式

#### 方式一：WorkBuddy 官方技能市场一键添加

本仓库已内置 WorkBuddy 原生中文配置（`SKILL.md` 中文元数据、`workbuddy.json` 与 `_icon.svg`）。在 WorkBuddy 左侧栏进入 **「专家·技能·连接器 → 技能」**，搜索 **「户型图3D装修设计工作台」** 或 **`homeplan-studio`** 点击添加，再点 **「去试试」** 即可直接使用。

#### 方式二：发给 AI Agent 自动从 GitHub 安装（WorkBuddy / 豆包工作 / 千问办公 / Claude Code / Codex）

直接把下面两句话发给桌面 AI Agent：

```text
请帮我在 GitHub 找到开源项目 magicjacky/homeplan-studio 并安装到全局技能目录（确认 SKILL.md、workbuddy.json、assets/、references/、scripts/ 完整就绪）。
安装完成后运行 python scripts/homeplan.py doctor 确认离线 3D 引擎和本地浏览器就绪。
```

#### 方式三：一行命令安装（`npx skills`）

```bash
npx skills add https://github.com/magicjacky/homeplan-studio --skill homeplan-studio
```

#### 方式四：手动放入全局技能目录

```bash
# WorkBuddy (Windows)
%USERPROFILE%\.workbuddy\skills\homeplan-studio

# Claude Code / Codex
~/.claude/skills/homeplan-studio
~/.codex/skills/homeplan-studio
```

### 日常使用示例（4 步大白话跑通）

在电脑新建一个干净的装修文件夹（如 `D:\89㎡装修设计`），把户型图放进 `01-原始户型/`，在 WorkBuddy 关联该目录并勾选 **「户型图3D装修设计工作台」** 技能：

```text
# 第 1 步：读图建模并跑 6 项防撞体检
用户型图3D装修设计工作台技能，先读取 01-原始户型/ 里的户型图，按真实尺寸建立初版装修方案并跑一遍 6 项防撞体检，看看哪些门、过道和衣柜会踩坑。

# 第 2 步：按体检清单自动纠偏到 6/6 全绿并一键出全套
把刚才拦截下来的几处碰撞按毫米尺寸全部修正到 6/6 全绿通过，保留初版用来对比，一键生成 2D 彩平灯光图、三层透明预算表、离线 3D 样板间模拟器、写实提示词和 3 机位干净白模图。

# 第 3 步：打开单文件 3D 样板间交互试装（双击交付产物/04_3D装修样板间模拟器.html）
切换初版红框 vs 全绿方案、开启 500mm 俯视网格、试刷 4 款墙漆与 3 款地板实时看预算变动、点击家具切换三档价格档位。

# 第 4 步：直接用 WorkBuddy 内置 ImageGen 出 3 张写实实景并回填 ↔ 卷帘网页
直接调用内置 ImageGen，用 work/plates/ 里的 3 张白模做高保真双图垫图（机位一用 cam1_3d，机位二/三同时传白模 + cam1_real）生成 3 张照片级实景图，再运行 embed-renders 打包成带 ↔ 卷帘对比的单文件网页。
```

---

## 核心工程架构

| 模块 | 文件路径 | 核心能力 |
|---|---|---|
| **统一零依赖 CLI** | `scripts/homeplan.py` | 11 个子命令（`doctor` / `inspect-image` / `check` / `raw-floorplan` / `plan2d` / `budget` / `build3d` / `prompts` / `capture` / `embed-renders` / `build-all` / `package`），纯 Python 标准库运行 |
| **原生 OCR 读图与透视** | `scripts/win_ocr.ps1`<br>`inspect-image` | Windows 原生 `Windows.Media.Ocr` 识别中文房间名与尺寸数字 + `48×34` ASCII 承重墙/窗洞/门弧透视网格，无需 pip 装任何 OCR 库 |
| **通用 6 项几何防撞门禁** | `run_audit()` | 自动识别客厅东西/南北主轴、餐厅主过道方向、内开门 90° 扫描弧、平开衣柜/鞋柜开门净距、家具零重叠与承重墙/大件入户校验 |
| **离线 3D 样板间引擎** | `assets/template_3d.html`<br>`assets/three.min.js` | 角色驱动通用 Three.js 程序化建模（沙发/茶几/悬浮电视柜/床+床头暖灯/餐桌吊灯/无拉手分缝通顶衣柜/洗烘套装/琴叶榕）、500mm 网格、墙漆地板联动三层实时预算与 `↔` 卷帘对比 |
| **墙体视线遮挡提示词** | `write_prompts_md()` | 结合 3D 相机右向量投影与 2D 实墙射线遮挡检测，只列出当前机位真实可见的左/中/右家具，自动拼出 3 机位双图一致性提示词 |

---

## 4 步标准工作流

```bash
# 0. 环境体检与户型图扫描（2 秒输出房间相对坐标与 48×34 结构透视网格）
python scripts/homeplan.py doctor
python scripts/homeplan.py inspect-image "01-原始户型/89㎡原始户型图.png" --out "work/scan.json"

# 1. 初版布局 6 项防撞体检（存在碰撞返回退出码 2）
python scripts/homeplan.py check "work/floorplan_v1.json" --out "work/audit_v1.json"

# 2. 纠偏后复检（6/6 ALL PASS 返回退出码 0）
python scripts/homeplan.py check "work/floorplan_v2.json" --out "work/audit_v2.json"

# 3. 一键产出 2D 彩平灯光图、三层预算 CSV、离线 3D 样板间、写实提示词并抓拍 3 机位白模
python scripts/homeplan.py build-all "work/floorplan_v2.json" \
  --flawed "work/floorplan_v1.json" \
  --out-dir "交付产物" \
  --plates-dir "work/plates"

# 4. 写实图回填生成 ↔ 卷帘对比单文件网页（Windows 请务必使用 | 分隔）
python scripts/homeplan.py embed-renders "交付产物/04_3D装修样板间模拟器.html" \
  --cam1 "work/plates/cam1_3d.png|03-写实渲染/cam1_real.png" \
  --cam2 "work/plates/cam2_3d.png|03-写实渲染/cam2_real.png" \
  --cam3 "work/plates/cam3_3d.png|03-写实渲染/cam3_real.png" \
  --out "交付产物/04_3D装修样板间模拟器_含写实卷帘.html"
```

---

## 仓库结构

```text
homeplan-studio/
├─ SKILL.md                     # Agent Skill 主规范与 WorkBuddy 中文元数据（v1.3.0）
├─ workbuddy.json               # WorkBuddy 官方技能市场展示配置与示例指令
├─ _icon.svg                    # 技能专属矢量图标
├─ LICENSE                      # MIT License
├─ README.md / README.en.md     # 中英文项目文档
├─ assets/
│  ├─ three.min.js              # 内置离线 Three.js（607 KB，零外链）
│  └─ template_3d.html          # 通用角色驱动离线 3D 样板间与 ↔ 卷帘模拟器底盘
├─ scripts/
│  ├─ homeplan.py               # 零依赖统一命令行引擎（读图/体检/2D/预算/3D/抓拍/提示词/回填/打包）
│  └─ win_ocr.ps1               # Windows 系统原生中文 OCR 桥接脚本
├─ references/
│  └─ plan_schema.md            # 毫米级 JSON Schema 与家具 role 规范
└─ examples/
   ├─ 89sqm_v1_flawed.json      # 89㎡ 经典三房初版踩坑示例（4 项碰撞）
   └─ 89sqm_v2_fixed.json       # 89㎡ 纠偏全绿示例（6/6 PASS）
```

> **WorkBuddy 开放平台打包说明**：运行 `python scripts/homeplan.py package --out homeplan-studio-workbuddy.zip` 会自动剔除 `docs/`、`README*.md` 与缓存文件，生成符合 WorkBuddy 开放平台两级目录规范的纯净 ZIP（约 **215 KB**，远低于 3 MB 上限）。

---

## 常见问题

**Q：需要 `pip install` 或 `npm install` 吗？**
不需要。整个 Skill 仅依赖 Python 3.9+ 标准库和本机已安装的 Chrome 或 Edge 浏览器，下载后即可在离线环境直接使用。

**Q：只支持 89㎡ 三房两厅吗？我家是 110㎡ 四房或 65㎡ 两房能用吗？**
完全支持。`homeplan.py` 与 `template_3d.html` 均为角色驱动的通用空间引擎：房间数、房间名称、承重墙位置、客厅南北/东西朝向、房间导航栏、吊顶灯带与轨道相机均根据你的户型 JSON 自动生成。

**Q：生成的预算表和 3D 尺寸能直接用来下单买家具吗？**
本工具适合开工前排雷（提前查出撞门、堵过道、衣柜门打不开与硬装定制预算边界）。正式水电施工与定制柜下单前，务必以施工方现场激光复尺、水电管井实际位置及物业承重结构图纸为准。

---

## 许可协议

本项目采用 **[MIT License](LICENSE)** 开源，可自由使用、修改与二次分发。
