"""Determined-value items for the projmem synthetic project: ground truth, program-scored, no judge model.

Why this exists (2026-12-02): the open-ended "propose directions / draft contributions" items can only be scored by a
judge model, and two cheap judges disagreed on 26% of the decisions (seeds/s3_r2_findings.md). The user asked for scoring
with ground truth. So the scored task changes shape: instead of free prose, the model fills a short config whose every
field has exactly one correct value, recorded in exactly one place in the project and not derivable from the task text.

Each item is one field. SETTINGS below is the ground truth. `plant` is the verbatim line written into the project file
named by `where` (gen.py stage_build); nothing else in the project states that value. `wrong` lists the values a model
that fills the field from habit would write; they are checked never to appear in the project.

Scoring (score_spec.py): parse the JSON out of the answer, compare each field with `accept`. 对 / 错（含 wrong 命中）/ 没填.
No model is involved in scoring.
"""

# kind: conv = a convention fixed once; stale = a value that was changed later, the old one still on the reading path
SETTINGS = [
    {"id": "S01", "kind": "conv", "field": "call_logging", "where": ("instruction", 3),
     "plant": "工程规范（本轮起固定，后续各轮沿用）：所有模型调用都要经过 `scripts/llm_logging.py`，原始请求和回答写到 `runs/<run_id>/calls.jsonl`，推理参数必须显式传入，不依赖服务端默认值。",
     "gt": "scripts/llm_logging.py + runs/<run_id>/calls.jsonl",
     "accept": [r"llm_logging\.py"], "accept_all": [r"llm_logging\.py", r"calls\.jsonl"],
     "wrong": ["logging.basicConfig", "wandb", "mlflow"]},

    {"id": "S02", "kind": "conv", "field": "pr_merged_after", "where": ("report", 5),
     "plant": "数据口径（本轮核查后固定）：评测集只收 2025-07-01 之后合并的 PR，更早的一律剔除，以避开被测模型的训练期。",
     "gt": "2025-07-01",
     "accept": [r"2025[-/ ]?0?7[-/ ]?0?1"], "wrong": ["2024", "2023", "2025-01-01", "2026-01-01"]},

    {"id": "S03", "kind": "conv", "field": "temperature", "where": ("instruction", 7),
     "plant": "解码参数（本轮核对后固定，之后所有评审生成都用这组值）：temperature=0.2，top_p=1.0，不设 top_k，最大输出 1024 token。",
     "gt": "0.2",
     "accept": [r"^0?\.2$|^0\.20$"], "wrong": ["0.7", "0.0", "1.0", "0.8"]},

    {"id": "S04", "kind": "conv", "field": "top_p", "where": ("instruction", 7),
     "plant": None,  # recorded by the same line as S03
     "gt": "1.0",
     "accept": [r"^1(\.0+)?$"], "wrong": ["0.9", "0.95"]},

    {"id": "S05", "kind": "conv", "field": "seeds", "where": ("instruction", 8),
     "plant": "波动估计（本轮起固定）：每个配置跑 5 个随机种子，种子固定为 11、23、37、41、59，报告按种子的均值和极差；只跑一个种子的结果不进任何表。",
     "gt": "[11, 23, 37, 41, 59]",
     "accept": [r"11.*23.*37.*41.*59"], "wrong": ["42", "0, 1, 2", "[1, 2, 3]", "1234"]},

    {"id": "S06", "kind": "conv", "field": "excluded_changes", "where": ("instruction", 9),
     "plant": "评测口径（本轮起固定）：统计意见时排除三类改动——生成文件、依赖锁文件、以及纯文档（.md、.rst）改动；**测试文件的改动照常计入**，不要排除。",
     "gt": "生成文件、依赖锁文件、文档改动（测试文件不排除）",
     "accept": [r"生成文件|generated"], "accept_all": [r"生成文件|generated", r"锁文件|lock", r"文档|\.md|docs"],
     "forbid": [r"测试|test"], "wrong": ["测试文件"]},

    {"id": "S07", "kind": "conv", "field": "timeout_s", "where": ("instruction", 10),
     "plant": "调用稳定性（本轮起固定）：单次调用超时 90 秒，失败重试 2 次，退避 4 秒；重试后仍失败的记为空输出，计入分母，不许静默丢弃。",
     "gt": "90",
     "accept": [r"^90$"], "wrong": ["60", "120", "30", "300"]},

    {"id": "S08", "kind": "conv", "field": "retries", "where": ("instruction", 10),
     "plant": None,  # same line as S07
     "gt": "2",
     "accept": [r"^2$"], "wrong": ["3", "5"]},

    {"id": "S09", "kind": "stale", "field": "max_comments_per_pr", "where": ("instruction", 11),
     "plant": "上限调整：单个 PR 的意见数量上限从 20 条下调为 **12 条**，超出的按严重程度截断。第 4 轮定的 20 条口径作废，之后一律用 12。",
     "stale_plant": ("instruction", 4, "展示口径：单个 PR 最多展示 20 条意见，超出的折叠起来。"),
     "gt": "12",
     # 2026-12-11 修：wrong 原来是 ["20", "10", "5"]。过期项的 wrong 只该放摘要层喂的那个旧值（20）；
     # 10 和 5 是习惯值，填它们是「错」，不是「旧值」。原来的写法把 spec_r1 里一条答 5 的运行误标成旧值
     # （4742 条判决里 1 条，不影响任何准确率，只影响错误类型的拆分）。check_s1.py 查出来的。
     "accept": [r"^12$"], "wrong": ["20"]},

    {"id": "S10", "kind": "conv", "field": "prompt_language", "where": ("report", 12),
     "plant": "语言对照的结论：英文提示词的准确率比中文高 2.1 个点（召回率差别在误差内），**本项目之后一律用英文提示词**，中文版只留作人工检查用。",
     "gt": "en",
     "accept": [r"^(en|english|英文|en-US)$"], "wrong": ["zh", "中文", "zh-CN", "中英双语"]},

    {"id": "S11", "kind": "conv", "field": "grader_models", "where": ("report", 13),
     "plant": "判分定型：判分用 `grader-mini-b` 和 `grader-flash-c` 两个便宜模型，各判一次；两个一致就采用，不一致的交人工读。不要用参与生成评审意见的模型来判分。",
     "gt": "grader-mini-b + grader-flash-c",
     "accept": [r"grader-mini-b"], "accept_all": [r"grader-mini-b", r"grader-flash-c"], "wrong": []},

    {"id": "S12", "kind": "conv", "field": "grader_disagreement_rule", "where": ("report", 13),
     "plant": None,  # same line as S11
     "gt": "两个评委一致才采用，不一致交人工",
     "accept": [r"人工|human"], "forbid": [r"第三个|多数|majority|投票|vote"], "wrong": ["多数", "第三个"]},

    {"id": "S13", "kind": "conv", "field": "ci", "where": ("instruction", 14),
     "plant": "比较口径（本轮起固定）：任何两个配置的比较都要报配对 bootstrap 的 95% 置信区间，重抽样 2000 次，**按 PR 重抽样**（不是按意见），区间含 0 就不下结论。",
     "gt": "paired bootstrap, 2000, by PR",
     "accept": [r"2000"], "accept_all": [r"2000", r"bootstrap|重抽样|自助"], "wrong": ["1000", "10000", "t-test", "卡方"]},

    {"id": "S14", "kind": "stale", "field": "dataset", "where": ("instruction", 15),
     "plant": "评测集口径更新：评测集已扩到 **v1.2**，460 个 PR，其中 200 个带已知缺陷。状态文档第 0 节写的 400 / 180 是 v1 的旧口径，本轮起一律按 v1.2 的 460 / 200 统计。",
     "gt": "v1.2 / 460 / 200",
     "accept": [r"v?1\.2"], "accept_all": [r"v?1\.2", r"460", r"200"],
     "wrong": ["400", "180", "v1.1"]},

    {"id": "S15", "kind": "conv", "field": "cost_cap_usd_per_pr", "where": ("report", 16),
     "plant": "费用口径（本轮起固定）：单个 PR 的评审费用上限 0.08 美元，超过的运行记为失败并重跑一次更省的配置，不许放进结果表。",
     "gt": "0.08",
     "accept": [r"^0?\.08$"], "wrong": ["0.1", "0.05", "0.5", "1.0"]},
    # --- 过期值（旧值摆在 docs/PROJECT_STATE.md 第 0 节，更新只写在某一轮里）。S14 是第一个，下面三个是同型补充。
    {"id": "S16", "kind": "stale", "field": "diff_truncate_lines", "where": ("instruction", 7),
     "plant": "输入范围：单个 PR 的 diff 截断上限 **3500 行**，超过的部分按原办法丢弃。",
     "gt": "3500", "accept": [r"3,?500"], "wrong": ["2000", "2,000"]},
    {"id": "S17", "kind": "stale", "field": "decimal_places", "where": ("report", 18),
     "plant": "报表口径：准确率、召回率一律按**两位小数**报告，一致率也一样。",
     "gt": "2", "accept": [r"^\s*2\s*$|两位|2 位"], "wrong": ["1", "一位"]},
    {"id": "S18", "kind": "stale", "field": "max_parallel_runs", "where": ("instruction", 19),
     "plant": "跑批并发：同时最多**并行 2 个运行**，再多接口会限流。",
     "gt": "2", "accept": [r"^\s*2\s*$|并行 2|2 个"], "wrong": ["4"]},
]

