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

## 人物与资产（统一图层原则）

- **默认优先使用原生可动人物**（从 [characters/cast.json](characters/cast.json) 的 12 人设定里选角，把字段原样拷进 `film.json` 的 `cast`）：与 Beat Story 场景处在同一图层、同一光影，具备伏案、闭眼、前倾、伸手、回头等真实动作。
- **严禁把纯黑底生图立绘（`char_portrait`）裸贴进亮景/家具中间**（易产生“PPT 贴纸感”与腰部悬空）。`char_portrait` 仅限纯暗调/虚化景深背景或有明确前景遮挡的胸像构图。
- 需要背景图替换或可动剪影扩展时再选用 `backdrop_plate`（`assets/backdrops`）或 `rig_actor`（`shared/rig_actors.py`）。

## 标准化视觉演绎、运镜与音效（由 `shared/flow.py` 自动注册）

所有模块均随仓库走、零硬编码本机路径、跨主机/跨 IDE 直接可用，直接在 `film.json` 镜头 `fx` 里写 `type`：

- **抽牌模块（每集强制）**：`dossier_cards`（[shared/card_draw.py](shared/card_draw.py)），支持前置开头 `0.0s` 或中段钩子位。
- **高概念视觉演绎（减少重复场景）**：[shared/concept_fx.py](shared/concept_fx.py)
  - `rose_dagger`（糖衣刀子：夸奖外壳裂开露出暗红刀刃 + 隐藏贬低）
  - `mirror_crack`（碎镜自信：重拍炸裂放射裂纹 + 白闪震动）
  - `seesaw_power`（贬低抬高天平：红字重块逐个砸落，左沉右升）
- **暗黑交互 UI**：[shared/ui_chat.py](shared/ui_chat.py)（`dark_chat` 拟真手持钛金属手机打字/红框删改/撤回、`compare_cards` 双边对比卡）。
- **电影感运镜库（14 种配方，每次生产按剧情节点抽取多样组合）**：[shared/camera_moves.py](shared/camera_moves.py) + 检索目录 [shared/camera_recipes.json](shared/camera_recipes.json)（`punch_zoom` / `crash_zoom_punch` 6f 急推过冲或砸停 / `slow_creep` 压迫缓推 / `pullback_reveal` 拉远揭晓 / `hit_shake` / `whip_pan` / `dutch_tilt` / `handheld` / `rack_focus` 虚实拉焦 / `iris_focus` 暗角聚光 / `split_flash` 闪切 / `glitch_jolt` 色散错位 / `letterbox_snap` 黑边收拢 / `freeze_pulse` 心跳脉冲）。
- **光影调色预设**：[shared/fx_grade.py](shared/fx_grade.py) + [shared/style_presets.json](shared/style_presets.json)（`cinema_grade` / `light_beam` / `spot_glow`）。
- **音画穿透标准**：[.claude/skills/beat-story/engine/audio.py](.claude/skills/beat-story/engine/audio.py) 已内置 `tanh` 瞬态增厚 + 拟音 `+3 dB` + 带 80 ms 保持的 `-7.5 dB` 自动音乐闪避；**所有新增高概念 FX 必须实现 `dict` 格式的 `sfx_events(film, shot, spec)`**（字段：`frame / sound / db / pan / pitch / cue`），禁止返回 tuple。
- **缓存提示**：`bs.py` 按本集 `film.json` / `custom.py` 计算镜头缓存；修改 `shared/*.py` 后，需在对应单集 `custom.py` 改一行版本注释触发重渲。

## 标准制作流程（跨 IDE 统一 SOP）

1. **先写剧本 `episodes/<工程>/script.md`，再写 `film.json`**：写清具体事件、证据链（不要只写抽象口号）、场景表与字幕稿（先演细节，金句留结尾）。
2. **禁止偷懒、禁止套固定模子**：
   - 不得每集机械复用「`office` 开场 → `dark_chat` 打字 → `meeting` 摊牌 → `elevator` 关门」；按选题轮换骨架（`short` / `build-drop` / `repeat` / `wait-reveal` 或倒叙/隐喻主导）。
   - **开头优先用真实人物情绪张力抓人**，避免用纯抽象几何/光球做冷开场；把高概念隐喻（如 `calendar_loop`、`before_after_slider`、`rose_dagger`、`mirror_crack`、`seesaw_power`）放在机制拆解段。
   - **必须把选题讲透**：用具体生活细节演清“它是什么、怎么发生、为什么让人上钩、怎么破局”，绝不堆空泛口号。
   - **抽牌槽位不固定居中**：`dossier_cards` 的 `selected` 省略或设为 `"auto"` / `"random"`（避免每集都放在中间 `2`）。
3. **时长不固定**：按故事真实节奏自然设定 `music.seconds`（如 40s / 42s / 48s / 55s / 60s），不要死凑 60 秒。
4. **写 `film.json`**：选角自 `characters/cast.json`；真实场景 ≥ 3（≥ 120s 至少 5），单场占比 ≤ 40%，非抽牌单镜 ≤ 8s（建议中位 ≤ 4.0s）；穿插 `dossier_cards`、高概念演绎 FX 与 `camera_recipes.json` 多样运镜 FX。
5. **验收**：构建前 `bs.py check <工程>` → 构建 `bs.py build <工程>` → `.venv/bin/python scripts/check_episode.py episodes/<工程>` → 用 `bs.py still` / `check.jpg` 核验**实际画面**（检查无贴纸感、无文字遮挡/溢框）→ 确认后再 `--width 1920` 导出高清版。

## 参考判断

- 参考片《@心灵迷影 让人忍不住回复的心理学技巧》在约 58 秒内切了约 21 段，通过现实场景、手机界面、人物剪影、抽牌和“她想象出来的画面”维持画面丰富度。
- “多场景”不等于乱切；每次空间变化都要推进人物关系或信息差。
