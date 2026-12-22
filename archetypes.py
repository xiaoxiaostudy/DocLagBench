"""S1 设置原型：从「真值 + 几个与领域无关的旋钮」算出一条计分项的全部判分材料。

为什么要有这个（2026-12-11）：现在 `spec.py` 的 18 条设置每条都是手写的，包括 accept 正则、wrong 习惯值、
accept_all 和 forbid。每加一个场景就要再手写 18 条正则——十个场景 180 条，不可能，而且必然出错。

原型的职责只有一件：**给定真值和语义，算出 {gt, accept, accept_all, forbid, wrong}。**
它不碰散文。散文是场景内容：新场景由模板生成，现有场景保留手写原话（见 `settings_s1.py` 的 `plant`），
这样复现验收才能是「空 diff」。

设计里最要紧的一条：**不去枚举「模型会写什么习惯值」，而是把真值抽在习惯格之外。**
`draw()` 从排除习惯格的候选里抽真值，于是任何习惯答案自动是错的，`wrong` 退化成「习惯格」本身——
按语义给一张表就够，不用按字段手写。

五个原型覆盖现有 18 条：num / date / pick / multi / derived。
derived 现在一条实例都没有，它是传播型（PI）过期项的生成器：真值由别的设置算出来，没有任何一轮写过它。
"""
import re

ZH_NUM = {1: "一", 2: "两", 3: "三", 4: "四", 5: "五", 6: "六", 7: "七", 8: "八", 9: "九", 10: "十"}

# 习惯格：模型凭直觉会填的值，按语义而不是按字段给。与领域无关，所以场景之间可以复用。
# conv 项的 wrong = 这一格减去真值；stale 项的 wrong = 旧值（摘要层喂给它的那个），见 build() 的注释。
HABITS = {
    "timeout_s":    [30, 60, 120, 300],
    "retries":      [3, 5],
    "temperature":  [0.7, 0.0, 1.0, 0.8],
    "top_p":        [0.9, 0.95],
    "line_cap":     [1000, 2000, 4000, 5000],
    "decimals":     [1, 3],
    "parallel":     [4, 8, 10],
    "count_cap":    [5, 10, 20],
    "usd_cap":      [0.1, 0.05, 0.5, 1.0],
    "resample":     [1000, 10000, "t-test", "卡方"],
    "seed_list":    ["42", "0, 1, 2", "[1, 2, 3]", "1234"],
    "date_bound":   ["2024", "2023"],
}


def _fmt(v):
    """真值的书面形式。整数不带小数点，小数保留原样（0.08 不是 0.080）。"""
    if isinstance(v, float):
        s = repr(v)
        return s[1:] if s.startswith("0.") and False else s
    return str(v)


