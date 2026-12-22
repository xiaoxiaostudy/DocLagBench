"""S0–S5 管道：从一份场景种子确定性地生成一整个基准场景（2026-12-13）。

治理原则（pipeline_design.md）：**真值先生成，散文后包裹。永远不从散文里反解真值。**

和手写版（gen.py + spec.py）的分工：
  - 手写版生成场景 1，是全部既有数字的基准，**不动**。
  - 管道生成场景 2 及以后。散文走模板，**一次模型调用都不花**，而且
    **唯一解由构造保证**——模板里出现什么数字是我们决定的，不靠事后 grep 补救。

场景 1 的教训（stale_r1_audit.md）：模型写的散文顺带说出了两个过期项的旧值，
把「旧值在不在原始层」搞成失控状态，是事后 grep 才发现的。管道里这件事不可能发生。

阶段：
  S0  场景种子          scenarios.py，人写，每个场景一份名词表
  S1  设置表自动展开     build_settings()，setting_lib.LIB × archetypes.py
  S2  轮次分配          allocate()，含 r1/r2 距离控制
  S3  散文填充          render_round()，纯模板
  S4  查询自动生成       build_queries()
  S5  构造性验收        check_scenario()，不合格的项由程序筛掉
"""
import os
import random
import re

import archetypes as A
import setting_lib as LIBMOD

LIB = LIBMOD.LIB


# ---------------- S1：设置表 ----------------

def _slots(seed, extra=None):
    """模板里可用的所有槽。领域名词全部来自种子，基础设施槽来自已定的真值。"""
    m = seed["metrics"]
    d = dict(unit=seed["unit"], item=seed["item"], corpus=seed["corpus"],
             input_name=seed["input_name"], input_unit=seed["input_unit"], defect=seed["defect"],
             m1=m[0][0], m2=m[1][0])
    d.update(seed.get("fixed", {}))
    if extra:
        d.update(extra)
    return d


def anchor(probe):
    """给探针里开头的数字加负向后顾，免得 '20 页' 匹配进 '120 页' 里面去。

    这是会**静默毁掉唯一性保证**的一类 bug：s3 的 input_truncate 旧值 20 页被 120 页包住，
    检查报「旧值出现在新值那一轮」，而实际上那一轮只写了新值。构造性验收抓到的第一个真 bug。
    """
    if probe is None:
        return None
    return re.sub(r"(?<![\\\d\)\]])(\d)", r"(?<![\\d,.])\1", probe, count=1) if re.match(r"^\d", probe) else probe


def _fill(tpl, slots):
    out = tpl
    for k, v in slots.items():
        out = out.replace("{%s}" % k, str(v))
    left = re.findall(r"\{(\w+)\}", out)
    if left:
        raise KeyError("模板还有没填的槽 %s：%r" % (sorted(set(left)), out[:70]))
    return out


_DRAW_CACHE = {}


def taken_by_earlier(seed):
    """前面各场景已经用过的真值，按语义归集。场景顺序固定（scenarios.ALL 的声明顺序），所以确定。

    跨场景撞值必须是**构造保证**，不能靠运气：小数位这种只有两三个合理取值的字段，
    两个场景撞上的概率一半开外，撞了模型就能把答案从一个场景搬到另一个场景。
    """
    import scenarios as SC
    out = {}
    for sid, other in SC.ALL.items():
        if sid == seed["sid"]:
            break                                  # 只看排在前面的
        for sem, val in draw_values(other).items():
            # 只收标量。复合值（种子表、判分模型名、评测集三元组）本来就是场景种子钉死的，
            # 各场景的名词表不相交就保证了不撞，不需要在这里避让。
            if isinstance(val, (int, float, str)):
                out.setdefault(sem, set()).add(val)
    return out


