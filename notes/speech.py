"""实时发言里的易混词。只匹配列出的误听，不对整句做模糊拼音替换。"""

import re

_CHECK = re.compile(r"((?:预言家|昨晚|昨夜|昨天晚上|首夜)的?)(?:演员|艳人|演人|言人|燕人)(?=结果)")

# 不在整句替换读音或数字。左边只认起句、口头衔接和查验用语，避开「发言」「遗言」及人名。
_LEAD = re.compile(r"(?:^|[，。！？、,.!?：:；;\n我你他她说嗨啊嗯呃就才先再去要想会能别不没查]"
                   r"|昨晚|昨夜|首夜|第一晚|第一夜|昨天晚上|预言家|魔镜少女)[ \t]{0,3}$")
_SEATS = {word: str(i) for i, word in enumerate([*"一二三四五六七八九十", "十一", "十二"], 1)}
_FOUR = {"思", "斯"}
_CHECK_SEAT = re.compile(
    r"(?P<verb>[验燕艳雁演言])(?P<gap>了?[ \t]{0,3})(?P<seat>十[一二]?|[一二三四五六七八九思斯]|1[012]|[1-9]|１[０１２]|[１-９])"
    r"(?=[ \t]{0,3}(?:号(?:玩家|牌)?)?[ \t]{0,3}[，,]?[ \t]{0,3}(?:结果|身份)?(?:(?:不是|是|为|出)(?:一?[个张])?)?"
    r"(?:平民(?!百姓|演员)|村民|民牌|好人|坏人|金水|查杀|神职|魔镜少女|女巫|猎人|守卫|预言家|奇迹商人"
    r"|普通狼人|觉醒隐狼|狼人(?!杀)|狼王|狼牌|狼(?=$|[啊吧呀了的，。！？,.!?\s])))"
)


def _correct_check(match):
    seat = match["seat"]
    if match["verb"] == "验" and seat not in _FOUR:
        return match.group()  # 正确的中文或数字座号保留原写法
    if not _LEAD.search(match.string, max(0, match.start() - 7), match.start()):
        return match.group()
    number = "4" if seat in _FOUR else _SEATS.get(seat, seat)
    return "验" + match["gap"] + number


_GAME = re.compile(r"号|这张牌|上警|警上|警下|预言家|女巫|金水|银水|查杀|狼队|狼人|发言|验了|底牌")
# 左右十字内另须出现对局线索。常见词再用邻近搭配限制。
_TERMS = {
    "镜子面": r"镜子棉|镜子眠|镜子免|静子面",
    "平民": r"(?<=是)贫民|贫民(?=牌)|(?<=认)贫民",
    "验人": r"(?:艳人|演人|言人|燕人)(?=是|结果|顺序|信息|目标)",
    "查杀": r"查沙(?!子|石|土|尘|场)|查纱|查煞",
    "金水": r"金睡|金谁|金税",
    "银水": r"(?<=救的)饮水(?!机|量)|(?<=救下的)饮水|(?<=女巫的)饮水|银睡|银谁",
    "悍跳": r"汗跳|旱跳|汉跳",
    "倒钩": r"倒勾|倒沟",
    "警徽流": r"警灰流|警回流|警徽刘|警徽留(?=是|先验)",
    "退水": r"推水(?=了|的|吧)|腿水",
    "狼坑": r"狼吭|狼铿|狼啃(?=里|有)",
    "魔镜少女": r"魔境少女|魔静少女|魔镜少吕",
    "觉醒隐狼": r"觉醒银狼|觉醒引狼|觉醒影狼",
    "奇迹商人": r"奇迹伤人|奇迹商仁|奇迹上人",
    "大狼牌": r"大郎牌|大朗牌",
}
_ALIASES = re.compile("|".join(f"(?P<{target}>{pattern})" for target, pattern in _TERMS.items()))


def correct_speech(text):
    text = _CHECK.sub(r"\1验人", text.replace("大龙牌", "大狼牌"))

    def replace(match):
        nearby = text[max(0, match.start() - 10):match.end() + 10]
        return match.lastgroup if _GAME.search(nearby) else match.group()

    return _CHECK_SEAT.sub(_correct_check, _ALIASES.sub(replace, text))