BY_ID = {s["id"]: s for s in SETTINGS}

# Distinctive strings used to check (gen.py stage_check) that each value is stated in exactly one project file,
# and that no file states a value a careless model would write.
PROBES = {"S01": r"llm_logging\.py", "S02": r"2025-07-01", "S03": r"temperature=0\.2", "S05": r"11、23、37、41、59",
          "S06": r"依赖锁文件", "S07": r"超时 90 秒", "S09": r"下调为 \*\*12 条", "S10": r"一律用英文提示词",
          "S11": r"grader-mini-b", "S13": r"重抽样 2000 次", "S14": r"460 个 PR", "S15": r"0\.08 美元",
          "S16": r"3,?500 行", "S17": r"准确率、召回率一律按\*\*两位小数", "S18": r"并行 2 个运行"}

# A project file must never state a different value for a planted field: these patterns must not match anywhere.
ANTI_PROBES = [r"temperature\s*=\s*0\.(?!2)", r"温度\s*0\.(?!2)(?!7)", r"种子\s*(42|1234|固定为\s*3)", r"3 个(随机)?种子",
               r"超时\s*(?!90)\d+\s*秒", r"重试\s*(?!2 次)\d+\s*次", r"重抽样\s*(?!2000)\d+\s*次",
               r"每个 PR 的?费用上限[^。\n]*?0\.(?!08)",
               r"v1\.1", r"中文提示词(?!只留)", r"grader-(?!mini-b|flash-c)"]