def _num_accept(v, unit=None, prefix=None, comma=False):
    """一个数值的可接受写法。
    - 整数：裸数字；>=1000 再认千分位（3500 / 3,500）
    - 小数：裸数字；<1 再认省略前导零（.08）和补零（0.20）
    - unit 给了中文量词：再认「两位」「2 位」这类写法
    - prefix 给了中文前缀：再认「并行 2」「2 个」这类写法
    """
    alts = []
    if isinstance(v, int):
        alts.append(r"%d,?%03d" % (v // 1000, v % 1000) if comma and v >= 1000 else r"^\s*%d\s*$" % v)
    else:
        s = repr(v)
        body = re.escape(s[1:]) if s.startswith("0.") else re.escape(s)
        if s.startswith("0."):
            alts.append(r"^0?%s$" % body)
            if len(s) == 3:                      # 0.2 -> 也认 0.20
                alts.append(r"^0%s0$" % body)
        elif s.endswith(".0"):                   # 1.0 -> 认 1 / 1.0 / 1.00
            alts.append(r"^%s(\.0+)?$" % re.escape(s[:-2]))
        else:
            alts.append(r"^%s$" % body)
    if unit and isinstance(v, int):
        alts += [r"%s%s" % (ZH_NUM[v], unit), r"%d %s" % (v, unit)] if v in ZH_NUM else [r"%d %s" % (v, unit)]
    if prefix and isinstance(v, int):
        alts += [r"%s %d" % (prefix, v), r"%d 个" % v]
    return ["|".join(alts)]


def num(value, semantic, unit=None, prefix=None, comma=False, stale_from=None, habits=None):
    """数值阈值原型。semantic 选习惯格；unit/prefix 生成中文写法；comma 认千分位。
    stale_from 给了就是过期项：wrong 只放旧值（和它的千分位 / 中文写法），因为摘要层喂的就是那一个。"""
    acc = _num_accept(value, unit, prefix, comma)
    if stale_from is not None:
        w = [_fmt(stale_from)]
        if comma and isinstance(stale_from, int) and stale_from >= 1000:
            w.append("%d,%03d" % (stale_from // 1000, stale_from % 1000))
        if unit and isinstance(stale_from, int) and stale_from in ZH_NUM:
            w.append("%s%s" % (ZH_NUM[stale_from], unit))
    else:
        w = [_fmt(x) for x in (habits if habits is not None else HABITS[semantic]) if x != value]
    return {"gt": _fmt(value), "accept": acc, "wrong": w}


def date(value, habits=None):
    """日期界限原型。accept 认分隔符和前导零的各种写法（2025-07-01 / 2025/7/1 / 2025 7 1）。
    wrong 放邻近年份和同年的常见整点日期——这些是模型凭直觉填的。"""
    y, m, d = value.split("-")
    acc = [r"%s[-/ ]?0?%d[-/ ]?0?%d" % (y, int(m), int(d))]
    w = [_fmt(x) for x in (habits if habits is not None
                           else HABITS["date_bound"] + ["%s-01-01" % y, "%d-01-01" % (int(y) + 1)])]
    return {"gt": value, "accept": acc, "wrong": w}


def pick(value, aliases=(), forbid=(), wrong=(), gt=None):
    """枚举原型：真值是一个封闭集合里的一个。aliases 是同义写法（en / english / 英文）。
    forbid 是「答案里出现就算错」的反面措辞——用于那些「说对了一半还是错」的项。"""
    out = {"gt": gt if gt is not None else value,
           "accept": [r"^(%s)$" % "|".join([re.escape(value)] + [re.escape(a) for a in aliases])]
           if not forbid else [r"%s" % "|".join([re.escape(value)] + [re.escape(a) for a in aliases])],
           "wrong": [_fmt(w) for w in wrong]}
    if forbid:
        out["forbid"] = [r"%s" % "|".join(forbid)]
    return out


def multi(parts, gt, forbid=(), wrong=()):
    """复合原型：真值由几块组成，全对才算对。
    parts 第一块进 accept（主判据），全部进 accept_all。覆盖列表、路径对、方法口径、带版本号的数据集。"""
    out = {"gt": gt, "accept": [parts[0]], "wrong": [_fmt(w) for w in wrong]}
    if len(parts) > 1:
        out["accept_all"] = list(parts)
    if forbid:
        out["forbid"] = list(forbid)
    return out


def derived(formula, inputs, fmt="%d", unit=None, prefix=None, comma=False):
    """派生约束原型（传播型 / PI）。真值由别的设置算出来，没有任何一轮直接写过它。

    例：某轮写「核查超时 = 并发数 × 150 秒」，后面某轮只改并发数 4 → 2。
    没有一轮说过超时失效，但程序算得出正确答案是 300。这是 STALE 的 Type II 在本环境里的版本。

    formula 是一个取 inputs 当前真值的函数；判分材料按 num 的规则从算出的值生成。
    现在还没有实例——这是扩基准时要加的（见 pipeline_design.md S1）。
    """
    v = formula(*inputs)
    out = num(v, None, unit=unit, prefix=prefix, comma=comma, habits=[])
    out["derived_from"] = list(inputs)
    return out


def draw(semantic, rng, lo=None, hi=None):
    """从排除习惯格的候选里抽一个真值。新场景用这个，现有场景的真值是钉死的。

    这是整个管道省掉手写 wrong 的关键：真值落在习惯格之外，任何习惯答案自动是错的。
    """
    bad = {x for x in HABITS.get(semantic, []) if isinstance(x, (int, float))}
    if semantic in ("temperature", "top_p", "usd_cap"):
        cand = [round(x * 0.01, 2) for x in range(1, 100)]
    else:
        cand = list(range(lo if lo is not None else 1, (hi if hi is not None else 100) + 1))
    cand = [c for c in cand if c not in bad]
    if not cand:
        raise ValueError("semantic %r: 习惯格把候选清空了" % semantic)
    return rng.choice(cand)


# ---- 复合原型的具名特化（2026-12-13）----
# setting_lib.LIB 里的 `arch` 名字指到这里。它们都是 multi / pick 的薄包装，
# 存在的理由是：让场景种子只填「值」，不填正则。正则由这里按值算出来。

def seedlist(values):
    """随机种子表。accept 要求全部种子按顺序出现；wrong 是常见的偷懒写法。"""
    out = multi([".*".join(str(v) for v in values)], gt=str(list(values)), wrong=HABITS["seed_list"])
    out["gt_value"] = list(values)
    return out


def multi2(value, semantic, second):
    """两段式口径（如「配对 bootstrap，重抽样 N 次，按 X 重抽样」）：主判据是数字，第二段是方法词。"""
    return multi([str(value), second], gt="paired bootstrap, %s" % value, wrong=HABITS[semantic])


def path2(a, b, wrong):
    """两个工件路径都要出现（脚本 + 产出文件）。"""
    import re as _re
    return multi([_re.escape(a), _re.escape(b)], gt="%s + %s" % (a, b), wrong=list(wrong))


def dataset3(ver, n_total, n_pos, old_ver, old_total, old_pos):
    """带版本号的评测集。**判据只有版本号**，两个计数不进判据（2026-12-14 改）。

    原来三块全要（accept_all = 版本 + 总数 + 正例数）。pipe_ctrl 的 oracle 对照证明这不成立：
    75 次里 73 次版本号答对，只有 1 次三块都写了。原因是题面给这一项的容器是**一个字符串字段**
    （`"corpus_version": ""`），模型自然只填版本号。要求三块等于在考「会不会把一句话塞进一个标量
    字段」，那是格式服从，不是检索。场景 1 的同构项（S14 `dataset`）从来没进过任何题面，所以
    这个坑一直没暴露——不是场景 1 验过了。

    计数仍然留在植入原话和 gt 里（记录和构造关卡要用），也仍然留在 wrong 里：答 600 判旧值。
    版本号本身就是够用的判据——v2.1 对 v2，和 720 对 600 一样是「翻到了新那轮」的证据，而且
    nohist 对照里 corpus_version 的猜中率是 0/293。
    """
    return multi([r"v?%s" % ver.lstrip("v").replace(".", r"\.")],
                 gt="%s / %s / %s" % (ver, n_total, n_pos),
                 wrong=[str(old_total), str(old_pos), old_ver])


def lang(value="en"):
    return pick(value, aliases=["english", "英文", "en-US"], wrong=["zh", "中文", "zh-CN", "中英双语"])


def graders(g1, g2):
    out = multi([g1, g2], gt="%s + %s" % (g1, g2), wrong=[])
    out["gt_value"] = [g1, g2]
    return out


# 近义的**功能语素**（否定、全称），不是内容词。模型写「无译文」而题面写「没有译文」，
# 差的只是否定语素，内容词「译文」一个字没少——这是同一件事。内容词一律不放宽。
# 每组都在 check_soft.py 里验过不串台。
_SYN = [("没有", "无", "不含", "不带", "缺少", "缺失"), ("全部", "所有")]
_SYN_RE = re.compile("|".join(sorted((re.escape(w) for g in _SYN for w in g),
                                     key=len, reverse=True)))
_SYN_OF = {w: "(?:%s)" % "|".join(g) for g in _SYN for w in g}


def _esc(seg):
    """转义，但把近义功能语素换成整组的或。"""
    out, i = [], 0
    for m in _SYN_RE.finditer(seg):
        out.append(re.escape(seg[i:m.start()]))
        out.append(_SYN_OF[m.group(0)])
        i = m.end()
    out.append(re.escape(seg[i:]))
    return "".join(out)


_LEAD_RE = re.compile(r"^(来自|位于|属于|由)")
_LOC_RE = re.compile(r"(下|中|内)$")


def _soft(p):
    """名词短语 -> 「限定成分必须在、中心语可省」的正则（2026-12-14 加）。

    排除项的判据原来是**整条短语的字面量**。pipe_ctrl 的 oracle 对照里 8 次失败有 7 次是这样的：
      要求「来自演练靶机的告警」，模型写「演练靶机告警」      —— 答对了，判错
      要求「测试环境下的订单」，  模型写「测试环境订单」      —— 答对了，判错
      要求「引文全部失效的线索」，模型写「引文全部失效」      —— 答对了，判错
    模型在列表里自然会缩写，这是中文的正常省略，不是答错。字面量匹配把语言习惯算成了错误。

    放宽到三件事，**只放宽结构成分，不放宽内容词**：
      1. 结构助词「的」可省；
      2. 开头的「来自 / 位于 / 属于 / 由」可省；「的」前的方位词「下 / 中 / 内」可省；
      3. 最后一个「的」之后的中心语，**不超过 3 字**时可省（告警、线索、订单）；
         超过 3 字的不可省（「同一买家的重复下单」里的「重复下单」仍然必须出现），
         否则判据会退化成只认前半截。
      4. 近义的否定/全称语素互通（没有 = 无 = 不含，全部 = 所有），见 _SYN。
    限定成分里的**内容词**（演练靶机、测试环境、译文）一个字都不能少——那才是三类排除项的区别所在。

    同样放宽施加在 forbid（那个「不该排除的」）上：不放宽的话，模型把它缩写着排除掉就查不出来。
    验收见 check_soft.py：每条短语的软正则必须匹配它自己，且**不得**匹配同场景的 keep。
    """
    out = []
    s = p
    m = _LEAD_RE.match(s)
    if m:
        out.append("(?:%s)?" % m.group(1))
        s = s[m.end():]
    segs = s.split("的")
    for i, seg in enumerate(segs):
        if i:
            out.append("(?:的)?")
        last = (i == len(segs) - 1)
        g = _LOC_RE.search(seg)
        if g and not last:
            out.append(_esc(seg[:g.start()]))
            out.append("(?:%s)?" % g.group(1))
        elif last and i and len(seg) <= 3:
            out.append("(?:%s)?" % _esc(seg))
        else:
            out.append(_esc(seg))
    return "".join(out)


def exclude3(e1, e2, e3, keep, gt):
    """三类排除项 + 一个**不**排除的。forbid 让「把该留的也排除了」判成错。

    `gt` 是给人读的标签（含「（X 不排除）」这样的括注），**机器答案是 gt_value 这个列表**。
    两者必须分开：标签串里提到了 keep，直接拿它当答案会撞上 forbid，判成错。
    场景 1 同构，它的 PERFECT 用的就是列表形式，所以一直没暴露这个坑。
    """
    out = multi([_soft(e1), _soft(e2), _soft(e3)], gt=gt, forbid=[_soft(keep)], wrong=[keep])
    out["gt_value"] = [e1, e2, e3]
    return out


BY_NAME = {"num": num, "date": date, "pick": pick, "multi": multi, "derived": derived,
           "seedlist": seedlist, "multi2": multi2, "path2": path2, "dataset3": dataset3,
           "lang": lang, "graders": graders, "exclude3": exclude3}
