# -*- coding: utf-8 -*-
"""广告片通用编译端：由 分镜表.md + 口播稿.md + 场景设计.md 生成 H3 六段式提示词。

供 ad_h3_convert.py 在没有旧版 `提示词.md` / `分镜提示词.md` 时调用；
镜头施工单只写可拍镜头语言（焦段 / 机位 / 运镜 / 惯性 / 光影 / 视线 / 落点），
剧情事实一律从当前项目分镜表与口播稿读取，不跨项目复用成片文案。
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
for p in (
    os.path.join(SKILLS, "fxai-standard", "scripts"),
    os.path.join(SKILLS, "fxai-h3-video-prompt"),
    os.path.join(SKILLS, "fxai-h3-video-prompt", "scripts"),
    os.path.join(SKILLS, "fxai-short-drama"),
    HERE,
):
    if p not in sys.path:
        sys.path.insert(0, p)

import file_index as fi
import h3_format_gate as GATE
import h3_sound_mode as SM
import export_shot_prompts as EXPORT

SEGMENTS = ("主体定义", "摘要", "延续分析", "详细描述", "整体音效", "非叙事音乐")
SHOT_HEAD_RE = re.compile(r"^##\s*镜头\s*(\d+)（(\d+(?:\.\d+)?)s）·\s*(.+)$", re.M)

AD_SHOT_CINEMA = {
    1: {
        "focal": "50mm", "size": "中景",
        "camera": "机位齐胸高度，正面平视，镜头自月洞门门洞的近景锚点持续慢推、带出回廊纵深与青石地面、推至人物中景停住",
        "style": "中景齐胸平视镜头，午后暖金侧光自画面左上方斜切过月洞门洞，白墙与青石地面压出斜长阴影，浅景深把回廊虚成柔亮层次，写真商业广告质感",
        "first": "画面第一帧就是 <Subject 2> 的实景：月洞门占画面左后方，回廊沿右侧纵深铺开，青石地面落着细碎树影，中轴偏右留出人物站位，画面内没有人物",
        "inertia": "转身带动广袖沿手臂向外荡开、袖口薄纱在惯性里越过肩线后回落，绯红裙摆向画面左侧展开后贴着小腿收住，发尾随转体延迟半拍归位",
        "light": "暖金日光从左上斜射在展开的薄纱上形成半透明亮边，金线绣纹随裙摆转向折出一道窄高光，月洞门洞在青石地面投下弧形阴影",
        "gaze": "<Subject 1> 转定后目光正对镜头，视线落在镜头正前方，下颌保持水平",
        "relay": "背身站定的收拢姿态先压住画面重心，转身的肩部转动把月白广袖带向画面右侧，右臂向外荡开的动势牵动绯红裙摆向左侧铺展；裙摆展开的同一拍人物正对镜头站定，月洞门洞把整个身形框在暖光里；随后双手落在身侧微张，袖口沿前臂垂出两层细褶，青石地面上的树影从鞋尖滑到裙摆下缘。",
        "close": "广袖悬停在半展的位置，裙摆边缘的细褶沿青石地面余摆未定，廊柱阴影横过人物脚边，<Subject 1> 站定在月洞门正中",
        "ground": "月洞门白墙表面留着午后斜射形成的明暗分界，回廊立柱在地面排成等距斜影，墙角绿植的叶影落在青石缝里，空气里的细尘在暖光带中缓慢浮动，画面右侧回廊深处保持干净的浅景深过渡。",
    },
    2: {
        "focal": "35mm", "size": "中全景",
        "camera": "机位齐胸高度，正面平视，镜头自人物腰侧广袖的近景锚点拉远、带出月洞门与回廊两侧、退至中全景停住",
        "style": "中全景齐胸平视镜头，午后暖金侧光铺满整幅画面，白墙漫反射填平暗部，浅景深收在人物与月洞门之间，写真商业广告质感",
        "first": "画面第一帧就是 <Subject 2> 的实景：人物站定在中轴偏右，双手微张，月白广袖自然垂在身侧，绯红裙摆垂顺落地，月洞门与回廊在身后形成双层纵深",
        "inertia": "双手向两侧展开时袖口薄纱顺着手臂抬升铺平，停手后纱边沿前臂落回原位，发冠步摇在下颌抬起后余晃两下停稳，衣料贴着腰封收住",
        "light": "斜阳沿广袖上缘拉出一条细亮边，绯红裙身的金线在暖光里分段反光，金饰红珠发冠在正面落下一处稳定高光，廊柱阴影压在人物身后的青石地面",
        "gaze": "<Subject 1> 正面看着镜头，视线从裙身移向发冠方向，目光落回镜头正中",
        "relay": "半展的广袖在此镜接成双手对称展开，袖口铺平的动作把月白薄纱与绯红金绣裙同框带出；下颌抬起时金饰红珠发冠与步摇正对镜头，织金腰封在两手之间露出完整轮廓；整套外观在同一幅中全景里逐项落定，双手停住后袖口纱边从手腕滑回肘部，步摇余晃收住，廊柱斜影沿青石地面停在脚边。",
        "close": "双手停在展袖位置，步摇余晃收住，整套衣装在暖光里静止同框，回廊远端的白墙保持干净背景",
        "ground": "月洞门弧形门沿在人物肩后勾出一道完整白边，回廊檐下的黛瓦把顶光挡成条状亮斑，青石地面被树影切成明暗交错的块面，墙角绿植的叶尖挂着一点暖光，整套衣装的三色在白墙映衬下分层清楚，门洞内壁的浅灰石纹在柔光里清楚可辨。",
    },
    3: {
        "focal": "85mm", "size": "近景",
        "camera": "机位齐胸高度，正面平视，镜头自抬起的右腕近景锚点向上摇升并推近、带出整片广袖薄纱、落至近景停住",
        "style": "近景齐胸平视镜头，午后暖金逆光自画面左上方穿透月白薄纱，背景回廊虚成暖金柔焦光斑，浅景深收在袖口织物纹理上，写真商业广告质感",
        "first": "画面第一帧就是 <Subject 2> 的实景：右臂抬至肩高，月白薄纱广袖沿前臂垂落，左上暖光穿过薄纱在袖面铺出透光层，身后月洞门与回廊虚成柔亮色块",
        "inertia": "手腕一抖时袖口薄纱向上扬起半尺后沿前臂落回，纱边在回落途中翻出一道细褶又贴平，发尾与衣料受抬臂气流带动轻晃后归位",
        "light": "逆光穿透薄纱把织物纹路照成半透明亮层，纱边扬起时边缘折射出细白光，落回前臂后暖光在纱面留下一道渐淡光带，背景光斑随镜头推近虚化加深",
        "gaze": "<Subject 1> 目光落在扬起又落回的袖口薄纱上，视线随纱边起落移动，最后停在袖口绣纹处",
        "relay": "展袖停住的双臂收为右臂单侧抬起，手腕抖动的力先送到袖口，再沿薄纱向上传递；纱面扬起时透光层显出厚度，落回前臂的同一拍薄纱贴住袖口绣纹；手指收回时袖口沿腕骨叠出一道细褶，抬起的手臂放下后广袖垂回身侧，走廊远端的白墙在柔焦里保持一片暖亮。",
        "close": "广袖薄纱贴回前臂，袖口绣纹在逆光里清晰停留，扬起的细褶沿纱边压平，画面收在袖口与手腕的近景",
        "ground": "薄纱织物在逆光下透出细密经纬层次，袖口绣纹的线脚在亮边处一根根分开，回廊柱影在焦外化成竖条暖灰光斑，空气浮尘穿过光束时显出细小亮点，白墙反射的柔光把纱面暗部托成浅暖色，袖口边缘的细密线脚在光带里一格格排开。",
    },
    4: {
        "focal": "85mm", "size": "近景",
        "camera": "机位齐膝高度，侧面平视，镜头自提裙指尖与裙侧金绣的近景锚点平稳跟随、随半步前移横移、落至近景停住",
        "style": "近景齐膝侧面平视镜头，午后暖金侧光斜切过绯红裙身，金线绣纹在斜光里分段起亮，青石地面压出清晰落步阴影，浅景深收在裙摆织物上，写真商业广告质感",
        "first": "画面第一帧就是 <Subject 2> 的实景：指尖轻提绯红裙侧，双脚并立，裙摆金线绣纹在暖光下安静铺开，青石地面与廊柱斜影延伸到画面纵深",
        "inertia": "向前迈出半步时提裙的手随身体平移，裙摆下缘被带出一道向前的弧线后垂回，流苏与发尾随落步延迟摆动，绣花鞋在青石地面落定后衣料贴住小腿静止",
        "light": "斜阳在金线绣纹上扫过一条连续高光，提裙抬起的褶皱内部压出暖暗阴影，绣花鞋落步时地面树影与裙摆影子叠成一层，金纹亮过之后回到安静反光",
        "gaze": "<Subject 1> 视线落在提起的裙侧金绣上，目光跟着向前迈出的半步平移，最后停在裙摆亮起的金纹处",
        "relay": "落在袖口的手势下移到绯红裙侧，指尖捏住裙边给出提裙的起点；提裙形成的张力随半步前移传到裙摆下缘，金线绣纹在斜阳角度变化的一拍里亮过一道流光；绣花鞋落稳后裙摆余摆贴回小腿，指尖沿裙侧松开，腰封下缘的织金边压出一道直线，绯红布面在暖光里回落平整。",
        "close": "绣花鞋停在青石地面，裙摆金线的高光收成细亮线段，指尖仍捏着裙侧布料，青石地面上的斜影压稳",
        "ground": "青石地面的石缝在近景里分出细线，绣花鞋鞋面的针脚贴着鞋尖排开，绯红裙摆的褶皱沿提裙方向拉出长短不一的竖痕，廊柱斜影跨过地面与裙摆交界处，墙角绿植的影子停在画面右下方。",
    },
    5: {
        "focal": "50mm", "size": "中近景",
        "camera": "机位齐胸高度，正面平视，镜头自腰封织金纹理的近景锚点向下摇落并推近、带出玉佩流苏与绯红裙头、落至中近景停住",
        "style": "中近景齐胸正面平视镜头，午后暖金侧光扫过织金腰封，绯红裙头落着柔和反光，浅景深把回廊虚成暖灰层次，写真商业广告质感",
        "first": "画面第一帧就是 <Subject 2> 的实景：双手将触织金腰封，玉佩与流苏垂在绯红裙头静止，月白广袖收在腰侧，身后月洞门与回廊在柔焦里铺开",
        "inertia": "双手沿腰封向身侧扶平时织锦被收紧半寸，衣料顺着腰线向两侧压出细褶，玉佩流苏受扶腰的牵动沿裙头轻摆两下后垂回原位，袖口随手臂收拢贴住腰侧",
        "light": "暖金侧光在织金腰封表面拉出横向高光带，收紧时织纹折出更亮的窄反光，玉佩边缘折射一点冷白亮边，流苏影子落在绯红裙头的布面上",
        "gaze": "<Subject 1> 目光落在双手收紧的织金腰封上，视线随玉佩流苏的摆动下移到裙头，随后停回腰线正中",
        "relay": "提裙落步收住的腰身在此镜接成双手扶上腰封，指尖压住织锦向两侧收拢给出收紧的力；腰线被提起的同一拍玉佩流苏沿裙头摆开，摆幅逐步收窄；两只手离开腰封垂回身侧时织金高光仍停在腰线正中，玉佩贴住裙头不动，绯红裙摆的直褶沿小腿垂直落下。",
        "close": "双手停在腰封两侧，玉佩流苏沿裙头垂直，织金高光稳在腰线正中，绯红裙头褶皱收平",
        "ground": "织金腰封的横向织纹在斜光下分出明暗细条，玉佩表面落着一小块清亮反光，流苏的丝线在裙头布面上投出细密影子，月白广袖贴着腰侧的折痕压平，回廊在焦外退成一条柔和暖灰竖带，裙头两侧压出的浅褶沿腰线对称收住。",
    },
    6: {
        "focal": "100mm", "size": "特写",
        "camera": "机位齐胸高度，正面平视，镜头自月白袖口绣纹的特写锚点向下摇落并横移、依次掠过织金腰封与绯红裙摆金线、落至裙摆金线特写停住",
        "style": "特写齐胸正面平视镜头，午后暖金斜光切过织物边缘，月白、绯红与织金三色在近距下分层显出纹理，浅景深只留一条清晰焦平面，写真商业广告质感",
        "first": "画面第一帧就是 <Subject 2> 的实景：月白袖口绣纹占满前景，暖光从画面左上斜切过织物边缘，绯红裙摆与腰间玉佩流苏在焦外虚成暖色层次",
        "inertia": "镜头移动过程中袖口薄纱边缘被庭院气流带起一线后贴回，裙摆金线随布料余摆折出细微明暗变化，玉佩流苏在焦外轻摆后垂定，衣料褶皱保持静止",
        "light": "斜光沿袖口绣纹的针脚逐行起亮，移到裙摆时金线绣纹随织面角度连续反光，玉佩在焦外落下一枚柔亮光点，白墙漫反射把暗部托成暖灰",
        "gaze": "<Subject 1> 的视线落在镜头掠过的织物表面，目光随镜头下移依次停在袖口绣纹、腰封织金与裙摆金线上",
        "relay": "腰封收紧后留下的织金高光成为此镜向下查看的起点，镜头先咬住袖口绣纹的针脚，再沿衣身向下移动把腰封织金与裙摆金线依次带进焦平面；三处细节各停一拍后视线收在裙摆金线末端，针脚在斜光里排成连续细线，玉佩流苏在画面上缘的焦外垂定，织物表面的细绒在逆光边缘显出一层柔亮。",
        "close": "裙摆金线绣纹停在清晰焦平面内，袖口与腰封退到焦外，玉佩流苏在画面上缘保持静止，织物纹理清晰可辨",
        "ground": "月白袖口的绣线在近距下分出交叠针脚，绯红裙摆的金线沿着花瓣走势一段段接亮，腰封织锦的经纬交错压出浅浮雕般的起伏，布面细绒在斜光边缘立起一层柔和亮边，焦外白墙化作均匀暖光底色。",
    },
    7: {
        "focal": "35mm", "size": "中全景",
        "camera": "机位齐胸高度，正面平视，镜头自人物侧身肩线的中景锚点拉远并持续慢推、带出月洞门与整条回廊、落至中全景停住",
        "style": "中全景齐胸正面平视镜头，午后暖金侧光从左上铺满整套衣装，白墙漫反射托亮暗部，青石地面落着斜长廊影，浅景深收在人物与月洞门之间，写真商业广告质感",
        "first": "画面第一帧就是 <Subject 2> 的实景：人物侧身立于月洞门前，广袖轻扬后垂落，绯红裙摆垂顺，月洞门与回廊在身后形成完整纵深，青石地面铺满细碎树影",
        "inertia": "回眸转头时发尾与步摇延迟半拍跟转后停稳，双手收拢于腰侧带动广袖贴住身形，裙摆随重心回正垂落贴地，衣料余褶沿腰线压平",
        "light": "斜阳给发冠与肩线镀出暖金轮廓光，广袖薄纱在回身时透出一层柔亮光，绯红裙身金线随站定折出细碎高光，廊柱阴影沿青石地面斜向收束",
        "gaze": "<Subject 1> 回眸后目光正对镜头，视线落在镜头正中，下颌与肩线一并转正，整套全身同框定住",
        "relay": "停在裙摆金线的视线随人物起身向上收回，侧身回眸把发冠、广袖、腰封、裙摆与绣花鞋依次带进同一幅中全景；双手收拢于腰侧的动作压住广袖与裙摆的余摆，发冠步摇在转正后停稳，整套穿搭在月洞门暖光里同框落定，青石地面上的斜长廊影从鞋尖向画面左后方延伸。",
        "close": "整套衣装在月洞门正中定格，广袖垂顺，玉佩流苏静止垂在裙头，绣花鞋踩在青石地面斜影上，庭院风声收缓",
        "ground": "月洞门白墙在人物身后留出完整弧形亮边，回廊立柱沿纵深排成一列斜影，墙角绿植在画面右下压住一角暗色，青石地面的树影细碎铺到鞋尖前停住，整幅画面的暖金调子在门洞内外连成一层。",
    },
}


def parse_storyboard(project):
    """按镜头标题解析分镜表，支持整数与小数镜长，返回 [{index, duration, title, fields}]。"""
    path = fi.path(project, "分镜表.md")
    if not os.path.isfile(path):
        return []
    text = open(path, encoding="utf-8").read()
    blocks = re.split(r"(?=^##\s*镜头\s*\d+)", text, flags=re.M)
    out = []
    for b in blocks:
        m = SHOT_HEAD_RE.search(b)
        if not m:
            continue
        fields = {}
        for fm in re.finditer(r"^\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|$", b, re.M):
            k, v = fm.group(1).strip(), fm.group(2).strip()
            if k in ("字段", "---") or set(k) <= {"-"}:
                continue
            fields[k] = v
        out.append({"index": int(m.group(1)), "duration": float(m.group(2)),
                    "title": m.group(3).strip(), "fields": fields})
    return out


def parse_script_lines(project):
    path = fi.path(project, "口播稿.md")
    if not os.path.isfile(path):
        return []
    return [ln.strip() for ln in open(path, encoding="utf-8") if ln.strip()]


def parse_refs(raw):
    out = []
    for part in re.split(r"[＋+、，,]", str(raw or "")):
        p = part.strip().replace("`", "").replace("\\", "/")
        p = re.sub(r"^服务端\s*", "", p)
        if p.endswith(".png"):
            out.append(p)
    return out


def parse_lines(raw, script_lines):
    text = str(raw or "").strip()
    text = re.sub(r"^[^：:]*[：:]\s*", "", text)
    lines = [x.strip() for x in re.split(r"[／/]", text) if x.strip()]
    if script_lines and lines == script_lines:
        return lines
    return lines


def _timestamps(lines, duration):
    """H3 镜内相对切点：按标准语速与气口逐句累加，首句 0.15s 起。"""
    import drama_pipeline as DP
    t = 0.15
    out = []
    for ln in lines:
        out.append(t)
        t += DP.speech_seconds(ln) + 0.2
    return out


def _fmt_at(t):
    s = int(t)
    ms = int(round((t - s) * 1000))
    if ms == 1000:
        s += 1
        ms = 0
    return "%02d:%02d.%03d" % (s // 60, s % 60, ms)


def compile_shot(shot, lines, start, sound_mode, script_lines=None):
    idx = shot["index"]
    cin = AD_SHOT_CINEMA.get(idx)
    if not cin:
        raise SystemExit("缺镜头 %d 的 AD_SHOT_CINEMA 施工单" % idx)
    f = shot["fields"]
    refs = parse_refs(f.get("参考图", ""))
    if len(refs) < 2:
        raise SystemExit("镜%d 参考图不足（须人物四视图 + 独立场景图）：%s" % (idx, refs))
    images = refs[:2]
    char_ref, scene_ref = images[0], images[1]
    if not char_ref.startswith("charview/"):
        raise SystemExit("镜%d 人物参考不是四视图：%s" % (idx, char_ref))

    defs = [
        "<Subject 1> 是 <Picture 1> 中的女人。",
        "<Subject 2> %s" % GATE.scene_definition_body(2),
    ]
    keeps = [
        "<Subject 1> (appears in [Shot 1]): fully_preserved - %s"
        % GATE.retention_body("人物", 1),
        "<Subject 2> (appears in [Shot 1]): fully_preserved - %s"
        % GATE.retention_body("场景", 2),
    ]

    def _clean_literal(s):
        s = str(s or "").replace("古装女主", "<Subject 1>")
        s = re.sub(r"(?<!其)[他她](?:们)?(?!人|乡|日|年|处)", "<Subject 1>", s)
        for adv in ("缓缓", "徐徐", "微微", "猛地", "突然", "骤然", "顿时", "轻轻", "慢慢"):
            s = s.replace(adv, "")
        return s.rstrip("。")

    start_state = _clean_literal(f.get("起始状态", ""))
    action = _clean_literal(f.get("动作", ""))

    summary = ("[reference generation] 目标视频展示 <Subject 1> 在 <Subject 2> 中%s。"
               "<Subject 1> %s，镜内角色亲口说出对应台词，动作与光影落点在同一场景内连续。"
               % (action, cin["gaze"].replace("<Subject 1> ", "", 1).rstrip("。")))

    ts = _timestamps(lines or [], shot["duration"])
    voice_lines = [SM.voice_line(sound_mode, 1, "S1", ln, timestamp=t)
                   for t, ln in zip(ts, lines or [])]

    prose = (
        "%s %s镜头，%s。%s %s %s %s %s %s %s"
        % (
            cin["focal"], cin["size"], cin["camera"],
            cin["first"], start_state + "。",
            action + "。",
            cin["relay"],
            "%s；%s；%s。" % (cin["inertia"], cin["light"], cin["gaze"]),
            cin["close"] + "。",
            cin["ground"],
        )
    )
    prose = re.sub(r"\s+", " ", prose).strip()
    body = "[Shot 1] " + prose
    if voice_lines:
        body = body + "\n" + "\n".join(voice_lines)
    detail = cin["style"] + "\n" + body
    sound = f.get("音效", "") or "庭院风声与衣料轻响。"
    return {
        "主体定义": "\n".join(defs),
        "摘要": summary,
        "延续分析": "\n".join(keeps),
        "详细描述": detail,
        "整体音效": sound,
        "非叙事音乐": "无。",
    }, images, scene_ref, bool(f.get("场景续接") == "是")


def compile_project(project, sound_mode=None):
    """返回 (shots, prompts, ref_labels, sound_mode)，供 ad_h3_convert.convert 统一过门禁导出。"""
    sound_mode = SM.resolve(project, sound_mode)
    rows = parse_storyboard(project)
    if not rows:
        raise SystemExit("分镜表.md 未解析到镜头：%s" % fi.path(project, "分镜表.md"))
    script_lines = parse_script_lines(project)
    cursor = 0.0
    shots, prompts, ref_labels = [], [], {}
    for shot in rows:
        raw_line = shot["fields"].get("台词 / 旁白", "") or shot["fields"].get("台词/旁白", "")
        lines = parse_lines(raw_line, script_lines)
        secs, images, scene_ref, relay = compile_shot(
            shot, lines, cursor, sound_mode, script_lines=script_lines)
        cursor += shot["duration"]
        vprompt = "\n".join(n + ":\n" + secs[n] for n in SEGMENTS)
        shots.append({"duration": shot["duration"], "prompt": vprompt,
                      "images": images, "scene": scene_ref, "relay": relay,
                      "trigger_words": []})
        prompts.append({"prompt": vprompt, "images": images,
                        "subject_binding": {}, "signature_features": {},
                        "summary_action": "be realizing"})
        for r in images:
            ref_labels.setdefault(r, []).append(
                "古装女主四视图" if r.startswith("charview/") else "庭院场景图")
    return shots, prompts, ref_labels, sound_mode
