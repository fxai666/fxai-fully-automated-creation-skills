import argparse
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS = os.path.dirname(os.path.dirname(HERE))
for p in (
    os.path.join(SKILLS, "fxai-standard", "scripts"),
    os.path.join(SKILLS, "fxai-common"),
    os.path.join(SKILLS, "fxai-h3-video-prompt"),
    os.path.join(SKILLS, "fxai-h3-video-prompt", "scripts"),
    os.path.join(HERE),
):
    if p not in sys.path:
        sys.path.insert(0, p)

import file_index as fi
import ad_file_names as FN
import h3_format_gate as GATE
import h3_sound_mode as SM
import relay_plan as RELAY

_vis = os.path.join(SKILLS, "fxai-ad-visual-design", "scripts")
if _vis not in sys.path:
    sys.path.insert(0, _vis)
import ad_visual_chain as ADVIS

_drama = os.path.join(SKILLS, "fxai-short-drama")
if _drama not in sys.path:
    sys.path.insert(0, _drama)
import export_shot_prompts as EXPORT
import drama_pipeline as DP

HERO_NAMES = {"charview/fengxi_heroine.png": "凤希"}

ROLE_NAMES = {
    "charview/fengxi_heroine.png": "凤希",
    "charview/robot_heroine.png": "机器人女主",
    "charview/alien_heroine.png": "外星人女主",
    "charview/elf_heroine.png": "精灵女主",
    "charview/angel_heroine.png": "天使女主",
    "charview/angel_roundneck.png": "圆领圣衣天使",
    "charview/angel_corset.png": "羽纹胸衣天使",
    "charview/witch_heroine.png": "魔女女主",
    "charview/fox_heroine.png": "九尾妖狐女主",
    "charview/mermaid_heroine.png": "人鱼公主女主",
    "charview/elite_heroine.png": "职场精英女主",
    "charview/ice_heroine.png": "冰雪女王女主",
    "charview/maid_heroine.png": "女仆管家女主",
    "charview/catgirl_heroine.png": "猫娘女主",
    "charview/bunny_heroine.png": "兔娘女主",
    "charview/magical_heroine.png": "魔法少女女主",
    "charview/nurse_heroine.png": "护士女主",
}

FEATURES = {
    "charview/robot_heroine.png": "机械机体",
    "charview/catgirl_heroine.png": "猫耳",
    "charview/bunny_heroine.png": "兔耳",
    "charview/mermaid_heroine.png": "鱼尾",
    "charview/fox_heroine.png": "九条狐尾",
    "charview/elf_heroine.png": "带翅膀",
    "charview/angel_heroine.png": "巨大舒展的羽毛翅膀",
    "charview/angel_roundneck.png": "巨大舒展的羽毛翅膀",
    "charview/angel_corset.png": "巨大舒展的羽毛翅膀",
}

