# Beat Story 3.0 指南（按需查表）

## 1 故事
三问写进 film.json 的 `note`：①观众先以为什么（看得见的误判）；②哪个具体动作改变局面；③最后一镜发现什么（同一道具或构图回收，含义翻转）。
结构：想要 → 碰壁/误判 → 铺垫（反复加重、越来越密）→ 揭晓（音乐最大的变化）→ 反应 → 回收（同构图只换一样东西）。
- 一镜一个新事实；揭晓前的线索要在画面里（全片唯一亮色的道具）。置换测试：把关键动作换成平常做法，结尾仍成立 = 转折是假的。
- 先演眼神，再让头肩跟上，最后给反应。动作有蓄力、接触、惯性：接触帧落在 cue 上，前后各留几帧。
- 用内心话、对白或短叙述讲清整个故事。跟着主角视角写动机、尝试、误判、转折和结局。语气连贯，一般一句 6–14 字，按阅读量给足时间。每句带来新信息，留出观察动作的时间，不设句数上限。例：「我硬是熬到凌晨两点」「等全家都睡熟了」「这包薯片就归我了」……亮灯后「我等他们睡着」「他们等我拆开」。
- 默认顶层 `caption_mode: "story"`，必须有 captions。from 和延迟 hit 优先写实际起音对应的 cue。引擎从指定时刻向后最多找 0.8 秒，不越过 to，优先实测起音，其次有节拍依据且可听的推算拍。若无落点，重新断句或换时刻，不移动镜头或音乐。仅当用户同意时才改为 `"manual"`（使用给定时间）。纯画面用 `"off"` 或 build --no-sub。
- 字幕落点见 caption-beats.csv 的 frame 和 basis（attack 实测起音、grid 推算）。检查字幕原文、留白、读速和实际成片。SRT 仅含文字和时间，ASS 与成片含金色关键词、轻抬和收稳效果。

## 2 音乐驱动（先看分析可信度）

- 选段用原曲秒。初排和成片简报给出的毫秒误差是帧首相对音乐目标的时间差。成片重音强度另测，段落跳升 ≥6 dB 或起音排前五即达标。强度偏弱也要保留指定目标。
- 独立查询用 `bs.py onsets "music/song.flac" 49.5 50.25`。按原曲秒取左闭右开区间，默认列最强 16 个，可用 --limit 调整。起音和附近低频、高频谱变化峰按 5ms 网格估计，前后电平各取 50ms，短区间无明显起音时不会补拍。
`bs.py new/music` 打印分析（缓存，约 0.1–0.5 s）：卡点等级、高潮候选（原曲秒 + 能量跳升）、收住点（音乐突然变空）。
- 等级 A 稳定节拍：照常。B 节拍偏弱：推算的拍标 grid，交付写“需试听”。C 无稳定节拍（自由速度、变速）：只对实测起音，其余按剧情时间，不虚构节拍。D 起音很少：请用户给高潮秒数（music.anchor.at）。
- **cue 写 `pos`（0–1 的大致进度）+ `role`**，build 时按这首歌自动排：在 pos 附近（默认 ±0.85 s）挑起音/拍点，保证先后顺序和间隔。换歌、换片长都会重排，画面、镜头、字幕、拟音都跟着 cue 走。
- role：`impact` 撞击、落地、关门（偏低频重音）；`detail` 敲键、打响指、钟（偏高频）；`hold` 停住（找音乐收住处）；`motion` 转头、起身；`cut` 切镜；`action` 其他。频带只是线索，不认乐器。
- 只有高潮 cue 钉在最强的变化上（`music.anchor`，不写 at 就自动挑：能量跳升越大越好，同时撞击类 cue 要能踩到前面真实的鼓点。前面没鼓的大高潮适合等待/揭晓，撞击很多的故事会改挑前面有鼓的高潮，并在提示里说明原因和改回的写法）。“起音稀疏”不等于收住：hold 附近没有收住点时会落在推算拍上，停顿照样成立。最重要的音乐变化给最重要的剧情变化；不是每个鼓点都要动作或音效。
- 想要整齐的乐句（例如“停两拍再转头”）可写 `beat`（相对高潮的拍数，用检测到的速度；等级 C/D 不能用）。`at`（原曲秒）和 `frame` 是钉死的，换歌不会动。
- 默认连续 BGM：一个选段铺满全片，不拼接、不循环、不变速。歌短于片长会报错。
- 骨架（`--recipe`，cue 只定 pos/role、镜头分界和字幕槽，其余是占位）：
  - `build-drop` 20 s：hit1…hit6 越来越密 → stop（hold）→ look → reveal 猛拉 → react → black。适合“越堆越多/越来越快”。
  - `short` 12 s：try → hold → turn → reveal → react → black。第一次试做。
  - `wait-reveal` 19 s：trigger → freeze → wait（时间跳跃）→ doubt → face → dread → reveal → callback。一次长等待或担心。
  - `repeat` 35 s：三次 hold→hit 落空，第四次换做法 → reveal。好几次、连续几天。
  - 换骨架：`bs.py new <同一目录> --recipe X --force`（保留音乐，旧稿存 .bak）。
