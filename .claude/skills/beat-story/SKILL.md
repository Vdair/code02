---
name: beat-story
metadata:
  version: "3.0.0"
description: 根据本地音乐和故事制作可编辑的二维卡点动画。适用于有声预演、节奏编排、换歌、局部返修及确认节奏后的视觉精修。协调人物、道具、环境、运镜、字幕和拟音，支持自动编排、指定高潮或指定起点。
---

# Beat Story

默认先交有声预演，确认故事与节奏后再精修。遵从用户明确指定的交付范围。只要文字直接给文字，缺本地音乐先排故事，不编造拍点。

## 首版最短路径

用本文件同目录的 engine/bs.py，优先项目 .venv 的 Python。新环境先跑 `bs.py doctor`，只补缺项。完整项目根目录有 install.py，可用 Python 创建项目虚拟环境并安装依赖。用户要求跑内置示例时用 --template homework 替代 --recipe，保留原镜头和角色。下文省略解释器和脚本路径。

1. 确定观众先相信什么，最后看到什么。执行 `bs.py new episodes/片名 --music "音乐路径" --recipe short --seconds 20 --brief`，片长按需改。选角可先从项目根 `characters/cast.json` 取（可选）。多次堆积用 build-drop，重复数日用 repeat，长等待用 wait-reveal。音乐参数见下。需风扇、翻页、隔板时加 --extras。
2. 先读新工程 film.json（正式制作前须先写 `episodes/<工程>/script.md`）。缺什么用 `bs.py ref quick` 或一次查相关主题（sets actor props fx json motion custom revise）。避免通读指南和引擎。每集必须有一个 `dossier_cards` 抽牌段，并可直接使用 `shared/flow.py` 自动注册的高概念演绎 FX（`rose_dagger` / `mirror_crack` / `seesaw_power`）、暗黑对话/对比 UI（`dark_chat` / `compare_cards`）和运镜库（`punch_zoom` / `hit_shake` / `whip_pan` / `dutch_tilt` / `handheld`），详见项目 AGENTS.md；`experiments/card-draw/render.py` 不要再复制接入。只有接口缺失或报错未解才查相关源码片段。
3. 一轮替换占位剧情、镜头、人物、道具、声音和字幕。cue 写 pos + role。动作有准备、接触和惯性，让落地、回头、切镜等实际变化踩拍。profile 用发型和配色区分人物；需要可动表演或立绘时用 `rig_actor` / `char_portrait`（可选）。闭眼、伏案、眼镜下滑见 ref actor。
4. `bs.py build <工程>` 默认 960×540。查简报、check.jpg、story.srt 和 caption-beats.csv。按需 `bs.py still <工程> reveal-1 reveal` 防泄底。集中返修。交付成片、检查图、卡点表和可编辑工程路径，说明推算拍与试听范围。高清用 --width 1920。构建后跑 `.venv/bin/python scripts/check_episode.py <工程>`：抽牌段强制，非抽牌镜头 >8 秒会 FAIL。

## 三种音乐编排

pos 新工程默认自动。BGM 连续，不拼接、循环或变速。C/D 级说明节拍不稳。时间均用原曲秒。

- 指定起点用 --start 32，写 music.start。指定高潮用 --climax 50，写 music.anchor.at，锁定唯一目标，不吸附到相邻强拍。明确双锁才同时给两项，冲突报错，不擅改。
- 高潮倒推按骨架揭晓比例，可用 --reveal-pos 0.8 调整。稳定节拍优先取整拍时长，受边界及静音影响。揭晓帧 round((目标−起点)×fps)，正好半帧取偶，单独钉 at 的事件用 floor(x+0.5)。量化误差至多半帧。要求落帧首时，单锁高潮加 --align 微调并锁起点。核对简报、timing.json 和 cues.csv。重音强度偏弱仍保留指定目标。需要复测才用 `bs.py onsets "音乐路径" 49.5 50.25`，5ms 网格估计。

## 字幕与返修

默认无旁白，有连续叙事字幕。写清动机、误会和回收，按情节换句，画面先揭晓。入场和重点词对拍，留足阅读时间，避开脸和线索。仅明确不要字幕用 caption_mode:off，锁旧字幕用 manual。

返修只读本集配置和 ref revise。精修用 `bs.py new <新目录> --from <工程或 runs/vNN>`，保留原版并对比 cue、动作、拟音和字幕时间。换歌在复制时加 --music，按新要求改副本 music 后复查。发布前提醒确认音乐使用权。