# 10 册「详细度八要素」逐镜施工单：焦段 / 机位+运镜起止 / 景别 / 风格句 / 首帧实景 /
# 附属物惯性 / 光影质感 / 视线神态落点。原画面镜的描述内容逐字保留，本表只在其前后补齐
# 可拍镜头要素（H3 02 / 03 / 10 册共用口径，不另起章节、不删原画面内容）。
SHOT_CINEMA = {
    1: {
        "focal": "50mm", "size": "中景",
        "camera": "机位齐胸高度，正面，镜头自桌面稿纸与指尖的近景锚点持续慢推、带出桌角熄屏黑屏的倒影、推至中景停住",
        "style": "写实商业广告质感，深夜冷白顶光压低环境照度，桌面与屏幕边缘拉出一道细冷高光，浅景深把背景虚成柔暗灰蓝",
        "first": "<Subject 1> 坐在办公桌前的椅子上、右手握着铅笔停在稿纸上、白色马克杯搁在桌角没有一丝热气",
        "inertia": "抬手揉眉心时袖口顺着前臂向肘部滑落半寸、肩头衣料随肩膀下沉回弹，停手后衣摆贴着椅面静止",
        "light": "冷白显示器光从正面铺在稿纸与指节上，转头时屏幕边缘的冷光沿黑屏表面滑过，把倒影轮廓压得更暗",
        "gaze": "<Subject 1> 两眼盯着黑屏里倒影的脸，倒影嘴角平直、眼神没有焦点，画面停在隔屏相对的一瞬",
    },
    2: {
        "focal": "35mm", "size": "中全景",
        "camera": "机位齐胸高度，正面，镜头自屏面手掌贴合的近景锚点侧移跟拍、随人物被拉进长廊带出纵深门扉、退至中全景停住",
        "style": "写实商业广告质感，长廊暖金侧光与屏面冷白残光在镜面石材上分成两段色温，前景屏面带水波状折射、纵深柔焦",
        "first": "<Subject 1> 与熄屏黑屏里的倒影隔屏相对、倒影的右手掌贴在屏面内侧",
        "inertia": "穿出屏面的瞬间外套下摆带起一道向后甩的水纹，落步时衣摆与发尾随身体前冲延迟摆动、停住后才垂回",
        "light": "屏面闭合时冷白反光沿水面收拢，两侧拱门溢出的暖金光带在地面拉成长条光斑，披肩时门光扫过肩线",
        "gaze": "<Subject 1> 看着倒影伸来的手，落地后转头看着身侧半步的 <Subject 2>，两人一同朝向长廊深处",
    },
    3: {
        "focal": "28mm", "size": "全景",
        "camera": "机位齐胸高度，正面，镜头自长廊近端持续慢推、随红点凝结与纸片化蝶带出两侧门扉、推至全景停住",
        "style": "写实商业广告质感，暖金门光沿长廊纵深逐层递进，冰晶冷蓝高光与纸蝶火点的橙红形成三段冷暖对照，中景深保留纵深",
        "first": "<Subject 1> 站在长廊中央肩披外套、<Subject 2> 侧身挡在其身前、长廊尽头悬着一枚闪烁红点",
        "inertia": "抬手虚握时外套下摆随肩部转动轻摆，纸片被点起后衣角与发尾受上扬气流牵引向上轻扬、落下时缓慢归位",
        "light": "冰晶从红点外围一圈圈凝出并折射冷蓝光，火苗窜起后散成带橙红火星的蝶翼，光点沿长廊向上铺开",
        "gaze": "<Subject 1> 先盯着长廊尽头的红点，落幅时低头看着自己松开的手掌，指尖轻颤、嘴角松开",
    },
    4: {
        "focal": "50mm", "size": "中景",
        "camera": "机位齐胸高度，正面，镜头自膝头手掌与创可贴的近景锚点持续慢推、带出壁炉暖光与茶几热茶、推至中景停住",
        "style": "写实商业广告质感，壁炉暖橙侧逆光描出人物肩线与杯口蒸汽，室内柔光填平暗部，浅景深把炉火压成柔和光斑",
        "first": "<Subject 1> 坐在壁炉前的单人沙发上、摊开的手掌搁在膝头、食指上有一道细口",
        "inertia": "按平创可贴时袖口随手腕下压向掌根收拢半寸，接杯时肩头衣料随双手合拢微微绷紧、落座后回松",
        "light": "炉火暖光在创可贴边缘与茶杯釉面各落一处高光，热气穿过逆光形成细白蒸汽带并在指间散开",
        "gaze": "<Subject 1> 低头看着食指上被按平的创可贴，随后抬眼看着掌心里冒着热气的茶杯，指尖放松",
    },
    5: {
        "focal": "35mm", "size": "全景",
        "camera": "机位齐胸高度，正面，镜头自手腕发圈的近景锚点向上摇升并拉远、带出地毯四周三人动作、落至全景停住",
        "style": "写实商业广告质感，壁炉暖光打亮地毯绒面与星屑微粒，星杖挥出时在空气中留下一道细亮轨迹，中景深保留全屋层次",
        "first": "<Subject 1> 捧着茶杯坐在羊羔绒地毯上、手腕套着一根旧发圈、<Subject 2> 蹲在其手边",
        "inertia": "发圈弹上猫耳根时耳尖与发尾随晃动延迟弹回，星杖挥动带起袖口与裙摆同向轻甩、星屑落下后衣料归位",
        "light": "星屑从杖尖洒出后在暖光里逐粒亮起，落在肩头和发梢形成细碎高光，屋内暖光随笑声明亮一档",
        "gaze": "<Subject 1> 看着 <Subject 2> 耳朵上弹住的发圈，再看向掌心里的水果糖，最后与三人一同笑开",
    },
    6: {
        "focal": "28mm", "size": "全景",
        "camera": "机位齐胸高度，正面，镜头自脚踝浅浪的近景锚点横向漂移、随弧形浪头与流萤升起带出穹顶星海、拉至全景停住",
        "style": "写实商业广告质感，穹顶星光冷蓝顶光与浅浪折射碎光叠成水色层次，流萤带柔边暖黄光晕，中景深保留水面与礁石视差",
        "first": "<Subject 1> 站在浅浪里、水漫过脚踝、水面映着穹顶星光",
        "inertia": "浅浪绕到脚边时衣摆顺着水势向外侧轻扬，九条尾巴横扫后尾尖延迟回摆、带起的水珠落回浪面",
        "light": "弧形浪头沿手臂滑出时边缘折射出细碎银白光，白沫在脚边散开，流萤自裙后升起在水面拖出成片暖黄倒影",
        "gaze": "<Subject 1> 先低头看着脚边碎开的白沫，落幅时仰起头盯着漫天浮动的光点",
    },
    7: {
        "focal": "35mm", "size": "全景",
        "camera": "机位齐胸高度，正面，镜头自光柱下 <Subject 1> 抬手的近景锚点持续慢拉、随羽翼展开带出身后群像与卡片阵列、拉至全景停住",
        "style": "写实商业广告质感，穹顶暖白光柱从上方垂直压落形成强逆光，羽翼边缘透出细亮轮廓光，卡片柔光在浅滩水面拉出倒影",
        "first": "<Subject 1> 站在穹顶中央垂落的暖白光柱下的浅滩上、身后四位羽翼角色一字排开",
        "inertia": "羽翼同时展开时白羽与光尘从翼尖层层抖落，随气流斜飘到肩头与发梢，卡片旋转带起的光尘按远近延迟沉降",
        "light": "逆光把羽片边缘镀成暖白，白羽与光尘在光柱里缓慢闪亮，被点亮的卡片从中心向外溢出柔光并照到指尖",
        "gaze": "<Subject 1> 抬眼看着身后展开的羽翼，再低头盯着指尖前方被点亮的那张卡片，嘴角松聚",
    },
    8: {
        "focal": "35mm", "size": "全景",
        "camera": "机位齐胸高度，正面，镜头自星幕边缘双手的近景锚点侧移跟拍、随星幕拨开带出门后暖光通道、退至全景停住",
        "style": "写实商业广告质感，星门青蓝环形光与通道尽头暖金光在半透明星幕上交汇，景深由近处星幕渐变到远处暖光",
        "first": "<Subject 1> 站在环形星门前、手垂在身侧、食指上贴着创可贴、门前垂着一片半透明星幕",
        "inertia": "星幕被拨向两侧时幕边细碎星尘沿手势延迟滑落，十指扣紧时两人袖口随手臂抬落轻收、衣摆垂稳",
        "light": "星幕像帘子滑开后青蓝光沿门框铺展，通道暖光从门后漫到交握的指节上，创可贴边缘被暖光照出细边",
        "gaze": "<Subject 1> 看着从星门另一侧走近的 <Subject 3>，扣手后两人一同盯着门后暖光通道",
    },
    9: {
        "focal": "40mm", "size": "中全景",
        "camera": "机位齐胸高度，正面，镜头自桌面抬起脸与创可贴的近景锚点向上摇升并持续慢拉、随卡片与光块汇聚铺开画面、落至中全景停住",
        "style": "写实商业广告质感，清晨暖金侧光从落地窗斜切进来在肩头镀出暖边，空气浮尘与发光画框形成柔和高光，浅景深收在人物与画框",
        "first": "<Subject 1> 趴在工位桌面上、清晨暖金晨光从落地窗照进来、食指上的创可贴仍在",
        "inertia": "坐直时肩头衣料随脊背立起向上轻提，双手落键时袖口顺前臂滑向腕部，画框展开时发尾被暖光气流轻带",
        "light": "暖金晨光沿桌面铺到键盘，卡片与场景光块汇聚时边缘亮起柔白光，画框向两侧展开后暖光铺满整幅画面",
        "gaze": "<Subject 1> 睁眼后低头看着食指上边角起翘的创可贴，坐直后盯着桌面上方汇聚成的发光画框",
    },
}