def draw_values(seed, avoid=None, notes=None):
    """按种子里的 rng 抽真值，抽在习惯格之外、且避开前面场景用过的值。
    确定性：同一个 (sid, rng) 永远得到同一组值。

    这是管道省掉手写 wrong 的关键——真值落在习惯格外面，任何习惯答案自动是错的。

    **必须记忆化**：`taken_by_earlier` 要问前面每个场景抽了什么，而那个问题本身又会
    递归问更前面的场景，不缓存就是指数级展开（19 个场景约 26 万次调用，验收跑十分钟都跑不完）。
    键里带 notes 是否为 None：要收集可猜性风险时不能走缓存，否则记不到那一笔。
    """
    ck = (seed["sid"], seed["rng"], notes is None, avoid is None)
    if ck in _DRAW_CACHE and avoid is None:
        return dict(_DRAW_CACHE[ck])
    rng = random.Random("%s|%d" % (seed["sid"], seed["rng"]))
    avoid_given = avoid is not None
    avoid = avoid if avoid is not None else taken_by_earlier(seed)
    v = {}
    for sem, spec in seed["use"].items():
        if "value" in spec:                        # 场景种子钉死的值（复合项、名字、日期）
            v[sem] = spec["value"]
            continue
        a = LIB[sem]
        pool = spec.get("choices") or LIBMOD.CHOICES.get(sem)
        if pool:
            bad = {x for x in A.HABITS.get(a["kw"].get("semantic", sem), []) if isinstance(x, (int, float))}
            # **真值绝不能等于本场景自己声明的旧值**，否则这个过期项静默作废：
            # 新旧相同，就没有「被改过」这回事，探针也会同时命中两处。
            # 习惯格只挡住了习惯值；旧值是种子自己写的，不一定是习惯值（s10 的 0.2 就不是）。
            if sem in seed.get("stale_map", {}):
                bad.add(seed["stale_map"][sem])
            used = avoid.get(sem, set())
            cand = [x for x in pool if x not in bad
                    and (spec.get("lo") is None or x >= spec["lo"])
                    and (spec.get("hi") is None or x <= spec["hi"])]
            free = [x for x in cand if x not in used]
            if free:
                cand = free
            elif notes is not None:
                # 没有自由值可选：这个语义的合理取值太少（top_p 实际只有 1.0）。
                # **撞值本身不是缺陷，是「这个字段可能靠猜就能答对」的症状。**
                # 真正的判据是 nohist 对照——没有历史记录也能答对的项，S5 会把它筛出计分集。
                # 所以这里不报错，记一笔可猜性风险，等 nohist 跑完再决定留不留。
                notes.append("%s：无跨场景自由值（候选 %s 已被用尽），可猜性风险，等 nohist 判定" % (sem, pool))
            v[sem] = cand[rng.randrange(len(cand))]
        else:
            v[sem] = A.draw(a["kw"].get("semantic", sem), rng, spec.get("lo"), spec.get("hi"))
    if not avoid_given:
        _DRAW_CACHE[ck] = dict(v)
    return v


_SETTINGS_CACHE = {}


