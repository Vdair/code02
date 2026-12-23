# 项目规则（Beat Story 视频生产）

## 画面丰富度（硬性验收）

画面丰富是本项目的关键质量项；不能为了省事反复复用同一个场景。

- **先写场景表，再写台词和 film.json**：每个场景必须写清地点、人物、剧情作用、视觉变化。场景要为信息变化或情绪反转服务，不能为换而换。
- **每集至少 3 个真实场景**（60 秒级）；3 分钟级至少 5 个。`phone_cu` 手机界面和 `plain` 黑底/抽牌段不算真实场景，不能拿来凑场景数量。
- 抽牌段是固定模块，不参与场景数量计算，也不稀释；它前后的内容必须承担完整的叙事推进。
- **除抽牌段外，每 8–12 秒至少一次明显视觉变化**：换地点、换时间或场景变体、换机位/景别、插入回忆或想象画面。
- 同一个真实场景连续出现时，需要改变时间/变体/景别/道具/人物状态；不要连续堆叠无变化的同景别镜头。
- 单个场景的时长占比原则上不超过全片约 40%（抽牌段除外）。
- 构建前先检查场景/地点列表；构建后必须用 `bs.py still` 或 `check.jpg` 验证**实际画面**，不能只看 `film.json` 里的 `set` 名称。
- 反例：`episodes/emotion-intermittent` 的 v02 成片 60 秒，12 个镜头里 5 个 `home` + 5 个 `phone_cu` + 2 个 `plain`，物理场景只有林溪家一个——不合规。以后遇到这种情况，优先改剧本和场景表，不用“引擎限制”解释。

## 抽牌模块（每集强制）

从仓库拉取后已经可用：`shared/card_draw.py` 的参数化抽牌 FX `dossier_cards`（胸口爆卡 → 扇形展开 → 光扫高亮 → 选中卡推近 → 全屏标题），由 `shared/flow.py` 自动注册进引擎，直接写在 `film.json` 的镜头 `fx` 里即可，不需要复制代码。

- 生成器：[shared/card_draw.py](shared/card_draw.py)，注册入口：[shared/flow.py](shared/flow.py)
- 每集至少 1 个抽牌段：镜头 `set` 用 `plain`，`fx` 写 `{"type": "dossier_cards", "from": "...", "to": "...", "cards": [...], "selected": 0, "accent": "#f4c95d", "prompt": "..."}`；抽牌段不计入真实场景、不稀释画面丰富度，前后内容仍要承担叙事推进。
- 旁白半身像取 `assets/characters/narrator_bust.jpg`（缺图时回落矢量剪影）。
- `experiments/card-draw/render.py` 与 `episodes/emotion-intermittent/custom.py` 只作为样片/参考；**不要再复制 render.py 接入**。旧 `card_draw` FX 会被 `scripts/check_episode.py` 判 FAIL。

## 人物与资产（可选，不强制）

角色建模已沉淀在仓库里，按场景选用，不强制每集都上：

- 日常对话与室内场景：从 [characters/cast.json](characters/cast.json) 的 12 人设定里选角，把字段原样拷进 `film.json` 的 `cast`（name/hair/glasses/hoodie/tie/beard/girth/accent/cuff/body/rim/facing/scale/arm/hand）。自建角色也可以；`check_episode.py` 会报告库匹配数，但不卡。
- 需要可动表演：`shared/rig_actors.py` 的 `rig_actor`（profile: xiao_zhou / lin_lan / director；支持 pos/lean/tilt/hand/breath）。
- 需要高精度立绘：`shared/char_sprites.py` 的 `char_portrait`（name: char_a / char_b / char_c / narrator_bust）。
- 背景图替换：`shared/backdrop.py` 的 `backdrop_plate`（assets/backdrops）。
- 以上 FX 均由 `shared/flow.py` 自动注册，直接在镜头 `fx` 里写 `type`。

## 验收入口

构建前先跑 `bs.py check <工程>`；构建后跑 `.venv/bin/python scripts/check_episode.py episodes/<工程>`，再用 `bs.py still` 或 `check.jpg` 验证实际画面。抽牌段缺失（或仍用旧 `card_draw`）、非抽牌镜头超过 8 秒、场景数/占比不达标、硬编码主机路径都会 FAIL。

## 参考判断

- 参考片《@心灵迷影 让人忍不住回复的心理学技巧》在约 58 秒内切了约 21 段，通过现实场景、手机界面、人物剪影、抽牌和“她想象出来的画面”维持画面丰富度。
- “多场景”不等于乱切；每次空间变化都要推进人物关系或信息差。