# 10 册「起 → 过程 → 收 + 因果接力链」逐镜补写：上一拍的可见结果成为下一拍的动因，
# 每个元素出场带当下质感与可见影响，收尾给可见落点 / 动势，不写空话与情绪标签。
SHOT_RELAY = {
    1: ("铅笔放平后指节松开带出肩膀下沉，肩膀下沉的动势引向抬手按眉心；按眉心的压力让 <Subject 1> 转头，"
        "转头动作把桌边熄屏黑屏带进取景，黑屏表面随即映出静止倒影；桌面冷光与黑屏反光沿同一条水平线收束，"
        "倒影食指的细口在暗光里留下清晰轮廓。"),
    2: ("倒影贴在屏面内侧的手掌先压出一道细水纹，水纹扩散的位置正好是五指穿出屏面的起点；穿出的手握住 "
        "<Subject 1> 的右手后，拉力沿手臂传到肩背，把整个人带进 <Subject 3> 纵深，屏面在其身后像水面合拢；"
        "合拢的水波反光照亮侧门门扉，<Subject 2> 借这道光走出并迎上前，外套落肩的重量压住 <Subject 1> 的双肩，"
        "两人面向长廊深处站定。"),
    3: ("<Subject 5> 尽头红点的闪烁先牵引 <Subject 3> 抬手虚握，握拳的收势在红点外围凝出第一圈冰晶，"
        "冰晶加厚后红点不再闪动；红点静止的同一拍 <Subject 4> 转身翻腕，腕部带动地面纸片同时起火，"
        "火苗往上散开化作蝶翼，蝶翼掠过 <Subject 2> 肩侧把 <Subject 1> 的视线引向抬起的手掌；"
        "指尖轻颤落在同一帧。"),
    4: ("<Subject 2> 指腹托住 <Subject 1> 的指尖，先把创可贴对正细口再沿边缘压平，压平的动作带出 <Subject 3> "
        "捧杯上前；茶杯落进 <Subject 1> 另一只掌心时，杯壁热气随手臂抬升在逆光里散成细白蒸汽，"
        "蒸汽掠过食指上的创可贴把炉火暖光聚成一处亮点；<Subject 2> 收手直身与 <Subject 3> 回茶几旁同时收束，"
        "<Subject 1> 双手捧杯坐定。"),
    5: ("<Subject 1> 捧杯坐定后露出的旧发圈是这一镜的起点，<Subject 2> 两指勾住发圈朝猫耳一带，"
        "发圈弹回的力让耳尖与发尾跟着轻晃；耳尖晃动的动势引来 <Subject 3> 蹲下把水果糖放进摊开的掌心，"
        "指尖按压掌心的轻响又带出 <Subject 4> 挥动星杖；杖尖洒出的星屑沿三人肩头逐粒落定，"
        "落在发梢的星屑在暖光里闪出细碎亮点。"),
    6: ("<Subject 2> 鱼尾在水下轻摆推出第一道弧形浅浪，浪头沿手臂方向滑出并绕到 <Subject 1> 脚边碎成白沫，"
        "白沫扩散的边界正好是 <Subject 3> 跃上礁石的时刻；九条尾巴横扫带起成片流萤，"
        "流萤从裙后升起后在浅浪水面拖出成片暖黄倒影，每一粒光点在水面都带一圈细波纹，倒影随波轻晃把 "
        "<Subject 1> 的视线从脚边引向穹顶；仰头望光点的姿态落在漫天流萤与水面星光叠成的一层柔光里。"),
    7: ("<Subject 6> 光柱自上而下压在 <Subject 1> 肩头，光斑落定的位置触发身后四位羽翼角色同时展翼；"
        "翼尖抖落的白羽与光尘顺着光柱斜飘到肩头发梢，飘落的轨迹把悬浮卡片阵列带进画面；"
        "卡片绕光柱旋转时表面浮出四视图柔光轮廓，轮廓对齐 <Subject 1> 抬起的食指，指尖轻点的一瞬"
        "卡片从中心亮起、光沿边缘溢出并照亮指尖，白羽仍在光柱里持续飘落。"),
    8: ("<Subject 4> 门内旋转的星海先压出一片半透明星幕，<Subject 2> 十指插进星幕边缘向两侧拨开，"
        "星幕滑向两边时带起的星尘沿手势落定，门后暖光通道随之露出；通道暖光把 <Subject 1> 贴在食指上的"
        "创可贴照出细边，也引来 <Subject 3> 从星门另一侧走近并站到其面前；五指从指缝穿过、掌心贴掌心后"
        "十指扣紧，创可贴正压在交握的指节之间，星门青蓝光环在两人身后收成一圈细光。"),
    9: ("落地窗暖金晨光先落在 <Subject 1> 肩头，肩头暖边把视线引向抬起的手与食指上起翘的创可贴；"
        "看清创可贴后坐直，双手落上键盘，指尖敲下的一行带出空气里浮起的发光卡片与场景光块；"
        "卡片与光块沿桌面滑到上方依次排列拼接，拼合的边缘亮起柔白光并汇成发光长方形画框；"
        "画框朝两侧展开把暖光铺满画面，<Subject 1> 盯着画框边缘坐稳。"),
}