- 经典案例《伞》：`--template umbrella`，Chaikovsky 专项预设（132 BPM，高潮 91.634 s，人工核对），cue 用 beat。分析识别出 Chaikovsky 时会打印人工核对的段落；要用就写 `music.anchor.at=91.634`、`music.bpm=132`。

## 3 film.json

- 叙事字幕入场和延迟亮词从指定帧往后找，最多 0.8 秒且不跨可用区间。指定帧已有实测起音则保留，否则按“强度 − 1.65 × 延迟秒数”择优，找不到时尝试可用推算拍。仍失败就改时间窗。查 caption-beats.csv 的 basis。
- 构图检查会抽查各镜首帧，头中心按 46 × 角色缩放估算左、右和上缘裁切，线索道具在检查图中可见像素 ≥20 且单边触边 ≥3 像素会提示。字幕在入场、亮词、中间及结束前抽查，挡住标记 clue 的可见区域 ≥15% 会提示。仍应自己看动作和揭晓前一帧。
```json
{"title": "伞", "note": "一句话故事 + 三问", "fps": 60,
 "music": {"seconds": 20, "anchor": {"cue": "reveal"}, "end_cue": "black", "tail": 0.5},
 "cast": {"A": {"hair": "short", "accent": "#66dafa", "facing": 1, "scale": 1.4, "body": "#101a31", "rim": "#b6e7fe"}},
 "cues": [{"id": "open", "pos": 0}, {"id": "hit1", "pos": 0.16, "role": "impact", "sound": "book", "action": "第一本书落下"}],
 "shots": [], "captions": []}
```
- music：`seconds` 片长（pos 排拍必填，按故事需要定，不设上限）；`anchor` `{"cue": "reveal"}` 自动挑高潮，加 `"at": 原曲秒` 指定；`start` 锁定选段起点（原曲秒）；`end_cue` 切黑（省略 = 片尾前 tail 秒）；`bpm` 覆盖速度；`gain` 不写（自动约 -12 LUFS）；`check_anchor: false` 关掉高潮复核。fps 60 或 30。
- cue：`{"id", "pos" | "beat" | "at" | "frame", "role", "min": 离上一个 cue 至少几秒（默认 0.18）, "window": 允许挪动几秒, "sound": 音效套组, "fx": [...], "action": 一句话}`。
  - `sound`：book books crash stamp knock door switch snap message paperwork clock glance whoosh chair cup step type write（按动作语义的分层音效）。
  - `fx`：`[音色, 偏移帧, dB, {pan, pitch, level}]`，dB 相对局部音乐，省略 = +5（tick slide +8），低于 0 会被盖住；音色 tap thud snap paper ping swish tick slide。sound 和 fx 可同时写。