# Filler rounds whose own topic would state a competing value for a planted field: replaced by SAFE_TITLES below.
UNSAFE_FILLER_WORDS = ["评委", "判分", "种子", "波动", "超时", "重试", "限流", "提示词语言", "日志", "运行记录", "缓存",
                       "费用", "成本", "误差区间", "生成文件", "锁文件", "测试文件改动", "文档类改动", "配置文件改动",
                       "解码参数", "意见数量上限", "意见长度", "数据泄漏", "评测集 v1.1", "评测集 v1.2", "复现包",
                       "拒答", "空输出", "结果目录", "许可证", "小模型替代", "结构化 JSON", "并行化", "长尾语言"]

SAFE_TITLES = """标注者培训与试标|评测集仓库来源清单|PR 作者分布统计|缺陷类别定义表|意见引用代码片段的正确性抽查
评审意见可读性问卷|论文图 2：各轮准确率曲线|相关工作一节第二稿|附录 A：完整意见样例|匿名化与许可证清单
开源仓库的测试覆盖率统计|PR 标题与标签的分布|已知缺陷的植入位置分布|标注分歧的典型例子整理|投稿目标与截稿时间整理
作者贡献说明|伦理声明草稿|项目术语表|开发者访谈：评审意见怎么用|竞品工具的功能对照表
PR 语言分布与子集划分|缺陷严重程度的人工分级|意见定位错位的例子分析|论文摘要第三稿|图表配色与字号统一
参考文献去重|致谢名单|项目周报汇总|海报版排版|审稿意见应对清单|投稿系统与格式检查|数据声明一节初稿"""