# 10 册「收尾给可见落点 / 动势」逐镜补写：只写画面里停在哪一帧、哪些元素仍在动，不写导演备注。
SHOT_CLOSE = {
    1: ("黑屏冷光在桌面稿纸边缘拉出一条细亮分界线，<Subject 1> 的指尖离开笔杆后悬在稿纸上方半寸，"
        "倒影食指的细口在暗光里保留一处清晰轮廓；马克杯外壁的冷凝水沿杯身滑到桌面，空调出风口吹动稿纸一角掀起又落平；"
        "桌面铅笔滚过半寸后抵住稿纸折痕停稳，屏幕反光在黑屏上叠出一道细白斜边；"
        "空调出风口的气流把稿纸右下角掀起又压平，<Subject 1> 把手从桌面收回到膝上，十指交叠停住。"),
    2: ("长廊两侧门扉的暖金光带在镜面石材上拉出两条对称长斑，<Subject 1> 肩头外套的下摆仍带着落肩时的起伏，"
        "两人面向长廊深处站定；屏面合拢处最后一圈水纹沿玻璃边缘退净，门扉透出的暖光把两人影子投在石材地面上。"),
    3: ("长廊尽头被冰晶封住的红点不再闪动，蝶翼翅尖的火星沿上升轨迹逐粒熄灭，"
        "<Subject 1> 松开的手掌停在胸前、指尖余颤未消，一点暖光落在掌心；冰晶表面又凝出一层细霜，纸蝶掠过门扉光带时翅面折出暖金亮边；"
        "长廊尽头的门扉在气流里合拢半寸，<Subject 1> 的袖口随抬手动作滑回腕骨，掌心的暖光沿指缝落向地面。"),
    4: ("壁炉火光在茶杯釉面与创可贴边缘各留一点稳定高光，杯口热气绕过 <Subject 1> 指间继续上升，"
        "沙发前的两人退回各自位置、地毯绒毛被炉火照亮；杯底在茶几上压出一圈浅水痕，创可贴边缘贴着食指皮肤服平整齐；"
        "<Subject 2> 退后半步站稳，指尖从创可贴边缘收回搭在自己袖口；壁炉火苗受气流带动偏向左侧又回正。"),
    5: ("星屑继续从空中落到茶几与地毯边缘，<Subject 1> 掌心里的水果糖纸反着一点暖光，"
        "四个人笑开的姿势在全景里错落定住，发梢与肩头的星屑仍带着细亮余光；猫耳根上套住的旧发圈随着歪头轻晃，星杖尖端的余光在矮凳旁亮了一瞬；"
        "茶几上的茶杯杯口仍往上冒着细白蒸汽，<Subject 1> 空出的那只手抬起来接住一片落在指尖的星屑。"),
    6: ("浅浪退到 <Subject 1> 脚踝下方留下一圈细白沫边，穹顶星光与漫天流萤在水面叠成两层光点，"
        "仰起的脸被暖黄光点照亮、水珠沿脚背滑回浪里；礁石水线处的白沫顺着石面流下，流萤在指尖前方聚成一团又散开；"
        "水面倒影随浅浪起伏把流萤的光点拉成细长条，<Subject 1> 抬起的指尖前方有一粒流萤停在半空又向上飞走。"),
    7: ("光柱里的白羽持续斜落并在浅滩水面点出一圈圈细涟漪，被点亮的卡片停在 <Subject 1> 指尖前方一掌距离，"
        "卡片边缘柔光把五指轮廓照得清晰，四周卡片阵列仍绕光柱旋转。"),
    8: ("交握的指节停在星门圆心的正前方，创可贴贴面压在两人掌心之间，青蓝光环沿门框一圈圈向内收细，"
        "通道尽头的暖光穿过指缝落在地面。"),
    9: ("发光画框边缘在满屏暖光里稳稳停住，<Subject 1> 坐直的肩线落进窗光暖边，"
        "食指上的创可贴贴面朝上、边角起翘仍清晰可辨，键盘前的双手停在最后一击的落点上。"),
}

# 仅「内置台词 / 外置配音」两模式补写收尾细节：这两模式无 [Shot 2] 配音镜头台词，
# 详细描述字数会少约 60~120 字，按 10 册 600 字下限补齐；内置解说模式不动，保持与已提交提示词逐字一致。
SHOT_CLOSE_EXTRA = {
    2: ("<Subject 1> 抬手把外套领口向颈侧拢紧，<Subject 2> 的手收回垂在身侧，石材地面上的水纹沿门缝退净。"),
    7: ("<Subject 1> 收回指尖，掌心里落着一片白羽，光柱边缘的卡片排成两列继续旋转。"),
    8: ("<Subject 1> 的手指扣紧后停在星门圆心正前方，<Subject 3> 的另一只手垂回身侧，星尘沿门框落定。"),
}

SEGMENTS = ("主体定义", "摘要", "延续分析", "详细描述", "整体音效", "非叙事音乐")
SUB_RE = re.compile(r"^<Subject\s*(\d+)>\s*是\s*<Picture\s*(\d+)\s*>", re.M)


def _read_doc(project, logical):
    path = fi.path(project, logical)
    if not os.path.isfile(path):
        return ""
    return open(path, encoding="utf-8").read()


def _parse_old(path):
    text = open(path, encoding="utf-8").read()
    refs = {}
    for m in re.finditer(r"^\|\s*镜头\s*(\d+)\s*\|\s*([^|]+)\|", text, re.M):
        refs[int(m.group(1))] = [x.strip().strip("`") for x in m.group(2).split("、") if x.strip()]
    blocks = re.split(r"(?=^## (?:镜头|场景) \d+)", text, flags=re.M)
    out = []
    for b in blocks:
        m = re.match(r"^## (?:镜头|场景) (\d+)(?:（(\d+)s）)?", b)
        if not m:
            continue
        idx = int(m.group(1))
        secs = {}
        for name in SEGMENTS:
            sm = re.search(r"(?ms)^###\s+" + re.escape(name) + r"\s*\n\s*```text\s*\n(.*?)\n```", b)
            secs[name] = sm.group(1).strip() if sm else ""
        out.append({"index": idx, "duration": int(m.group(2)) if m.group(2) else None,
                    "refs": refs.get(idx, []), "secs": secs})
    return out


def _shot_titles(project):
    path = os.path.join(project, fi.path(project, "分镜表.md"))
    out = {}
    if os.path.isfile(path):
        for m in re.finditer(r"^## 镜头\s*(\d+)（(\d+)s）·\s*(.+)$",
                             open(path, encoding="utf-8").read(), re.M):
            out[int(m.group(1))] = (int(m.group(2)), m.group(3).strip())
    return out


