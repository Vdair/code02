# 角色库（Beat Story）· 12 人版

替代《多打一个"哈"》旧 `cast` 的新角色组。旧 cast 里的盘发女角色（小黎）已不再使用。
这版不再只是"换色"：身高、胖瘦、发型、秃顶、胡须、眼镜、连帽衫、领带都能拉开差异，男女都有。

- 角色表：[cast.json](cast.json)
- 角色表预览（用真实 `rig.py` 渲染）：[preview.png](preview.png)
- 预览脚本：[preview.py](preview.py)

## 12 个角色

| ID | 名字 | 性别/定位 | 体型 | 发型 | 标志特征 | 识别色 |
|---|---|---|---|---|---|---|
| A | 阿拓 | 男 · 主视角 · 急性子 | 高瘦 `scale 1.62 / girth 0.82` | 短发 | 连帽衫 | 琥珀金 `#ffb03a` |
| B | 沈默 | 男 · 搭档 · 高冷 | 高、微壮 `1.58 / 1.12` | 偏分 | 眼镜、连帽衫 | 青绿 `#2fd3b0` |
| C | 老雷 | 男 · 上司 · 压场 | 矮胖 `1.34 / 1.42` | 秃顶 | 领带、络腮胡 | 朱红 `#ef5a4f` |
| D | 小满 | 女 · 爱八卦 | 娇小 `1.24 / 1.04` | 波波头 | 圆框眼镜 | 柠檬黄 `#ffe066` |
| E | 陈哥 | 男 · 资深同事 | 高瘦 `1.68 / 0.76` | 秃顶 | 眼镜、领带 | 钢蓝 `#5aa0ff` |
| F | 阿凯 | 男 · 新人执行 | 矮瘦 `1.28 / 0.82` | 寸头 | 领带 | 紫罗兰 `#b07cff` |
| G | 阿宅 | 男 · 技术宅 | 胖 `1.38 / 1.55` | 短发 | 圆框眼镜、连帽衫 | 青柠 `#9edb5a` |
| H | 大鹏 | 男 · 社牛销售 | 高大壮 `1.72 / 1.22` | 偏分 | 连帽衫 | 玫红 `#ff6fa8` |
| I | 苏姐 | 女 · 人事主管 | 高挑 `1.62 / 0.90` | 马尾 | 领带 | 银白 `#e2e8f0` |
| J | 周姨 | 女 · 邻居 | 矮胖 `1.26 / 1.50` | 波波头 | 眼镜 | 灰紫 `#b8a1c9` |
| K | 林溪 | 女 · 新同事 | 瘦 `1.46 / 0.86` | 偏分 | — | 蜜桃 `#ffb4a2` |
| L | 大壮 | 男 · 健身教练 | 魁梧 `1.54 / 1.68` | 寸头 | 络腮胡 | 橙 `#ff9f1c` |

预览图里每格左上角是 `ID 名字` 和定位，底部一行是 `高/中/矮 · 胖/匀称/瘦 · 发型 / 配饰`。

## 引擎新增字段（本次同步扩展）

`cast` 原有字段不变，新增 / 扩展如下（`film.json` 直接可用）：

| 字段 | 取值 | 说明 |
|---|---|---|
| `hair` | `short` `side` `bun` `buzz` `bald` `bob` `ponytail` | 新增寸头、秃顶、波波头、马尾；老的三种行为不变 |
| `girth` | `0.65–1.7` | 体型宽度，默认 `1.0`；`>1` 胖/壮，`<1` 瘦（身高仍用 `scale`） |
| `beard` | `true/false` | 侧脸下巴胡须（profile 风格） |
| `glasses` / `hoodie` / `tie` / `hand` | 原有 | 眼镜 / 连帽衫 / 领带 / 手大小 |

改动在：`.claude/skills/beat-story/scripts/rig.py`（Look、profile/classic 绘制、新发型/胡须/体型）、
`.claude/skills/beat-story/engine/kit.py`（锚点与腿宽随 girth）、
`.claude/skills/beat-story/engine/film.py`（cast 校验）、`.claude/skills/beat-story/ref/guide.md`（文档）。
没写新字段的老工程输出保持不变；`tests/smoke.py` 和 `tests/test_quick.py` 全部通过。

## 怎么用

从 `cast.json` 复制需要的角色到单集 `film.json` 的 `cast` 字段，例如：

```json
"cast": {
  "A": {"name": "阿拓", "hair": "short", "glasses": false, "hoodie": true, "tie": false, "beard": false, "girth": 0.82, "accent": "#ffb03a", "cuff": ["#ffb03a"], "body": "#1c2333", "rim": "#ffe0a8", "facing": 1, "scale": 1.62, "arm": [150, 142], "hand": 15}
}
```

`shots[].actors` 里的 `who` 与 cast 的 ID 对应。要更特殊的服装/头饰，仍按项目原规则在该集写 `custom.py`。

重新生成预览：

```bash
.venv/bin/python characters/preview.py            # cast.json → characters/preview.png
.venv/bin/python characters/preview.py some.json out.png
```

## 需要设计多少个角色？

结论：**单条视频 3–5 个角色；账号长期维护 10–12 个角色的池子。现在这个 12 人库已经到位，不需要再加。**

| 层级 | 数量 | 作用 | 复用规则 |
|---|---|---|---|
| 固定主角 | 2–3 | 账号 IP / 系列主视角 | 长期出现，建立识别度 |
| 常驻配角 | 3–5 | 搭档、上司、同事、客户 | 固定人设 + 识别色，按剧情轮换 |
| 龙套 / 变体 | 4–6 | 路人、群像、不同环境 | 复用现有 Look，只换配色 / 体型 / 配饰 / 发型 |

**抖音查重先纠正前提：** 换角色只降低画面相似度，不能保证不判重复。平台还会综合音频指纹、帧相似度、字幕文案、BGM、发布时间与账号行为。别只换角色重发旧片；每条视频要有独立故事、文案和剪辑节奏，角色/场景/配色轮换，固定主角反而是建立识别度的好事。