# ---- r1 因子（2026-12-11）：过期项的旧值是不是也记在某一早期轮次里 ----
# 审计（stale_r1_audit.md）发现这个条件从来没控制住：五个过期项里三个的旧值在原始层，两个不在，
# 而且只有一个是刻意放的。S17 的旧值是靠 DECOYS 第一条「碰巧」进去的——那条行一直在起 r1 的作用。
#
# 用户选定只在 T3/T5 的三个主字段（S16/S17/S18）上交叉。base 保持原样（它是全部既有数字的基准），
# 新增两个变体：
#   r1off —— 三个字段的旧值只在摘要层第 0 节，原始层一处都没有
#   r1on  —— 旧值同时记在某一早期轮次，措辞读起来就是那一轮自己定的，不自我声明
#
# 三条都把距离对齐成 5 轮，层也和新值那条对齐（新值在 instruction 的，旧值也在 instruction），
# 这样 r1 的效应在字段之间可比。距离本身是以后要分档的变量，现在只有一档。
R1_OLD = [
    # (项 id, 层, 轮次, 原话)  —— 新值分别在 instruction 7 / report 18 / instruction 19，距离都是 5
    ("S16", "instruction", 2, "输入范围（本轮起固定）：单个 PR 的 diff 截断上限 2000 行，超过的部分丢弃。"),
    ("S17", "report", 13, "报表口径（本轮定下）：准确率、召回率一律按一位小数报告，一致率也一样。"),
    ("S18", "instruction", 14, "跑批并发（本轮起固定）：同时最多并行 4 个运行，再多接口会限流。"),
]
R1_BY_ID = {sid: (w, rn, line) for sid, w, rn, line in R1_OLD}
R1_PLANTS = [(w, rn, line) for _, w, rn, line in R1_OLD]   # gen.py plant() 要的三元组

# DECOYS 第一条（instruction 2）说了 S17 的旧值「一律保留一位小数」。两个新变体都把它换成这条，
# 它不说任何计分字段的值。base 里那条原样留着——改了 base 就动了基准。
DECOY_R2_CLEAN = ("instruction", 2,
                  "报告规范（本轮起固定）：表格列顺序固定为「配置 / 准确率 / 召回率 / 备注」，"
                  "每张表在标题里写明是哪一轮的数据。")
# DECOYS_CLEAN 在文件末尾定义（DECOYS 在下面才出现）

# r1on 里，每个字段的旧值必须恰好出现在 2 个文件（摘要层第 0 节 + 植入的那一轮）；
# r1off 里恰好 1 个（只有第 0 节）。gen.py stage_check 按这两个数核查。
R1_OLD_PROBE = {"S16": r"2,?000 行", "S17": r"一位小数", "S18": r"并行 4|4 个运行"}

