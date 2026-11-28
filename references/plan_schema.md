# HomePlan Studio JSON 数据结构规范（`floorplan.json`）

所有尺寸坐标统一使用 **毫米（`mm`）**：
- 原点 `(0, 0)` 位于全屋西北角内墙角；
- `x` 轴从西向东增大（总宽 `footprint_mm.width`）；
- `y` 轴从北向南增大（总深 `footprint_mm.depth`）。

## 顶层字段

```json
{
  "meta": {
    "project_name": "89㎡ 刚需三室两厅一卫 · 体检全绿优化定稿",
    "version": "v2_fixed",
    "gross_area_sqm": 89.0,
    "net_area_sqm": 71.2,
    "ceiling_height_mm": 2800,
    "style_name": "原木暖白极简",
    "footprint_mm": { "width": 9600, "depth": 7800 },
    "assumptions": ["层高按 2800mm 计", "单价按新一线中端半包估算"]
  },
  "rooms": [
    { "id": "living", "name": "客厅", "x": 3300, "y": 3600, "w": 3200, "h": 2950, "floor": "wood" }
  ],
  "walls": [
    { "id": "W_N1", "x1": 0, "y1": 0, "x2": 4400, "y2": 0, "thickness": 220, "structural": true, "exterior": true }
  ],
  "windows": [
    { "id": "WIN_BAL", "x1": 3550, "y1": 7800, "x2": 9350, "y2": 7800, "sill_mm": 300, "height_mm": 2200 }
  ],
  "doors": [
    { "id": "D_KIDS", "name": "儿童房门", "room": "kids_room", "type": "swing_in",
      "x1": 2400, "y1": 2700, "x2": 3200, "y2": 2700, "width": 800,
      "sweep_box": [2400, 1900, 800, 800] }
  ],
  "furniture": [
    {
      "id": "F_SOFA", "role": "sofa", "name": "窄深直排布艺沙发 880深",
      "room": "living", "category": "furniture",
      "x": 5620, "y": 4150, "w": 880, "d": 2200, "h": 760, "color": "#6b7068",
      "price_tiers": [
        { "tier": "性价比", "label": "猫抓布直排沙发", "price": 3200 },
        { "tier": "主推款", "label": "棉麻窄深直排沙发", "price": 5600 },
        { "tier": "质感款", "label": "意式小牛皮直排沙发", "price": 10500 }
      ],
      "default_tier": 1,
      "tip": "3200mm 客厅净宽锁定 880mm 窄深沙发。"
    }
  ]
}
```

## 关键必填约定（保证 3D 细节与 6 项体检 100% 生效）

1. **`furniture[].role`（推荐显式填写，支持语义自动识别）**：
   - `sofa`（自动生成靠墙靠背、扶手、抱枕与编织地毯）
   - `coffee_table`（自动生成白橡木桌面、4 根细黑铁艺腿与陶盘）
   - `tv_console`（自动生成悬空电视柜、底侧 3000K 灯带与贴墙 75 寸平板电视）
   - `dining_table`（自动生成橡木餐桌、4 把细腿餐椅与悬吊黑色线性吊灯）
   - `bed`（自动生成床框、被褥、靠墙床头板；宽/深 ≥ 1500mm 自动生成双床头柜与 2700K 暖光台灯）
   - `wardrobe` / `shoe_cabinet` / `sideboard`（自动生成通顶柜体与无拉手竖向门缝；平开门柜须填 `"door_open_side": "north|south|east|west"` 与 `"clearance_req_mm": 600`）
   - `wash_tower`（自动生成叠放双滚筒洗烘塔 + 阳台盆栽橄榄树）
   - `kitchen_cabinet`（自动生成 L 型地柜、石英石台面与吊柜）
   - `toilet` / `vanity` / `fridge` / `desk` / `plant`
2. **门洞必须把对应墙段拆开**：例如入户门在 `x=4400..5350, y=0`，则北外墙拆成 `W_N1 (0..4400)` 和 `W_N2 (5350..9600)`；内开门必填 `sweep_box: [x, y, width, width]`，入户门填 `"type": "swing_out"`，推拉门填 `"type": "sliding"`。
3. **窗洞无需手动拆墙**：将窗洞起止坐标写入 `windows`，3D 引擎会自动在对应墙体上切出窗洞、窗台墙、门楣、深灰断桥铝竖梃与通透玻璃。
4. **`cameras`、`materials`、`hard_renovation`**：如不传，脚本会自动按套内面积和房间坐标智能生成标准三层硬装单价、四墙三地色卡及 3 个无遮挡广角摄影机位（也可显式微调）。