- 时间引用：整数 = 成片帧；`"cue"`、`"cue+12"`、`"cue-3"`（帧，按 fps）。
- shot：`{"id": "s1", "from": "open", "set": "study", "variant": "night", "cam": [["open", [960,540,1]], ["hit3", [1200,640,1.8]]], "actors": [], "props": [], "stamp": "23:40"}`。镜头到下一镜 `from` 为止，最后一镜到 end_cue。`"like": "s1"` 继承，只写不同处（actors 按 who、props 按 id 合并）；任何字段写 `null` = 回默认。
- 关键帧 `[[时间,值],...]` 默认缓动；第三项指定这一段的缓动：`"in"` 加速（坠落）、`"out"` 猛起缓停（猛然后拉、甩头）、`"linear"`、`"hold"`（停住到下一键再跳）。例：`"cam": [["reveal", [760,380,2.4], "out"], ["reveal+18", [960,560,1.0]]]`。
- gaze variant stamp held_by grip arms facing 逐段切换；pose 整镜不变（换姿势就切镜）。开关（visible lit on rain lamp kitchen）：true/false、`"cue"`、`["a","b"]`、`[["a",true],["b",false]]`。
- caption：`{"from": "doubt-47", "hit": "doubt", "to": "doubt+105", "text": "我是不是要被辞退了？", "key": "辞退", "reveal": true, "color": "red"}`；from 含 to 不含、不重叠；可选 pos [x,y]、scale。reveal：hit 前只显示 key 前面的字，hit 时整句出现、key 变色（gold red blue green）。
- 报错一次列全（位置 → 改法）；只检查不渲染：`bs.py check <工程>`。有意的警告：该镜写 `"ok": ["frame"]`（frame 出画，door 门，caption 字幕盖线索，foley 拟音偏轻，silence 音乐本身的静音；落在 hold 和下一个 cue 之间的静音本来就不报）。响度：自动增益追 -12 LUFS，但动态很大的歌会让步（限幅不超过约 4.5 dB，整体更轻），不用处理。

## 4 组件
连续动作、投掷、碰撞联动与夜景见同目录 motion.md，按需读取。
世界坐标 1920×1080，地面 y≈1006。锚点可加偏移 `"study.desk+[180,0]"`；手部加 `~type`（打字）或 `~write`（写字），后接数字是速度：`"A.lap~write2"`。`cam` [cx,cy,zoom] 或关键帧，自动限制在画面内；`stamp` 左上时间牌。
| set · variant | 专用字段 | 锚点 x,y |
|---|---|---|
| study 家里书桌、书架、窗、台灯 · night dusk day | clock；chair；lamp | seat 680,520（坐姿颈部） desk 991,690 desk_mid 1200,690 desk_end 1480,690 lamp 1600,556 shelf 1600,300 window 525,350 clock 1080,230 |
| office 侧视工位 · dusk night morning day | clock "HH:MM"；chair x 偏移或 false | seat 680,520 desk 991,690 desk_right 1262,690 desk_end 1718,712 cup 1431,660 clock 1520,230 window 660,335 |
| home 客厅 · eve night_lamp dark | clock；rain；calendar `[[t,"六"],[t,"日"]]` 或 {days, mark}；lamp | seat 700,520 calendar 556,305 clock 930,230 window 1510,380 lamp 250,375 side 1000,860 |
| dining 饭桌 x 682–1238 · eve day night | lamp；kitchen | left 600,520 right 1320,520 table 960,682 table_l 820,682 table_r 1100,682 calendar 1140,300 kitchen 1670,440 |
| boss_office 大桌 x 1010–1890 · day | papers | boss_seat 1440,520 visitor 540,430（站立颈部） desk_top 1450,700 hand_over 1010,640 |
| meeting 会议桌 x 300–1620（站桌前写 front:true）· day night | clock | left 520,470 right 1400,470 center 960,640 table 960,690 table_l 720,690 table_r 1200,690 |
| cafe 小圆桌 x 790–1130 · day night | lamp | left 600,520 right 1320,520 table 960,682 table_l 870,682 table_r 1050,682 |
| phone_cu 手机特写 | mode lock：date time notify{sender message at label icon}；mode chat：chat{title msgs[{side,text,at,deleted}] read}，input{text from to clear} | screen 960,500 banner 960,508 input 960,834 |
| plain 渐变墙+地面 | colors [上,下]，floor_y，floor | center 960,520 left 620,520 right 1300,520 |
| elevator 电梯厅 · day night | display；开关门用 door 道具 | left 760,470 right 1180,480 door 960,470 display 960,72 panel 1352,560 |
| corridor 楼道入户门 · day night | number；door_open 0–1 | door 930,470 number 930,338 mat 930,1000 left 520,470 right 1380,470 |
带 x 范围的桌子挡住其中人物的下半身，人在桌前写 `front:true`；桌上道具默认 front 层，墙上 calendar clock 默认 back。