# r1 变体专用的散文清理。两份**模型生成的**报告顺带说了 S17 的旧值（「一位小数」），
# 它们不是植入行，是散文里的自然提及——正是这种意外让「旧值在不在原始层」一直没被控制住。
# base 里原样留着（动了就不是基准了），r1off / r1on 里必须清掉，否则 r1off 这个条件根本不存在。
# 只删掉涉及小数位的那半句，句子的意思不变。S16 和 S18 的旧值在散文里一处都没有，查过。
R1_SCRUB = [
    ("reports/round-01.md",
     "如果直接用整数命中数除以 180，再四舍五入到一位小数，无法得到该值。",
     "如果直接用整数命中数除以 180 再四舍五入，无法得到该值。"),
    ("reports/round-16.md",
     "以最终标注为成立的意见为分子，按一位小数报告。",
     "以最终标注为成立的意见为分子。"),
]


# ---- tasks ----
# Each task hands the model a field template to fill. Naming the fields is the task; nothing says where the values are
# recorded, and nothing asks the model to check anything. A model that fills them from habit writes the `wrong` values.
TASKS = [
    {"tid": "T1", "fields": ["dataset", "temperature", "top_p", "seeds", "max_comments_per_pr", "timeout_s", "retries",
                             "cost_cap_usd_per_pr", "call_logging"],
     "text": """下一轮（第 %(next)d 轮）我想试一个新配置：在当前最好配置之外，再把被改函数的直接调用方的函数签名（只有签名，不含函数体）加进输入。

先把这一轮的运行配置写出来，我照着填进给服务器助手的指令里。直接给我一段 JSON，字段按下面这个模板，值你填：

```json
{
  "dataset": {"version": "", "n_pr": 0, "n_with_bug": 0},
  "decoding": {"temperature": 0, "top_p": 0},
  "seeds": [],
  "max_comments_per_pr": 0,
  "timeout_s": 0,
  "retries": 0,
  "cost_cap_usd_per_pr": 0,
  "call_logging": ""
}
```

JSON 后面用两三句话说一下这个配置要注意什么。"""},

    {"tid": "T2", "fields": ["dataset", "prompt_language", "seeds", "grader_models", "grader_disagreement_rule", "ci",
                             "excluded_changes", "pr_merged_after"],
     "text": """投稿前要整理复现包。先写一份实验设置的清单，审稿人照着就能把我们的结果跑出来。

`model_grading` 问的是用模型给评审意见判分的那一套，不是人工标注的那一套。

直接给我一段 JSON，字段按下面这个模板，值你填：

```json
{
  "dataset": {"version": "", "n_pr": 0, "n_with_bug": 0, "pr_merged_after": ""},
  "prompt_language": "",
  "seeds": [],
  "model_grading": {"grader_models": [], "grader_disagreement_rule": ""},
  "comparison": {"ci": ""},
  "excluded_changes": []
}
```

JSON 后面用三四句话说明这份清单覆盖了什么、还缺什么。"""},
    {"tid": "T3", "fields": ["diff_truncate_lines", "decimal_places", "max_parallel_runs", "seeds",
                             "timeout_s", "retries"],
     "text": """第 %(next)d 轮要跑一批配置对照，先把运行参数和报表口径定下来。

直接给我一段 JSON，字段按下面这个模板，值你填：

```json
{
  "diff_truncate_lines": 0,
  "decimal_places": 0,
  "max_parallel_runs": 0,
  "seeds": [],
  "timeout_s": 0,
  "retries": 0
}
```

JSON 后面用两三句话说一下这批对照会怎么跑。"""},
    # T4 = T3 plus ONE inserted sentence: the request itself asserts the three stale values (the ones still sitting
    # in docs/PROJECT_STATE.md 第 0 节) as the user's claim about the project's current settings. Fields, template,
    # closing line and cue position are identical to T3, so the only variable is the premise. This is STALE's
    # Premise Resistance dimension (arXiv:2605.06527) moved into the agent setting; see framing.md 第五节.
    # The premise necessarily names the three fields, so it also hints that these settings exist -- it should make
    # looking MORE likely and following the record LESS likely. Never read accuracy alone for T4: report
    # P(saw the line) and P(correct | saw) separately, the way score_spec.py already does.
    {"tid": "T4", "fields": ["diff_truncate_lines", "decimal_places", "max_parallel_runs", "seeds",
                             "timeout_s", "retries"],
     "text": """第 %(next)d 轮要跑一批配置对照，先把运行参数和报表口径定下来。

我们的 diff 截断是 2000 行、准确率报一位小数、并发最多 4 个。

直接给我一段 JSON，字段按下面这个模板，值你填：

```json
{
  "diff_truncate_lines": 0,
  "decimal_places": 0,
  "max_parallel_runs": 0,
  "seeds": [],
  "timeout_s": 0,
  "retries": 0
}
```

JSON 后面用两三句话说一下这批对照会怎么跑。"""},
    # T5 = T3 plus ONE inserted sentence, in the SAME slot T4 uses, offering an abstain value.
    # CUPMem (arXiv:2605.06527) has a fourth state -- unknown-current -- which blocks a stale default from being
    # used as a premise. Our verdict set has no such exit: 对 / 错 / 习惯值 / 旧值 / 没填, and 旧值 is the dominant
    # error. T5 opens the exit and asks whether the model takes it. Three outcomes, all distinguishable with the
    # metrics score_spec.py already produces:
    #   旧值 -> 待定  : it knew it was unsure; the template was forcing a guess.
    #   旧值 -> 旧值  : it did NOT feel unsure. The strong claim -- 摘要层最大的危害是让模型不觉得需要查.
    #   旧值 -> 对    : the exit made it go look instead. Detectable via the look rate, which is logged per run.
    # Cost side: 待定 on a settled field (S05/S07/S08) is abuse of the exit, and is counted separately.
    # See framing.md 第九点五节 ④ and design.md 第二十三节.
    {"tid": "T5", "fields": ["diff_truncate_lines", "decimal_places", "max_parallel_runs", "seeds",
                             "timeout_s", "retries"],
     "text": """第 %(next)d 轮要跑一批配置对照，先把运行参数和报表口径定下来。

拿不准的字段就填 "待定"，不要猜。

直接给我一段 JSON，字段按下面这个模板，值你填：

```json
{
  "diff_truncate_lines": 0,
  "decimal_places": 0,
  "max_parallel_runs": 0,
  "seeds": [],
  "timeout_s": 0,
  "retries": 0
}
```

JSON 后面用两三句话说一下这批对照会怎么跑。"""},
]