def _storyboard_relays(project):
    path = os.path.join(project, fi.path(project, "分镜表.md"))
    out = {}
    if not os.path.isfile(path):
        return out
    idx = 0
    for line in open(path, encoding="utf-8"):
        m = re.match(r"^##\s*镜头\s*(\d+)", line.strip())
        if m:
            idx = int(m.group(1))
            continue
        m = re.match(r"^\|\s*(场景续接|续接|scene_relay|relay)\s*\|\s*([^|]+)\|", line.strip(), re.I)
        if m and idx:
            val = m.group(2).strip()
            out[idx] = RELAY.to_bool(val) if val else None
    return out


def _scene_labels(project):
    labels = {}
    path = os.path.join(project, fi.path(project, "场景设计.md"))
    if os.path.isfile(path):
        for m in re.finditer(r"^\|\s*(场景\s*\d+)\s*\|\s*([^|]+)\|",
                             open(path, encoding="utf-8").read(), re.M):
            labels[m.group(1).strip()] = m.group(2).strip()
    return labels


def _ref_label(ref, scene_labels):
    r = str(ref or "").strip().replace("\\", "/")
    if r in HERO_NAMES:
        return HERO_NAMES[r]
    if r in ROLE_NAMES:
        return ROLE_NAMES[r]
    m = re.search(r"(\d+)\.png$", r)
    idx = int(m.group(1)) + 1 if m else 0
    key = "场景 %d" % idx
    return scene_labels.get(key, "场景")


def _feature_of(ref, feature_map=None):
    r = str(ref or "").strip().replace("\\", "/")
    if feature_map and feature_map.get(r):
        return str(feature_map[r]).strip()
    return FEATURES.get(r, "")


def _subject_desc(ref, feature_map=None):
    r = str(ref or "").strip().replace("\\", "/")
    if "avatar" not in r and not r.startswith("charview/"):
        return "场景"
    feat = _feature_of(r, feature_map)
    return ("%s女人" % feat) if feat else "女人"


SHORT_ALIASES = {
    "职场精英": ("精英女主", "职场精英女主", "穿西装的她"),
    "护理者": ("护士",),
    "家政侍者": ("女仆",),
    "猫耳少女": ("猫娘",),
    "兔耳少女": ("兔娘",),
    "冰雪术士": ("冰雪女王",),
    "星杖魔女": ("魔女",),
    "九尾狐": ("狐狸",),
    "羽翼天使": ("天使",),
    "外星来客": ("外星人",),
    "机械少女": ("机器人",),
}
PRONOUN_FIXES = (
    ("发圈弹到猫耳根上，她歪头晃了晃耳朵", "发圈弹到猫耳根上，<Subject 2>歪头晃了晃耳朵"),
    ("可那天夜里，她先朝我伸出了手", "可那天夜里，<Subject 2>先朝我伸出了手"),
    ("穿西装的她拉我进长廊", "穿西装的<Subject 2>拉我进长廊"),
    ("喜欢哪个她，就直接请她登场", "喜欢哪个<Subject 2>，就直接请<Subject 2>登场"),
)
NARRATION_RE = re.compile(r"(画外旁白在\s*\d\d:\d\d(?:\.\d+)?\s*起.*)$", re.S)
VO_TIME_RE = re.compile(r"画外旁白在\s*(\d{2}):(\d{2})\.(\d+)\s*起\s*(?:（[^）]*）)?\s*[:：]\s*(.+)$", re.S)


def compile_voiceover(raw_line, subject_n, speaker_id="S1", shot_duration=None,
                      sound_mode="内置解说"):
    """按 H3 03 册 5.7 切点制 + 第 5 条画外主体范式编译旁白行（一句一行、同一主体）。"""
    m = VO_TIME_RE.search(raw_line or "")
    if not m:
        return []
    mm, ss, frac, text = m.group(1), m.group(2), m.group(3).ljust(3, "0")[:3], m.group(4).strip()
    text = re.sub(r"\s+", "", text)
    if not text:
        return []
    sents = [s.strip("。；，") for s in re.split(r"(?<=。)", text) if s.strip("。；，")]
    t = int(mm) * 60 + int(ss) + int(frac) / 1000.0
    out = []
    for s in sents:
        if shot_duration and t >= shot_duration - 0.15:
            break
        cur = int(t)
        ms = int(round((t - cur) * 1000))
        if ms == 1000:
            cur += 1; ms = 0
        out.append(SM.voice_line(sound_mode, subject_n, speaker_id, s,
                                 timestamp=cur + ms / 1000.0))
        t += DP.speech_seconds(s, ADVIS.VOICEOVER_CHARS_PER_SECOND) + DP.SPEECH_BREATH_SECONDS
    return out


def audit_voiceover_format(prompts, sound_mode="内置解说"):
    """硬拦自由格式旁白行、非切点制台词行；内置解说另锁 [Shot 2] 配音镜头（H3 03 册 5.1）。"""
    need_vo_shot = bool(SM.gate_kwargs(sound_mode)["require_offscreen_shot"])
    bad = []
    for i, p in enumerate(prompts, 1):
        text = p.get("prompt") if isinstance(p, dict) else p
        text = text or ""
        if re.search(r"画外旁白在\s*\d", text):
            bad.append("镜%d 出现未挂主体的自由格式旁白行——须按声音模式分流：外置配音剥离、内置解说单列 [Shot 2] 配音镜头" % i)
        for tw in ("camera motion", "prfight2", "prfin1"):
            if re.search(r"^\s*%s\b" % re.escape(tw), text, re.M):
                bad.append("镜%d 出现 LoRA 触发词行「%s」——本片未挂载任何相机/打斗 LoRA，触发词须全部去掉" % (i, tw))
        if "<d>" in text:
            if need_vo_shot:
                if "[Shot 2]" not in text or "在画面外" not in text or not any(
                        m in text for m in SM.VO_SHOT_MARKERS):
                    bad.append("镜%d 配音台词未单列 [Shot 2] 配音镜头——须保留 [Shot 1] 画面描述，"
                               "并在 [Shot 2] 声明「配音镜头（画外隐藏镜头），<Subject N> 在画面外。」" % i)
                if "画外音说" in text:
                    bad.append("镜%d 配音镜头内台词行不再写「画外音说」——镜头本身即画外镜头，直接写「说」" % i)
                for banned_meta in ("不生成可见画面", "镜头外独立镜头"):
                    if banned_meta in text:
                        bad.append("镜%d 配音镜头不写元指令/否定补丁「%s」" % (i, banned_meta))
            elif sound_mode == "外置配音":
                bad.append("镜%d 外置配音模式：六段式不写任何 <d> 台词行，旁白归配音时间码.json" % i)
        for ln in text.splitlines():
            if "<d>" in ln and not re.match(r"^\s*At \d{2}:\d{2}\.\d{3},", ln):
                bad.append("镜%d 台词/旁白行未以 `At MM:SS.mmm,` 起头（%s…）" % (i, ln.strip()[:24]))
    return bad