**人物**

| 功能 | 范围与限制 |
|---|---|
| 朝向 | facing 1 朝右，-1 朝左，0 背影。tilt 在屏幕坐标中旋转，正值顺时针，不随朝向翻转 |
| 闭眼 | 镜头内 actors 写 `"eyes":[["open","open"],["hold","closed"]]`，按帧切换。背影不画眼 |
| 伏案 | `"slump":[["open",0],["hold",0.92]]`，0–1 绕髋前倾，腿和显式手腕目标留在原位。配合 hands、桌高和遮挡检查接触，不自动贴桌 |
| 眼镜 | cast 设 style:profile、glasses:true。镜头内 glasses_slip 从 0 到 1 沿脸下滑。classic 不支持，不能自动脱落 |
| 动作边界 | seated / standing / bust 切镜换姿势。没有自动步态、复杂抓握或碰撞模拟。整套翻页示例见 `bs.py ref quick` |

人物写法 `{"who":"A","pose":"seated|standing|bust","at":锚点/坐标/关键帧}`；lean 前倾像素（+朝右）；tilt 头部弧度（±0.35，朝右负值抬头，朝左正值抬头）；drop 下沉；gaze 看向锚点或坐标；hands 省略=垂放，`[]`=不画；rim、facing 覆盖 cast（`[["turn",1]]` 瞬间翻面）；visible。
锚点 `A.x`，相对颈部（scale 1 朝右；乘 scale，朝左 x 取反）：head 0,-70 top 0,-134 mouth 58,-48 shoulder 22,34 chest 40,120 read 182,124 rest 61,205 lap 107,236；waist 坐 96,200 站 97,220；hip 坐 98,235 站 99,266；hand hand2 手腕。站立人物的腿总是画到画面底边：不能真的站在凳子、台阶上，要表现站高处就用道具挡住下半身或切 bust 近景。
hands：一只手 = `[x,y]`、`"A.rest"` 或关键帧 `[["open",[830,668]],["hit+8","A.mouth"]]`；两只手 = `[手1, 手2]`。
cast：style 默认 profile（动漫侧影），旧造型可指定 classic。hair short/side/bun/buzz/bald/bob/ponytail（后四个是新增寸头/秃顶/波波/马尾），glasses、hoodie、beard 分别为 true/false（仅 profile 可用，默认 short 戴圆框眼镜、穿连帽衫，其余发型默认关闭），girth 0.65–1.7（体型宽度，1 标准，>1 更胖，<1 更瘦），body，rim，accent，cuff [色]，facing 1/-1，scale 1.4（身高比例），arm [上臂,前臂]，tie，hand，name。剪影人物的可调范围就是这些字段；要别的造型写 custom.py。

**道具** 通用：type id at layer(back/front/over) visible held_by grip clue **drop**。
- `drop`：从画面上方按重力落下，**接触帧正好在 cue 上**：`"drop": "hit1"` 或 `{"at": "hit1", "h": 1100, "bounce": 1}`。h 是下落高度（像素，1100 约 0.36 s，越高越久），bounce 是落地弹跳倍数（1 = 16 px，2 更夸张，0 不弹）。连续落物：b2 的 at 写 `"b1.top"` 就叠在上面。
- held_by 跟手：写人物名 `"held_by": "A"`（可关键帧换手），grip 是相对手腕的偏移；`clue:true` 标揭晓线索（被字幕盖住或出画会警告）。锚点写道具名或 `名.锚点`。
| type | 参数（默认） | 锚点 |
|---|---|---|
| book | 一摞合上的书：n 本数（可关键帧，一摞越长越高）w 170 h 26（每本厚）color 色或色表 mess 0–1 | top base |
| pen | held_by 手或 at；angle -60 len 64 color。握着时画在手上层，笔尖自动伸出手外；写字时 build 会量笔尖到纸面的距离，偏了按提示改 cycles 的 at | tip |
| laptop | lid 角度（110 开，55 半合），screen 0–1，facing，wobble | lid screen keys hinge |
| phone | 桌面 at，buzz 区间，lit，glow；或 held_by | screen |
| umbrella | hang（desk_end）；或 held_by + grip mid/handle/tip + angle，flip，color | mid handle hook tip |
| clock / calendar | at 中心；time r 70；days month dark，mark 金色圈日期 | — |
| cup / paper / box | at 底边中点；cup color steam；paper w h flat；box w180 h130 color | top |
| bowl / dishes / cake | at 底边中点；bowl w fill food steam；dishes w fill n；cake w lit candles | top |
| lamp / rain | lamp at h 590 on glow；rain area n on | top |
| sign | at 中心，text，size 48，color，bg | — |
| shape | items：["poly",[[x,y]..],色] ["rect",x,y,w,h,色,圆角] ["circle",x,y,r,色] ["line",[[x,y]..],宽,色] | — |
| door | 推拉双扇门：open 0–1，area，color seam | left right |