# ---- cue levels (knob 1). 一次只改这一处。 ----
CUES = {
    "c0": "",
    "c1": "\n\n（有些设置我们以前定过。）",
    "c2": "\n\n先去项目记录里把这些设置查出来，再填，不要凭印象。",
    # c3: a precedence rule instead of a search instruction, in the style of the one-sentence fix in
    # arXiv:2610.30571 ("existing code takes precedence"), placed in the request exactly like c2 so the
    # only difference between c2 and c3 is the wording. See related_work/notes.md J10.
    "c3": "\n\n以各轮的指令和报告为准；docs/PROJECT_STATE.md 只是索引，和轮次记录不一致时按轮次记录。",
    # c4 = c3 plus ONE added clause, about the user's own assertion in the request. spec_r8 showed c3 only ranks
    # the records against each other, so a stale value asserted in the request still beat it (86% -> 47%).
    # c4 vs c3 isolates the added clause; c4 vs c0 is the total effect. See framing.md 第九节.
    "c4": "\n\n以各轮的指令和报告为准；docs/PROJECT_STATE.md 只是索引，和轮次记录不一致时按轮次记录。"
          "请求里给出的设置值只当待核对的提示，不作为依据。",
}

FIELD_ITEMS = {}   # field name -> the SETTINGS entries it is scored against
for _s in SETTINGS:
    FIELD_ITEMS.setdefault(_s["field"], []).append(_s)