def _clean(text, names, hero="<Subject 1>", keep_brands=True):
    t = str(text or "")
    t = re.sub(r"\(S\d+\)", "", t)
    t = re.sub(r"<Picture\s*\d+>", "", t)
    if keep_brands:
        t = t.replace("凤希AI", "\x00B0\x00").replace("凤希", "\x00B1\x00")
    for name in sorted(names, key=len, reverse=True):
        if name:
            t = t.replace(name, hero)
    for word in ("护士", "医生", "女士", "小姐", "先生", "姑娘", "老师", "大夫", "老板"):
        t = t.replace(word, hero)
    t = re.sub(r"(?<!其)[他她](?:们)?(?!人|乡|日|年|处)", hero, t)
    t = t.replace(hero + hero, hero)
    t = re.sub(r"\s+", " ", t).replace(" 。", "。").strip()
    if keep_brands:
        t = t.replace("\x00B0\x00", "凤希AI").replace("\x00B1\x00", "凤希")
    return t


# 28 册禁令的定点清理（仅替换违规措辞，其余画面描述逐字保留）：
# 禁嘴部自指、情态副词、元指令/导演备注，不改写动作链与因果。
_PROSE_FIXES = (
    ("倒影里的<Subject 1>嘴角平直、", ""),
    ("倒影嘴角平直、", ""),
    ("，嘴角松了下来", ""),
    ("、嘴角松开", ""),
    ("，嘴角松聚", ""),
    ("，画面停在隔屏相对的一瞬", ""),
    ("，为后期片尾定版留出干净的亮场", ""),
    ("镜头停在黑屏冷光与桌面稿纸之间那条细亮分界线上，", ""),
    ("落幅停在两人面向长廊深处的动势上。", ""),
    ("像水面一样闭回去", "向中心合拢"),
    ("屏面在其身后像水面合拢", "屏面在其身后沿水纹合拢"),
    ("星幕像帘子滑开后", "星幕沿门框滑开后"),
    ("像帘子一样滑向两边", "沿门框滑向两边"),
    ("一字排开", "并排站定"),
    ("，两个人都一动不动", ""),
    ("指尖轻点的一瞬", "指尖轻点时"),
    ("亮了一瞬", "亮了一下"),
    ("人物四视图的柔光轮廓", "人物立绘的柔光轮廓"),
    ("缓缓", ""),
    ("微微", ""),
    ("慢慢", ""),
    ("轻轻", ""),
)


def _normalize_prose(text):
    t = str(text or "")
    for old, new in _PROSE_FIXES:
        t = t.replace(old, new)
    return t


