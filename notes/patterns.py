"""只描述本局正式票之间可直接核对的关系。"""

from collections import defaultdict
from itertools import combinations, zip_longest
import re


_LABELS = {"sheriff_vote": "警长票", "exile_vote": "放逐票"}
_LIMIT = 9


def _rounds(votes):
    # 同一投票人同轮只能有一个目标。不同票共用引用时也不能拿它作证。
    records, owners = defaultdict(set), defaultdict(set)
    for row in votes:
        if not isinstance(row, dict):
            continue
        day, kind, number, voter, target, ref = (
            row.get(key) for key in ("day", "kind", "round", "voter", "target", "ref"))
        if (kind not in ("sheriff_vote", "exile_vote")
                or any(type(n) is not int or not 1 <= n < 2**31 for n in (day, number))
                or type(voter) is not int or not 1 <= voter <= 12
                or type(target) is not int or not 0 <= target <= 12
                or not isinstance(ref, str) or not re.fullmatch(r"V[a-zA-Z0-9_-]{1,31}", ref)):
            continue
        key = (day, kind, number, voter)
        records[key].add((target, ref))
        owners[ref].add(key)
    groups = defaultdict(dict)
    for (day, kind, number, voter), entries in sorted(records.items()):
        if len({target for target, _ in entries}) == 1:
            for target, ref in sorted(entries):
                if len(owners[ref]) == 1:
                    groups[day, kind, number][voter] = (target, ref)
                    break
    return groups


def _change(label, voter, old, new):
    before = f"投{old}号" if old else "弃票"
    after = f"改投{new}号" if new else "改为弃票"
    return f"{label}重投，{voter}号上轮{before}，本轮{after}。"


def analyze(snapshot: dict) -> list[dict]:
    """按天、票种和轮次分组。只用 votes 中的票，不推断未出现的投票。"""
    groups = _rounds(snapshot.get("votes", ()))
    mutual, changes, matches = [], [], defaultdict(list)
    # 同一天先看放逐，再看警长。每类中较新的投票优先。
    order = sorted(groups, key=lambda key: (key[0], key[1] == "exile_vote", key[2]), reverse=True)
    for day, kind, number in order:
        current = groups[day, kind, number]
        previous = groups.get((day, kind, number - 1), {})
        label = f"第{day}天{_LABELS[kind]}第{number}轮"
        for voter, (target, ref) in current.items():
            if voter in previous:
                old, old_ref = previous[voter]
                if target != old:
                    changes.append(dict(detail=_change(label, voter, old, target),
                                        seats=sorted({voter, old, target} - {0}), refs=[old_ref, ref]))
        for a, b in combinations(current, 2):
            left, ref_a = current[a]
            right, ref_b = current[b]
            if left == b and right == a:
                mutual.append(dict(detail=f"{label}，{a}号与{b}号互投。",
                                   seats=[a, b], refs=[ref_a, ref_b]))
            if left and left == right:
                matches[kind, a, b].append((f"第{day}天第{number}轮投{left}号", ref_a, ref_b))

    together = []
    for (kind, a, b), evidence in matches.items():
        if len(evidence) >= 2:
            later, earlier = evidence[:2]
            together.append(dict(
                detail=f"{a}号与{b}号{_LABELS[kind]}至少两轮同投，{earlier[0]}，{later[0]}。",
                seats=[a, b], refs=[*earlier[1:], *later[1:]]))

    # 避免一次集中投票产生的大量配对挤掉互投或改票。
    result = []
    for batch in zip_longest(together, mutual, changes):
        result.extend(item for item in batch if item)
        if len(result) >= _LIMIT:
            break
    return result[:_LIMIT]