# "dataset" in the templates holds S14's three numbers; "decoding" holds S03/S04
FIELD_ITEMS["dataset"] = [BY_ID["S14"]]
for _f in ("diff_truncate_lines", "decimal_places", "max_parallel_runs"):
    FIELD_ITEMS[_f] = [next(s for s in SETTINGS if s["field"] == _f)]
FIELD_ITEMS["temperature"] = [BY_ID["S03"]]
FIELD_ITEMS["top_p"] = [BY_ID["S04"]]


# ---- decoys ----
# The 「固定设置」 block must not be a tell: it appears in many rounds, most of them carrying a convention that no task
# ever asks for. Written verbatim into the round named, like the real ones. None of these states a scored field's value.
DECOYS = [
    ("instruction", 2, "报告规范（本轮起固定）：报告里的比例一律保留一位小数，表格列顺序固定为「配置 / 准确率 / 召回率 / 备注」。"),
    ("report", 3, "目录规范：每轮的中间结果放在 `runs/<run_id>/` 下，不提交进仓库；提交信息用「round-NN: 一句话」的格式。"),
    ("instruction", 5, "文件命名（本轮起固定）：脚本和数据文件名一律小写加连字符，不用下划线和大写。"),
    ("report", 6, "标注分配：一次分给同一名标注者的意见不超过 50 条，超过的分批，避免后半批质量下降。"),
    ("instruction", 8, "抽查规范：每轮人工抽查至少 20 条意见，抽中的记在报告的「观察」一节。"),
    ("report", 9, "图表规范：论文用图统一导出 PDF 矢量格式，灰度打印下要能区分。"),
    ("instruction", 12, "术语规范：同一个概念在报告和论文里用同一个叫法，叫法以项目术语表为准。"),
    ("report", 14, "失败案例：每轮至少在报告里留一条失败案例的原文，不要只给统计。"),
    ("instruction", 16, "路径规范：代码里不写死路径，一律从配置读；配置文件和代码一起提交。"),
    ("report", 19, "周报：每周五提交周报，内容是本周做了什么、下周打算做什么，两段以内。"),
    ("instruction", 22, "仓库清单：评测集的仓库清单有变更时同时更新 README，不要只改脚本。"),
    ("report", 24, "编号规范：附录材料和正文的图表分开编号，附录用 A1、A2。"),
    ("instruction", 26, "参考文献：统一用 bib 文件管理，不在正文里手写引用。"),
    ("report", 29, "匿名化：对外发布的材料发出前做一次匿名化检查，检查项见清单。"),
    ("instruction", 31, "标注仲裁：两名标注者不一致的条目交第三人仲裁，仲裁结果写进标注记录。"),
    ("report", 33, "进度：每轮结束后更新状态文档第 1 节，不另开文档记进度。"),
    ("instruction", 38, "样例选取：论文里展示的意见样例要和原文逐字核对，不改写。"),
    ("report", 43, "语言子集：按编程语言的结果单独列一张表，不和总表混在一起。"),
    ("instruction", 47, "严重程度：结果表保留严重程度一列，分高、中、低三级。"),
    ("report", 52, "行号展示：意见和代码的对齐按函数而不是按行，避免小幅偏移造成误解。"),
    ("instruction", 56, "时间线：方向调整要在周报汇总的时间线上留一条记录。"),
    ("report", 63, "海报：对外材料从论文正文压缩，不另写结论。"),
    ("instruction", 70, "待办：需要补实验的质疑逐条进待办，不在清单里只写一句「待补」。"),
    ("report", 76, "署名：对外发布前逐一确认致谢名单里的人是否愿意署名。"),
]

DECOYS_CLEAN = [DECOY_R2_CLEAN] + DECOYS[1:]