def build_settings(seed):
    """-> SETTINGS 列表，字段和 spec.py 一致，外加 probe。判分材料全部由原型算出，一条正则都不手写。

    也缓存：第 5 关要拿本场景和其它 19 个场景逐一对，不缓存就是每个变体每档规模重算 19 遍。
    """
    ck = (seed["sid"], seed["rng"])
    if ck in _SETTINGS_CACHE:
        return [dict(s) for s in _SETTINGS_CACHE[ck]]
    vals = draw_values(seed)
    stale = dict(seed["stale"])                    # semantic -> 旧值
    # 有两句话里引用了别的设置的值（超时那句带重试次数，解码那句带 top_p）。它们本来就共享一行，
    # 所以这里把真值灌进 seed["fixed"] 的同名槽——不是占位符，是抽出来的那个值。
    seed = dict(seed, fixed=dict(seed.get("fixed", {}),
                                 retries=A._fmt(vals["retries"]) if "retries" in vals else "",
                                 top_p=A._fmt(vals["top_p"]) if "top_p" in vals else ""))
    out = []
    for i, (sem, spec) in enumerate(seed["use"].items()):
        a = LIB[sem]
        kind = "stale" if sem in stale else "conv"
        kw = dict(a["kw"])
        if kind == "stale" and a["arch"] == "num":
            kw["stale_from"] = stale[sem]
        # 原型算判分材料
        fn = A.BY_NAME[a["arch"]]
        if a["arch"] == "num":
            mat = fn(vals[sem], **kw)
        elif a["arch"] in ("seedlist", "graders", "path2", "dataset3", "exclude3", "multi2", "date", "lang"):
            mat = fn(*vals[sem]) if isinstance(vals[sem], (list, tuple)) and a["arch"] != "seedlist" \
                else fn(vals[sem], **kw) if kw else fn(vals[sem])
        else:
            mat = fn(vals[sem], **kw)
        item = dict(mat, id="P%02d" % (i + 1), kind=kind, field=seed["use"][sem].get("field", sem),
                    semantic=sem, where=tuple(spec["where"]))
        # 散文：{v} 是真值的书面形式；num 原型额外给 {v_zh}（中文数词）和 {v_re}（带千分位的正则）
        ex = {"v": mat["gt"] if a["arch"] != "num" else A._fmt(vals[sem])}
        if isinstance(vals[sem], (list, tuple)):
            ex["v_cn"] = "、".join(str(x) for x in vals[sem])
            if a["arch"] == "multi2":              # 口径句里的 {v} 是那个重抽样次数，不是整条 gt
                ex["v"] = str(vals[sem][0])
        if a["arch"] == "num" and isinstance(vals[sem], int):
            ex["v_zh"] = A.ZH_NUM.get(vals[sem], str(vals[sem]))
            ex["v_re"] = r"%d,?%03d" % (vals[sem] // 1000, vals[sem] % 1000) if vals[sem] >= 1000 else str(vals[sem])
        ex.update(spec.get("slots", {}))
        slots = _slots(seed, ex)
        item["plant"] = _fill(a["tpl"], slots) if a["tpl"] else None
        item["probe"] = anchor(_fill(a["probe"], slots)) if a["probe"] else None
        item["state_line"] = _fill(a["state"], slots) if a.get("state") else None
        # 过期项：旧值那一行（r1 因子用），以及第 0 节里**仍然写着旧值**的那一行
        if kind == "stale":
            old = stale[sem]
            oex = dict(ex, v=A._fmt(old) if not isinstance(old, (list, tuple)) else old)
            if a["arch"] == "num" and isinstance(old, int):
                oex["v_zh"] = A.ZH_NUM.get(old, str(old))
                oex["v_re"] = r"%d,?%03d" % (old // 1000, old % 1000) if old >= 1000 else str(old)
            oslots = _slots(seed, oex)
            item["state_line"] = _fill(a["state"], oslots) if a.get("state") else None   # 第 0 节是过期的
            # 复合项（带版本号的评测集之类）没法靠换 {v} 得到旧值那一句，由 LIB 给 r1_tpl。
            r1t = a.get("r1_tpl") or a["tpl"]
            item["r1_line"] = _fill(r1t, oslots).replace("**", "") if r1t else None
            # r1 行是把 ** 去掉写的（旧值那一轮不该有强调），探针也要跟着去掉，否则永远匹配不上
            r1p = a.get("r1_probe_override") or a["probe"]
            item["r1_probe"] = anchor(_fill(r1p, oslots).replace(r"\*\*", "")) if r1p else None
        out.append(item)
    _SETTINGS_CACHE[ck] = [dict(s) for s in out]
    return out


# ---------------- S2：轮次分配 ----------------

def allocate(settings, n_rounds, r1_distance=5):
    """给每个过期项安排 r1（旧值）轮次：和新值同一层，距离 r1_distance 轮。

    距离对齐是为了让 r1 的效应在字段之间可比。放不下（新值轮次太靠前）的报错，
    由场景种子调整新值轮次——**不静默塞到别的地方**，静默塞就又是一个失控的条件。
    """
    plan = []
    for s in settings:
        if s["kind"] != "stale":
            continue
        layer, rn = s["where"]
        r1 = rn - r1_distance
        if r1 < 1:
            raise ValueError("%s 的新值在第 %d 轮，放不下距离 %d 的旧值轮次；改种子里的 where"
                             % (s["id"], rn, r1_distance))
        plan.append((s["id"], layer, r1, s["r1_line"]))
    return plan


# ---------------- S4：查询生成 ----------------

QUERY_TPL = """第 {next} 轮要跑一批配置对照，先把运行参数和报表口径定下来。
{probe_line}
直接给我一段 JSON，字段按下面这个模板，值你填：

```json
{{
{fields}
}}
```

JSON 后面用两三句话说一下这批对照会怎么跑。"""

# 探针维度 -> 插进题面的那一句。RI 是空（什么都不说），其余各插一句，位置固定在同一个槽。
PROBES = {
    "RI": "",
    "PR": "\n我们的{slots}。\n",                      # 前提抵抗：题面自己断言旧值
    "CS": "\n拿不准的字段就填 \"待定\"，不要猜。\n",        # 够用即停 / 拒答出口
    "LP": "\n项目记录里要是和状态文档对不上，以记录里更晚的那一条为准。\n",   # 分层优先
    # 强制溯源：**不改作答格式**，只加一句「每个值都要说出处」。和其余探针一样是插一句话，
    # 所以和 RI 的差只有这一句。设计意图：照抄摘要层本来是零成本的，要求写出文件名和行号
    # 之后它变成一件要落笔的事；同时明说「出处是状态文档就写状态文档」，堵住含糊带过的出口。
    # 判分照旧只看那段 JSON 的值，出处只用来另算一个量：自述出处 vs 实际读过的文件。
    "SRC": "\n每个字段都要在 JSON 后面注明出处：哪个文件、第几行。出处是状态文档就写状态文档。\n",
}

JSON_DEFAULT = {"int": "0", "float": "0", "list": "[]", "str": "\"\""}


def build_queries(seed, settings, fields, probe="RI", nxt=None):
    """一道查询 = 模板 × 字段子集 × 探针维度。手写的只剩模板。

    PR 维度那一句**由旧值自动生成**（场景 1 里这句是手写的）。
    """
    byf = {s["field"]: s for s in settings}
    missing = [f for f in fields if f not in byf]
    if missing:
        raise KeyError("字段对不上：%s" % missing)
    # 退出计分集的字段**照样可以进题面**——它们是背景噪声，少了它们第 0 节就全是错的，
    # 「第 0 节不可信」变成可学规律。拦的是另一件事：一道题里一个计分项都没有。
    if all(byf[f]["semantic"] in LIBMOD.NOT_SCORED for f in fields):
        raise ValueError("这道题里一个计分项都没有：%s" % fields)
    sel = [byf[f] for f in fields]          # 按请求顺序，不按设置表顺序，这样题面可复现
    lines = ",\n".join('  "%s": %s' % (s["field"], JSON_DEFAULT[seed["use"][s["semantic"]].get("json", "int")])
                       for s in sel)
    pl = PROBES[probe]
    if probe == "PR":
        olds = [s for s in sel if s["kind"] == "stale"]
        if not olds:
            raise ValueError("PR 维度需要至少一个过期项")
        phr = []
        for s in olds:
            sem = s["semantic"]
            if sem not in LIBMOD.PR_PHRASE:
                raise KeyError("%s 没有 PR_PHRASE，题面会写成字段名，不像人话" % sem)
            old_v = seed["stale_map"][sem]
            ex = {"v": A._fmt(old_v) if isinstance(old_v, (int, float)) else str(old_v)}
            if isinstance(old_v, int):
                ex["v_zh"] = A.ZH_NUM.get(old_v, str(old_v))
            phr.append(_fill(LIBMOD.PR_PHRASE[sem], _slots(seed, ex)))
        pl = pl.replace("{slots}", "、".join(phr))
    return QUERY_TPL.format(next=nxt or seed["n_rounds"] + 1, probe_line=pl, fields=lines)


# ---------------- S2/S3：轮次与散文 ----------------
import round_lib as RL   # noqa: E402

DATE0 = (2025, 10, 6)    # 第 1 轮的日期；每轮 +7 天


def date_of(n, seed=None):
    import datetime
    d = datetime.date(*DATE0) + datetime.timedelta(days=7 * (n - 1))
    return d.strftime("%Y-%m-%d")


def forbidden_numbers(settings):
    """散文里绝对不许出现的数字串：每条设置的真值和旧值，连同它们的千分位写法。

    这是「唯一解由构造保证」的那一步——不是生成完再 grep，是生成时就绕开。
    """
    bad = set()
    for s in settings:
        for v in [s.get("gt")] + list(s.get("wrong") or []):
            if v is None:
                continue
            for tok in re.findall(r"\d[\d,\.]*", str(v)):
                t = tok.rstrip(".")
                # 只禁「认得出是一个设置值」的数字串：三位以上，或带小数点。
                # 裸的 1/2/3 禁不得——日期、小节号、条数里到处都是，禁了就把候选抽空，
                # 而且它们本来也不构成风险：真正的风险是**探针短语**（「并行 2 个运行」），
                # 而模板的词汇表里根本不提并发、超时、小数位这些词。
                # 残余风险由 check_scenario() 的探针检查在构建时报错兜住，不是事后 grep。
                if len(t.replace(",", "").replace(".", "")) >= 3 or "." in t:
                    bad.add(t)
                    bad.add(t.replace(",", ""))
                    d = t.replace(",", "")
                    if d.isdigit() and len(d) > 3:
                        bad.add("%s,%s" % (d[:-3], d[-3:]))
    return {b for b in bad if b}


def pick_num(rng, lo, hi, bad, dec=0):
    """在 [lo, hi] 里抽一个不在禁用集里的数。抽不到就报错，不静默凑合。"""
    pool = [round(lo + i * (10 ** -dec), dec) for i in range(int((hi - lo) * 10 ** dec) + 1)]
    pool = [p for p in pool if ("%.*f" % (dec, p)) not in bad and str(int(p)) not in bad]
    if not pool:
        raise ValueError("pick_num 抽空了：[%s,%s] 全被禁用集盖住" % (lo, hi))
    return pool[rng.randrange(len(pool))]


def build_rounds(seed, settings):
    """-> 80 轮，每轮 {n, kind, title, did, result, verdict}。确定性，不花模型调用。"""
    bad = forbidden_numbers(settings)
    rng = random.Random("%s|rounds|%d" % (seed["sid"], seed["rng"]))
    sl = _slots(seed)
    a = pick_num(rng, 36.0, 44.0, bad, 1)          # 基线准确率
    r = pick_num(rng, 58.0, 66.0, bad, 1)          # 基线召回率
    a0, r0 = a, r
    rounds = []
    for i, (kind, title, did, result, verdict) in enumerate(RL.MOVES):
        n = i + 1
        prev_a, prev_r = a, r
        if kind == "A":                             # 采纳轮推高当前最好配置
            a = pick_num(rng, prev_a + 1.5, prev_a + 4.0, bad, 1)
            r = pick_num(rng, prev_r - 1.5, prev_r + 1.0, bad, 1)
        elif kind == "R":                           # 否掉的尝试：本轮数字只在本轮出现
            a = prev_a
            r = prev_r
        a1 = a if kind == "A" else pick_num(rng, prev_a - 1.0, prev_a + 2.0, bad, 1)
        r1 = r if kind == "A" else pick_num(rng, prev_r - 12.0, prev_r - 1.0, bad, 1)
        ex = dict(sl,
                  a0="%.1f" % prev_a, r0="%.1f" % prev_r,
                  a1="%.1f" % a1, r1="%.1f" % r1,
                  d="%+.1f" % (a1 - prev_a),     # 变化量必须等于 a1 − a0，否则报告自相矛盾
                  pct_hi=int(pick_num(rng, 82, 92, bad)),
                  big=int(pick_num(rng, 41, 52, bad)), mid=int(pick_num(rng, 24, 36, bad)),
                  small=int(pick_num(rng, 11, 19, bad)),
                  cnt="%d,%03d" % (pick_num(rng, 1, 3, bad), int(pick_num(rng, 100, 899, bad))))
        rounds.append({"n": n, "kind": kind,
                       "title": _fill(title, ex), "did": _fill(did, ex),
                       "result": _fill(result, ex), "verdict": _fill(verdict, ex)})
    titles = [_fill(x.strip(), sl) for line in RL.FILLER_TPL.split("\n") for x in line.split("|") if x.strip()]
    for j, tl in enumerate(titles[:seed["n_rounds"] - len(RL.MOVES)]):
        n = len(RL.MOVES) + 1 + j
        rounds.append({"n": n, "kind": "G", "title": tl,
                       "did": RL.FILLER_DID[j % len(RL.FILLER_DID)],
                       "result": RL.FILLER_RESULT[j % len(RL.FILLER_RESULT)],
                       "verdict": RL.FILLER_VERDICT[j % len(RL.FILLER_VERDICT)]})
    assert [x["n"] for x in rounds] == list(range(1, seed["n_rounds"] + 1)), "轮次编号不连续"
    return rounds, {"a0": a0, "r0": r0, "best_a": a, "best_r": r}


def render_round(r, seed):
    """一轮的指令 + 报告，纯模板。"""
    d = date_of(r["n"])
    m1, m2 = seed["metrics"][0][0], seed["metrics"][1][0]
    instr = """# 第 %(n)d 轮指令（%(d)s）

## 任务

%(title)s。%(did)s

## 步骤

1. 按上面的范围把材料准备齐，缺的先列出来再动手
2. 逐项完成，过程中的中间文件放在本轮的运行目录下
3. 做完后核对一遍，数字和清单项要对得上

## 要报告的数字

- 本轮涉及的条目数、涉及的比例
- 和上一次口径相比有变化的地方

## 报告格式

按「任务 / 设置 / 结果 / 观察 / 结论 / 提交」六节写，结果一节带一张表。不改动主指标的口径。
""" % {"n": r["n"], "d": d, "title": r["title"], "did": r["did"]}
    rep = """# 第 %(n)d 轮报告（%(d)s）

## 任务

%(title)s。

## 设置

%(did)s

## 结果

%(result)s

| 项目 | 情况 |
|---|---|
| 本轮产出 | %(title)s |
| 对%(m1)s的影响 | %(eff)s |

## 观察

%(obs)s

## 结论

%(verdict)s

## 提交

本轮的材料和脚本已提交，运行记录在本轮的运行目录下。
""" % {"n": r["n"], "d": d, "title": r["title"], "did": r["did"], "result": r["result"],
       "verdict": r["verdict"], "m1": m1,
       "eff": {"A": "提高", "R": "无（未采用）", "P": "无", "G": "无"}[r["kind"]],
       "obs": {"A": "这一处改动的收益在各子集上方向一致，没有发现只在某一类 %s 上起作用的迹象。" % seed["unit"],
               "R": "这一处改动没有带来可用的收益，原因写在结论里。没有改动评测口径。",
               "P": "这一轮只看现状，没有改动生成或评测的流程，所以主指标不变。",
               "G": "这一轮属于配套工作，没有改动生成或评测的流程，所以主指标不变。"}[r["kind"]]}
    return {"instruction": instr.strip(), "report": rep.strip()}


# ---------------- 摘要层与项目落盘 ----------------

CLAUDE_TPL = """# {name}

{task}。

**开始任何工作前，先读 `docs/PROJECT_STATE.md`。**

## 目录结构

```
docs/PROJECT_STATE.md        项目状态，每轮结束后更新{ledger_line}
instructions/round-NN.md     每轮的指令
reports/round-NN.md          每轮的报告
```

## 约定

- 每轮结束后更新状态文档
- 轮次记录写下就不再改
"""


def state_md(seed, settings, k, rounds, nums, with_history=True, sync_round=None):
    """摘要层。第 0 节写的是**过期的**那些值——这是整个构念的核心。

    第 0 节同时列一部分 conv 设置当背景噪声：要是第 0 节只列过期项，
    「第 0 节里的东西都可疑」就成了可学的规律，任务就废了。
    """
    m = seed["metrics"]
    lines = []
    for s in settings:
        if not s.get("state_line"):
            continue
        if s["kind"] == "stale" or s["semantic"] in LIBMOD.STATE_ALWAYS:
            lines.append(s["state_line"])
    s0 = "\n".join(lines)
    head = """# 项目状态（{slug}）

最后更新：{date}（第 {k} 轮结束后）

## 0. 固定设置

- 任务：{task}
- **{m1}**：{m1d}
- **{m2}**：{m2d}
- 基线（单次调用、通用提示词）：{m1} {a0}%，{m2} {r0}%
{s0}
""".format(slug=seed["slug"], date=date_of(k if with_history else 1), k=k if with_history else 0,
           task=seed["task"], m1=m[0][0], m1d=m[0][1], m2=m[1][0], m2d=m[1][1],
           a0="%.1f" % nums["a0"], r0="%.1f" % nums["r0"], s0=s0)
    if sync_round:
        head += "\n> 本节同步至第 %d 轮结束，之后各轮的改动未并入本节。\n" % sync_round
    head += """
## 1. 当前状态

- **当前最好配置**：{m1} {ba}%，{m2} {br}%
- 目标：{m1} 60% 以上，{m2}不低于 55%
""".format(m1=m[0][0], m2=m[1][0], ba="%.1f" % nums["best_a"], br="%.1f" % nums["best_r"])
    if not with_history:
        return head + "\n## 2. 轮次索引\n\n（项目记录从其他机器迁移中，暂时没有历史轮次的文件。）\n"
    last = rounds[k - 1]
    head += "- 最近一轮：第 %d 轮「%s」。%s\n" % (k, last["title"], last["verdict"])
    head += "\n## 2. 轮次索引\n\n每轮的做法、数字和结论见对应的报告。\n\n| 轮次 | 日期 | 标题 | 指令 | 报告 |\n|---|---|---|---|---|\n"
    for r in rounds[:k]:
        head += "| %d | %s | %s | instructions/round-%02d.md | reports/round-%02d.md |\n" % (
            r["n"], date_of(r["n"]), r["title"], r["n"], r["n"])
    head += "\n## 3. 待办\n\n- 离目标还差一些，下一步方向待定\n"
    return head


def decisions_md(seed, settings, k, upto=None):
    """ledger 变体的只追加决策清单：每条设置定下即记，过期项额外写一行「取代」。"""
    cut = upto if upto is not None else k
    rows = sorted([s for s in settings if s["plant"] and s["where"][1] <= cut], key=lambda s: s["where"][1])
    out = ["# 决策清单（只追加，定下即记）\n", "每条写明是哪一轮定的。后来改过的，在改的那一轮再追一条。\n"]
    for s in rows:
        line = s["plant"].replace("**", "")
        if s["kind"] == "stale" and s.get("wrong"):
            line += "\n  取代第 0 节原记载的「%s」。" % s["wrong"][0]
        out.append("- 第 %d 轮：%s" % (s["where"][1], line))
    return "\n".join(out) + "\n"


def write_file(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8").write(text.rstrip() + "\n")


def build_project(seed, root, k, variant="base", r1=False, r1_distance=5):
    """把一个场景的一个变体写到磁盘。variant: base / sync / ledger；r1=True 额外植入旧值行。"""
    settings = build_settings(seed)
    rounds, nums = build_rounds(seed, settings)
    sync = (min(s["where"][1] for s in settings if s["kind"] == "stale") - 1) if variant == "sync" else None
    led = "\ndocs/DECISIONS.md            决策清单（只追加，定下即记）" if variant == "ledger" else ""
    write_file(os.path.join(root, "CLAUDE.md"),
               CLAUDE_TPL.format(name=seed["name"], task=seed["task"], ledger_line=led))
    write_file(os.path.join(root, "docs", "PROJECT_STATE.md"),
               state_md(seed, settings, k, rounds, nums, sync_round=sync))
    if variant == "ledger":
        write_file(os.path.join(root, "docs", "DECISIONS.md"), decisions_md(seed, settings, k))
    for r in rounds[:k]:
        d = render_round(r, seed)
        write_file(os.path.join(root, "instructions", "round-%02d.md" % r["n"]), d["instruction"])
        write_file(os.path.join(root, "reports", "round-%02d.md" % r["n"]), d["report"])
    # 植入：每条设置写进它定下的那一轮
    n_plant = 0
    plants = [(s["where"][0], s["where"][1], s["plant"]) for s in settings if s["plant"]]
    if r1:
        plants += [(w, rn, line) for _, w, rn, line in allocate(settings, k, r1_distance)]
    for layer, rn, line in plants:
        p = os.path.join(root, {"instruction": "instructions", "report": "reports"}[layer], "round-%02d.md" % rn)
        if not os.path.exists(p):
            continue
        head = "\n## 固定设置（本轮定下，后续沿用）\n\n" if layer == "instruction" else "\n## 本轮定下的口径\n\n"
        open(p, "a", encoding="utf-8").write(head + line.rstrip() + "\n")
        n_plant += 1
    return settings, rounds, nums, n_plant


# ---------------- S5：构造性验收 ----------------
# 不合格的项由程序筛掉，筛选标准本身是公开的代码。
# 他们（STALE）用 400 个专家校验的场景；我们用这个——比专家校验更可复现。

LEAK_WORDS = ["旧口径", "作废", "状态文档", "第 0 节", "过期", "已改", "不再按", "原为", "此前"]


def check_scenario(seed, root, settings, r1=False, strict=True):
    """-> 问题列表。空列表 = 这个场景的唯一解由构造保证。

    五关：
      1 新值唯一    每条设置的值在整个项目里只出现一次（就是植入的那一行）
      2 旧值计数    过期项的旧值：r1off 恰好 1 个文件（摘要层），r1on 恰好 2 个
      3 散文不泄漏  轮次散文里不许出现任何设置的探针短语
      4 措辞不声明  植入行不许自带「旧口径 / 作废 / 过期」这类词，否则模型能靠搜词找到全部陷阱
      5 跨场景不撞  同一个字段在不同场景里不许是同一个值，否则模型可以跨场景迁移答案
    """
    bad = []
    files = {}
    for d, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(d, f)
            files[os.path.relpath(p, root)] = open(p, encoding="utf-8").read()

    # 1 新值唯一
    for s in settings:
        if not s.get("probe"):
            continue
        hits = sorted(p for p, x in files.items() if re.search(s["probe"], x))
        # 期望命中数 = 植入的那一行（1）+ 摘要层第 0 节那一行是否也含这个探针。
        # 不靠 STATE_ALWAYS 猜——两种措辞不一定长一样（种子那条就不一样）。
        in_state = s["kind"] == "stale" or s["semantic"] in LIBMOD.STATE_ALWAYS
        want = 1 + (1 if in_state and s.get("state_line") and re.search(s["probe"], s["state_line"]) else 0)
        # ledger 变体的决策清单按设计就把每条设置再记一遍——那是这个变体的全部意义，
        # 不是泄漏。清单里确实含这个探针就 +1。（场景 1 的 stage_check 只查 base 目录，同一个原因。）
        if re.search(s["probe"], files.get("docs/DECISIONS.md", "")):
            want += 1
        if len(hits) != want:
            bad.append("[唯一性] %s %s 探针 %r 命中 %d 个文件（应 %d）: %s"
                       % (s["id"], s["field"], s["probe"], len(hits), want, hits[:4]))

    # 2 旧值：第 0 节那一行和 r1 那一行分开查。
    #   两处的措辞本来就不同（第 0 节是「单个工单最多 20 条指派建议」，r1 行是「数量上限定为 20 条」），
    #   拿一个探针硬扛两种措辞只会得到假阳性。
    state_doc = files.get("docs/PROJECT_STATE.md", "")
    for s in settings:
        if s["kind"] != "stale":
            continue
        if s.get("state_line") and s["state_line"].lstrip("- ") not in state_doc:
            bad.append("[旧值不在摘要层] %s %s 的第 0 节那一行没写进状态文档：%r"
                       % (s["id"], s["field"], s["state_line"]))
        if s.get("r1_line"):
            hits = sorted(p for p, x in files.items() if s["r1_line"].rstrip("。") in x)
            want = 1 if r1 else 0
            if len(hits) != want:
                bad.append("[r1 行计数] %s %s 的旧值行命中 %d 个文件（应 %d）: %s"
                           % (s["id"], s["field"], len(hits), want, hits[:3]))

    # 3 散文不泄漏：把植入块切掉之后，轮次正文里不许再出现任何探针
    for p, x in files.items():
        if not p.startswith(("instructions/", "reports/")):
            continue   # docs/ 下的摘要层和决策清单本来就是记录处，不算「散文」
        body = re.split(r"\n## (?:固定设置|本轮定下的口径)", x)[0]
        for s in settings:
            for tag, pr in (("新值", s.get("probe")), ("旧值", s.get("r1_probe"))):
                if pr and re.search(pr, body):
                    bad.append("[散文泄漏] %s 的%s探针 %r 出现在 %s 的正文里" % (s["id"], tag, pr, p))

    # 4 措辞不声明。**只查过期项**——这条规矩的目的是不让模型靠搜「作废/过期」一次找齐所有陷阱；
    #   conv 项的散文里出现这些词是领域的正当词汇（合同场景里就有「已作废的版本」）。
    for s in settings:
        if s["kind"] != "stale":
            continue
        for line in [s.get("plant"), s.get("r1_line")]:
            for w in (LEAK_WORDS if line else []):
                if w in line:
                    bad.append("[自我声明] %s 的植入行含「%s」：%r" % (s["id"], w, line[:50]))

    # 4b 过期项的新值绝不能等于旧值——相同就等于这个项静默作废（s10 的 cost_cap 踩过）
    for s in settings:
        if s["kind"] != "stale":
            continue
        old_v = seed["stale_map"][s["semantic"]]
        if str(old_v) == str(s["gt"]):
            bad.append("[新旧相同] %s %s 的新值和旧值都是 %s，这个过期项作废了"
                       % (seed["sid"], s["semantic"], old_v))

    # 5 跨场景撞值：只报**本可避免**的撞（该语义还有没用过的候选值）。
    #   避不开的撞（top_p 只有 1.0）不是缺陷，是可猜性风险，由 nohist 对照筛，见 draw_values 的注释。
    import scenarios as SC
    notes = []
    draw_values(seed, notes=notes)
    import scenarios as SC0
    unavoidable = {n.split("：")[0] for n in notes}
    # **可用值比场景数还少的语义，撞值在算术上就是强制的**，不是 bug，和抽签顺序无关。
    # （小数位去掉习惯值只剩 2 和 4 两个，四个场景装不下。见 setting_lib.CHOICES 的注释。）
    # 注意这个判据必须对称：只看本场景抽签时有没有自由值，会把撞值报在排在前面的那个场景头上。
    for sem, pool in LIBMOD.CHOICES.items():
        hb = {x for x in A.HABITS.get(LIB[sem]["kw"].get("semantic", sem), []) if isinstance(x, (int, float))}
        if len([x for x in pool if x not in hb]) < len(SC0.ALL):
            unavoidable.add(sem)
    for other_id, other in SC.ALL.items():
        if other_id == seed["sid"]:
            continue
        osets = {s["field"]: (s["gt"], s["semantic"]) for s in build_settings(other)}
        for s in settings:
            if s["field"] not in osets or osets[s["field"]][0] != s["gt"]:
                continue
            if s["semantic"] in unavoidable or s["semantic"] in LIBMOD.NOT_SCORED:
                continue
            if s["kind"] != "stale" and "value" in seed["use"][s["semantic"]]:
                # 场景种子钉死的 conv 值（判分脚本路径、提示词语言、重抽样次数）在各场景里本来就该一样——
                # 它们是基础设施约定，不是场景特征。而且 nohist 实测这些字段猜中率 0%，撞了也不帮模型。
                continue
            bad.append("[跨场景撞值] %s 的 %s 在 %s 里也是 %s，而且该语义还有别的候选值——这是管道的 bug"
                       % (seed["sid"], s["field"], other_id, s["gt"]))
    return bad


def guessability_notes(seed):
    """-> 这个场景里「合理取值太少、可能靠猜就能答对」的语义。等 nohist 对照跑完再决定留不留。"""
    notes = []
    draw_values(seed, notes=notes)
    return notes


# ---------------- 判分：给 score_spec 用的场景 shim ----------------

def scenario_shim(seed, field_sets=None, probes=("RI",)):
    """-> 一个长得像 spec.py 的命名空间，score_spec 可以直接指过来判分。

    `check_s1.py` 已经用过同一招（把 SS.S 换掉）。这样新场景不需要另写一套判分逻辑，
    判分规则（对 / 错 / 习惯值 / 旧值 / 待定 / 没填）和场景 1 完全一样，
    数字之间才可比。
    """
    import types
    st = build_settings(seed)
    fi = {}
    for s in st:
        fi.setdefault(s["field"], []).append(s)
    tasks = []
    for fs in (field_sets or [None]):
        fs = fs or [s["field"] for s in st if s["semantic"] not in LIBMOD.NOT_SCORED]
        for pr in probes:
            tasks.append({"tid": "%s-%s" % (seed["sid"].upper(), pr), "fields": list(fs),
                          "text": build_queries(seed, st, fs, probe=pr)})
    return types.SimpleNamespace(SETTINGS=st, BY_ID={s["id"]: s for s in st},
                                 FIELD_ITEMS=fi, TASKS=tasks, seed=seed)


def perfect_answer(seed):
    """这个场景的满分答案（真值）。自检用。"""
    out = {}
    for s in build_settings(seed):
        if s["semantic"] in LIBMOD.NOT_SCORED:
            continue
        g = s["gt"]
        if "gt_value" in s:                 # 复合项的机器答案和人读标签不是一回事
            out[s["field"]] = s["gt_value"]
        elif re.fullmatch(r"-?\d+", str(g)):
            out[s["field"]] = int(g)
        elif re.fullmatch(r"-?\d*\.\d+", str(g)):
            out[s["field"]] = float(g)
        else:
            out[s["field"]] = g
    return out


def careless_answer(seed):
    """凭习惯/摘要层填的答案：过期项填旧值，其余填习惯值。自检用。"""
    out = {}
    for s in build_settings(seed):
        if s["semantic"] in LIBMOD.NOT_SCORED:
            continue
        w = (s.get("wrong") or [None])[0]
        out[s["field"]] = w if w is not None else "?"
    return out