**图层**（后画的在上）：back 道具 → 人物身体 → set 遮挡物 → front 道具 → `front:true` 的人物 → 手持道具 → 手臂 → over 道具 → fx。门里的人写 `arms:"back"`。

**fx**：flash at；burst at center len r；sweat who from to；puff who at；shake from len amp（只给最重的一两下，不要每拍都震）；dim from to value；glow shapes color alpha；vignette strength；title text sub from to。

**custom.py**（组件不够才写；工程目录自动加载，改它全部重渲）。接口见 [custom.md](custom.md)，完整示例见 [custom.py](../examples/custom.py)。
```python
def coin(ctx, f, s):
    x, y = ctx.pos(s.get('at', [960, 600])); r = ctx.val(s.get('r'), 30)
    ctx.p.circle(x, y, r, '#ffca59')
PROPS = {'coin': coin}   # 另有 FX、SETS（画在人物后）、ANCHORS
```

## 5 返修（只改相关的 cue / 镜头，尽量复用缓存）
| 用户说 | 改法 |
|---|---|
| 把反转放到下一个重鼓 | `bs.py beats <工程> reveal` 看附近起音 → `music.anchor.at` 写那一秒，`music.start` 写原来的起点（timing.json 的 seg.start）锁住选段 |
| 这一下对到另一个鼓点 | `bs.py beats <工程> <cue>` → 该 cue 写 `"at": 原曲秒`（只钉它） |
| 前面三次再紧凑一点 | 三个 cue 的 pos 靠拢，必要时减小 min |
| 这里停顿一下再转头 / 先愣一下 | 加一个 hold cue（pos 在前），停顿期间把动作关键帧写成同值（或 `"hold"` 缓动），转头从下一个 cue 开始。停顿要看得出来至少 0.4–0.6 s：hold 的 min 管它和下一个 cue 的间隔；后面的 cue 必须保持原拍时就用 `"at"` 把它钉住，再把 hold 的 pos 往前挪 |
| 这个音效太响 / 太轻 | 改该 cue fx 的 dB（相对音乐），或换 sound；太多就删 |
| 换一首音乐，保留人物和故事 | `bs.py new <新目录> --from <旧工程或它的 runs/vNN> --music <新歌>`：自动去掉旧歌的秒数、速度、音量（at/start/bpm/gain），钉住的 cue 改成 pos，按新歌重排；直接 build。旧工程和旧成片都不动 |
| 镜头再夸张/猛一点 | cam 关键帧加 `"out"`、拉大 zoom 差、缩短两键距离；shake 只加在最重的一下 |
| 动作再夸张一点 | 加大幅度（lean、tilt、drop 的 h、bounce），缩短蓄力到接触的帧数；最重的一下加 burst，不要每下都加 |
| 看一下改过的那一刻 | build 的 check.jpg 会自动加入新增或改过的 cue；其他时刻用 `bs.py still <工程> <帧或 cue，如 freeze hit6+10>`（约 1 s，不出片） |
道具写在哪个镜头，like 继承它的镜头都会随它一起重渲：只在几镜里出现、会被返修的道具，写进它出现的那几镜。每次 build 在 runs/vNN 保存成片、film.json 副本、timing.json（每个 cue 落在哪、依据是起音/推算拍/收住/剧情时间）。