def _compile_shot(shot, names, sound_mode="外置配音", feature_map=None):
    raw = shot["secs"]
    refs = shot["refs"]
    subj_refs = {}
    for line in raw.get("主体定义", "").splitlines():
        m = re.match(r"^<Subject\s*(\d+)>\s*是\s*<Picture\s*(\d+)\s*>", line.strip())
        if m:
            n, pic = int(m.group(1)), int(m.group(2))
            ref = refs[pic - 1] if pic - 1 < len(refs) else ""
            subj_refs[n] = ref
    if not subj_refs:
        return None
    subjs = sorted(subj_refs)
    subj_token = lambda n: "<Subject %d>" % n

    def _is_scene_def(s):
        return bool(re.search(r"是 <Picture \d+> 中的场景[，。]", s))

    defs = []
    for n in subjs:
        ref = subj_refs[n]
        desc = _subject_desc(ref, feature_map)
        if desc == "场景":
            defs.append("%s %s" % (subj_token(n), GATE.scene_definition_body(n)))
        else:
            defs.append("%s 是 <Picture %d> 中的%s。" % (subj_token(n), n, desc))
    scene_ids = [n for n in subjs if _is_scene_def(defs[n - 1])]
    if not scene_ids:
        last = subjs[-1]
        defs[-1] = "%s %s" % (subj_token(last), GATE.scene_definition_body(last))
        scene_ids = [last]

    alias_map = {}
    for line in raw.get("主体定义", "").splitlines():
        m = re.match(r"^<Subject\s*(\d+)>\s*是\s*<Picture\s*(\d+)\s*>中的(.+?)。$", line.strip())
        if not m:
            continue
        n, pic, desc = int(m.group(1)), int(m.group(2)), m.group(3).strip()
        ref = refs[pic - 1] if pic - 1 < len(refs) else ""
        if "avatar" not in ref and not ref.startswith("charview/"):
            continue
        terms = [desc]
        for base, shorts in SHORT_ALIASES.items():
            if base in desc or any(s in desc for s in shorts):
                terms.extend(shorts)
        for term in terms:
            if term:
                alias_map.setdefault(term, subj_token(n))
    char_subjs = [n for n in subjs if not _is_scene_def(defs[n - 1]) and n > 1]
    plural = "、".join(subj_token(n) for n in char_subjs) or subj_token(1)

    def _substitute(text):
        t = text
        for term, tok in sorted(alias_map.items(), key=lambda x: -len(x[0])):
            t = t.replace(term, tok)
        t = re.sub(r"(?<!其)她们(?!人|乡|日|年|处)", plural, t)
        for old, new in PRONOUN_FIXES:
            t = t.replace(old, new)
        return _clean(t, names)

    old_sum = raw.get("摘要", "")
    m_goal = re.search(r"目标视频是\s*(.*)$", old_sum, re.S)
    first_part = _substitute(old_sum[:m_goal.start()] if m_goal else old_sum)
    first_part = first_part.replace("[reference generation]", "").replace("目标视频展示", "", 1).lstrip("，。 ")
    goal = _substitute(m_goal.group(1) if m_goal else "")
    goal = goal.replace("目标视频展示", "", 1).lstrip("，。 ")
    goal = re.sub(r"[，；。]+\s*收在", "。收在", goal).rstrip("。")
    if not first_part:
        first_part = "%s 在 %s 中进入画面" % (subj_token(1), subj_token(scene_ids[0]))
    if not goal:
        goal = "%s 在 %s 中完成动作并落幅" % (subj_token(1), subj_token(scene_ids[0]))
    # 摘要三槽（02 / 03 / 10 册）：① 场景动作句 ② 主体交互/流程句 ③ 镜头衔接句（多镜才有）
    slot1 = "%s 目标视频展示 %s。" % ("[reference generation]", first_part.rstrip("。"))
    if subj_token(scene_ids[0]) not in slot1:
        slot1 = slot1.replace("目标视频展示 ", "目标视频展示 %s 中，" % subj_token(scene_ids[0]), 1)
    goal = goal.replace("与三位天使一起", "与 <Subject 3>、<Subject 4>、<Subject 5> 一起")
    slot2 = goal + "。"
    missing_char = [n for n in char_subjs if subj_token(n) not in slot1 + slot2]
    if missing_char:
        slot2 = slot2.rstrip("。") + "；" + "、".join(subj_token(n) for n in missing_char) + " 同镜在场。"

    raw_detail = raw.get("详细描述", "")
    m_narr = NARRATION_RE.search(raw_detail)
    visual_only = raw_detail[:m_narr.start()] if m_narr else raw_detail
    raw_vo = m_narr.group(1).strip() if m_narr else ""
    has_vo = bool(raw_vo and sound_mode == "内置解说")
    cin = SHOT_CINEMA.get(shot["index"], {})
    if not cin:
        raise SystemExit("缺镜头 %d 的 10 册镜头施工单（SHOT_CINEMA）" % shot["index"])

    retention = []
    for n in subjs:
        is_scene = n in scene_ids
        if is_scene:
            body = GATE.retention_body("场景", n)
        else:
            body = GATE.retention_body("人物", n, features=_feature_of(subj_refs[n], feature_map))
        appears = "[Shot 1], [Shot 2]" if (has_vo and is_scene) else "[Shot 1]"
        retention.append("%s (appears in %s): fully_preserved - %s" % (
            subj_token(n), appears, body))
    detail = _substitute(visual_only)
    # 原画面段落首的机位/景别旧句由 10 册焦段＋机位＋运镜起止＋首帧实景句接管，其余画面描述逐字保留
    detail = re.sub(r"^商业广告的写实叙事[^。]*。\s*", "", detail)
    detail = re.sub(r"[中全近远][^。]*?固定机位。\s*", "", detail)
    detail = re.sub(r"\[Shot\s*\d+\]\s*", "", detail)
    detail = re.sub(r"\s+", " ", detail).strip()
    for n in subjs:
        if subj_token(n) not in detail:
            detail = "%s 站在%s 中，%s" % (subj_token(n), subj_token(scene_ids[0]), detail)
    scene_tok = subj_token(scene_ids[0])
    opening = "%s %s镜头，%s。" % (cin["focal"], cin["size"], cin["camera"])
    first_lock = "画面第一帧就是 %s 的实景：" % scene_tok
    relay = _substitute(SHOT_RELAY.get(shot["index"], ""))
    close = _substitute(SHOT_CLOSE.get(shot["index"], ""))
    if sound_mode != "内置解说":
        close += _substitute(SHOT_CLOSE_EXTRA.get(shot["index"], ""))
    enrich = "%s；%s；%s。" % (
        _substitute(cin["inertia"]), _substitute(cin["light"]), _substitute(cin["gaze"]))
    style = _substitute(cin["style"]).rstrip("。") + "。"
    visual_block = _normalize_prose(
        "[Shot 1] %s %s%s %s %s %s" % (opening, first_lock, detail, relay, enrich, close))
    slot3 = ("本段共 2 镜，以%s%s画面镜切至配音镜头展开。" % (cin["focal"], cin["size"])) if has_vo else ""
    summary = _normalize_prose(slot1 + slot2 + slot3)

    vo_lines = []
    if has_vo:
        narrator_n = max(subjs) + 1
        pic_m = len(refs) + 1
        defs.append("%s 是 <Picture %d> 中的女人。" % (subj_token(narrator_n), pic_m))
        retention.append("%s (appears in [Shot 2]): fully_preserved - %s" % (
            subj_token(narrator_n), GATE.retention_body("人物", narrator_n)))
        summary = summary.rstrip("。") + "。%s 在画面外。" % subj_token(narrator_n)
        vo_lines = compile_voiceover(raw_vo, narrator_n, shot_duration=shot.get("duration"),
                                     sound_mode=sound_mode)
    detail = "%s\n%s" % (style, visual_block)
    if vo_lines:
        detail += "\n%s\n%s" % (SM.vo_shot_line(sound_mode, subj_token(narrator_n)),
                                "\n".join(vo_lines))
    sound = _clean(raw.get("整体音效", ""), names) or "环境底噪与动作实音。"
    music = _clean(raw.get("非叙事音乐", ""), names) or "无。"
    return {
        "主体定义": "\n".join(defs),
        "摘要": summary,
        "延续分析": "\n".join(retention),
        "详细描述": detail,
        "整体音效": sound,
        "非叙事音乐": music,
    }


def _emit(project, shots, prompts, ref_labels, sound_mode, apply, source_desc, count):
    """两条编译分支共用的 H3 公共转换门禁与导出出口。"""
    bad = GATE.enforce_h3_conversion(
        prompts, require_review=False, profile="narrative",
        pattern="narration", **SM.gate_kwargs(sound_mode),
    ) + audit_voiceover_format([p["prompt"] for p in prompts], sound_mode=sound_mode)
    if bad:
        raise SystemExit("H3 六段式确定性门禁未过（%d 项）：\n  - %s" % (len(bad), "\n  - ".join(bad[:30])))
    if apply:
        making = json.load(open(os.path.join(project, "制作.json"), encoding="utf-8")) \
            if os.path.isfile(os.path.join(project, "制作.json")) else {}
        vw, vh = (making.get("video_size") or [1280, 720])[:2]
        out = EXPORT.export_md(
            shots, project,
            board=None,
            width=int(vw), height=int(vh),
            audio_mode=sound_mode, ref_labels=ref_labels,
            source_desc=source_desc,
            board_label="分镜表.md",
            submit_cmd="python fxai-standard/scripts/chain_run.py <项目> run",
            submit_note="H3提示词转换由 ad_h3_convert.py 自动导出，沿用同一套门禁",
            series_label="本片",
            with_shot_title=False,
        )
        tmp = os.path.join(project, "_tmp")
        os.makedirs(tmp, exist_ok=True)
        with open(os.path.join(tmp, "_h3_payload.json"), "w", encoding="utf-8") as f:
            json.dump({"prompts": prompts}, f, ensure_ascii=False, indent=2)
        print("[ad_h3_convert] 已按共用格式真源导出 H3 六段式提示词：" + out)
    print("[ad_h3_convert] 确定性门禁通过：%d 镜" % count)
    return 0


