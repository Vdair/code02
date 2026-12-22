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

## 抽牌生成器入口

“胸口爆卡 → 扇形展开 → 光扫高亮 → 选中卡推近 → 全屏标题”的抽牌效果已经有代码实现，位置：

- 生成器：[experiments/card-draw/render.py](experiments/card-draw/render.py)
- 使用说明：[experiments/card-draw/README.md](experiments/card-draw/README.md)
- 参考片分析：[analysis/ref-psychology/report.md](analysis/ref-psychology/report.md)
- 单集接入示例：[episodes/emotion-intermittent/custom.py](episodes/emotion-intermittent/custom.py)

使用方式：

- 只渲染抽牌样片：`.venv/bin/python experiments/card-draw/render.py --video`（输出 `experiments/card-draw/out/card-draw-v1.mp4`）
- 抽几帧检查：`.venv/bin/python experiments/card-draw/render.py --stills 1.5 5.2 5.5 7.2 8.4 9.2`
- Beat Story 集成：把 `render.py` 复制为对应单集的 `card_render.py`，通过单集 `custom.py` 注册 `FX = {'card_draw': ...}`，在镜头 `fx` 中调用；参考 `episodes/emotion-intermittent/film.json` 的 s4。

注意：当前生成器是 10 秒、五张卡、固定标题/时间点的**原型**，变量写在代码里，不是现成参数化库。新选题要复用它时，先读 `README.md` 和 `render.py`，把卡片列表、选中卡、标题、时长和输出路径参数化后再接入；不要直接照搬“信息缺口/间歇性强化”的卡片内容。生成器使用程序绘制，不直接复用参考视频画面。

## 参考判断

- 参考片《@心灵迷影 让人忍不住回复的心理学技巧》在约 58 秒内切了约 21 段，通过现实场景、手机界面、人物剪影、抽牌和“她想象出来的画面”维持画面丰富度。
- “多场景”不等于乱切；每次空间变化都要推进人物关系或信息差。
