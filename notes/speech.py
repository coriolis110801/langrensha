"""实时发言里的易混词。只匹配列出的误听，不对整句做模糊拼音替换。"""

import re

_CHECK = re.compile(r"((?:预言家|昨晚|昨夜|昨天晚上|首夜)的?)(?:演员|艳人|演人|言人|燕人)(?=结果)")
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

    return _ALIASES.sub(replace, text)