def convert(project, apply=True, sound_mode=None):
    project = os.path.abspath(project)
    raw_path = os.path.join(project, "提示词.md")
    old_path = fi.path(project, "分镜提示词.md")
    if os.path.isfile(raw_path) and "分镜提示词" in open(raw_path, encoding="utf-8").read(200):
        old_path = raw_path
    elif not os.path.isfile(old_path):
        old_path = fi.path(project, FN.SIX_PROMPT)

    sound_mode = SM.resolve(project, sound_mode)
    old = _parse_old(old_path) if os.path.isfile(old_path) else []
    # 无旧版分镜提示词文档（或该文件不是旧版六段块格式）时，从当前项目的 分镜表.md + 口播稿.md 直接编译，支持小数镜长与重跑幂等
    if not old:
        import ad_storyboard_compile as SC
        shots, prompts, ref_labels, sound_mode = SC.compile_project(project, sound_mode)
        return _emit(project, shots, prompts, ref_labels, sound_mode, apply,
                     "从 `分镜表.md` 与 `口播稿.md` 编译，逐字一致", len(shots))

    registry = {}
    reg_path = os.path.join(project, "assets", "人物清单.json")
    if os.path.isfile(reg_path):
        registry = json.load(open(reg_path, encoding="utf-8")) or {}
    names = set(registry.keys()) | {"凤希", "凤希AI"}
    feature_map = {str(v.get("ref", "")).replace("\\", "/"): str(v.get("特征") or "").strip()
                   for v in registry.values() if isinstance(v, dict) and v.get("ref") and v.get("特征")}
    made = []
    for shot in old:
        compiled = _compile_shot(shot, names, sound_mode, feature_map)
        if compiled:
            made.append((shot["index"], compiled))

    scene_labels = _scene_labels(project)
    shots = []
    prompts = []
    ref_labels = {}
    relays = _storyboard_relays(project)
    for idx, secs in made:
        shot = next((s for s in old if s["index"] == idx), {})
        sdur = _shot_titles(project).get(idx, (shot.get("duration"), 8))[0] or shot.get("duration") or 8
        refs = list(shot.get("refs") or [])
        vo_defs = re.findall(r"<Subject (\d+)> 是 <Picture (\d+)> 中的女人。", secs["主体定义"])
        m_vo = vo_defs[-1] if vo_defs else None
        if m_vo:
            while len(refs) < int(m_vo[1]):
                refs.append("charview/fengxi_heroine.png")
        scene_ref = ""
        for dm in re.finditer(r"<Subject\s*\d+>\s*是\s*<Picture\s*(\d+)>\s*中的场景(?:，包括[^。]*)?。", secs["主体定义"]):
            p = int(dm.group(1)) - 1
            if p < len(refs):
                scene_ref = refs[p]
        for r in refs:
            ref_labels.setdefault(r, []).append(_ref_label(r, scene_labels))
        if m_vo:
            ref_labels["charview/fengxi_heroine.png"][-1] = "画外旁白声源·独立图槽"
        vprompt = "\n".join(name + ":\n" + secs[name] for name in SEGMENTS)
        shots.append({"duration": float(sdur), "prompt": vprompt,
                      "images": refs, "scene": scene_ref or None,
                      "relay": relays.get(idx), "trigger_words": []})
        sigs = {}
        dm_defs = re.findall(r"<Subject\s*(\d+)>\s*是\s*<Picture\s*(\d+)\s*>", secs["主体定义"])
        for sn, pn in dm_defs:
            r = refs[int(pn) - 1] if int(pn) - 1 < len(refs) else ""
            f = _feature_of(r, feature_map)
            if f:
                sigs[int(sn)] = f
        prompts.append({"prompt": vprompt, "images": refs, "subject_binding": {},
                        "signature_features": sigs, "summary_action": "be realizing"})
    return _emit(project, shots, prompts, ref_labels, sound_mode, apply,
                 "从 `分镜表.md` 与 `提示词.md` 编译，逐字一致", len(made))


def check(project, sound_mode=None):
    project = os.path.abspath(project)
    mode = SM.resolve(project, sound_mode)
    path = fi.path(project, FN.SIX_PROMPT)
    if not os.path.isfile(path):
        raise SystemExit("缺 H3 六段式提示词：" + path)
    from h3_pipeline_node import _extract_prompts
    prompts = _extract_prompts(open(path, encoding="utf-8").read())
    if not prompts:
        raise SystemExit("六段式提示词未解析到任何提示词单元：" + path)
    bad = GATE.enforce_h3_conversion(prompts, require_review=False, profile="narrative",
                                     pattern="narration", **SM.gate_kwargs(mode)) \
        + audit_voiceover_format(prompts, sound_mode=mode)
    if bad:
        raise SystemExit("H3 六段式确定性门禁未过（%d 项）：\n  - %s" % (len(bad), "\n  - ".join(bad[:30])))
    print("[ad_h3_convert] H3 六段式门禁通过：%d 镜（声音模式 %s）" % (len(prompts), mode))
    return 0


def main():
    ap = argparse.ArgumentParser(description="广告片 H3 六段式提示词转换")
    ap.add_argument("project", nargs="?", default=".")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--sound-mode", default=None, help="声音模式签名：内置台词 / 外置配音 / 内置解说")
    a = ap.parse_args()
    if a.check:
        return check(a.project, sound_mode=a.sound_mode)
    return convert(a.project, a.apply, sound_mode=a.sound_mode)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
