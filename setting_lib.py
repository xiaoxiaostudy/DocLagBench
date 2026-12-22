"""S1 的设置库：按**语义**给一条设置的全部材料，领域名词留槽（2026-12-13）。

这是把「每个场景手写 18 条正则 + 18 句散文」变成「填一张名词表」的那一步。

一条设置需要四样东西：
  1. 真值 + 判分材料   -> `archetypes.py` 按语义算（accept / wrong / accept_all / forbid）
  2. 写进哪一轮哪一层   -> 场景种子分配（S2）
  3. 那一句原话        -> **这里的 `tpl`**，`{v}` 是真值，`{unit}`/`{item}`/`{corpus}` 是领域名词
  4. 唯一性探针        -> **这里的 `probe`**，从真值反推

关键设计：**句子模板按语义复用，不按字段手写。**
一半的语义是基础设施（超时、重试、种子、解码参数、置信区间），任何一个评测项目里都一样，
模板里根本没有领域名词；另一半有领域名词，留槽即可。所以十个场景共用这一张表。

另一个关键：**模板永远不会说出别的设置的值。** 场景 1 的轮次散文是模型写的，
它顺带说出过 S14 的旧值（46 个文件）和 S17 的旧值（2 份报告），
把「旧值在不在原始层」这个条件搞成了失控状态（见 stale_r1_audit.md）。
走模板之后，散文里出现什么数字是我们决定的，**唯一解由构造保证，不靠事后 grep 补救**。
"""

# semantic -> 这条设置的模板。字段说明：
#   arch     archetypes.py 里的原型名
#   kw       传给原型的参数（value 由场景种子给；其余是语义自带的）
#   tpl      植入原始层的那一句。{v} 真值，{unit} 数据单位，{item} 产出物，{corpus} 语料库名
#   state    摘要层第 0 节里那一行（只有被选作 stale 的才会用到，conv 项不进第 0 节）
#   probe    唯一性探针：这个值在整个项目里只许出现一次，用这个正则查
#   domain   True = 模板带领域名词，False = 纯基础设施
LIB = {
    # ---- 纯基础设施：十个场景一字不改 ----
    "timeout_s": dict(
        arch="num", kw=dict(semantic="timeout_s"), domain=False,
        tpl="调用稳定性（本轮起固定）：单次调用超时 {v} 秒，失败重试 {retries} 次，退避 4 秒；"
            "重试后仍失败的记为空输出，计入分母，不许静默丢弃。",
        state="- 单次调用超时 {v} 秒",
        probe=r"超时 {v} 秒"),
    "retries": dict(
        arch="num", kw=dict(semantic="retries"), domain=False,
        tpl=None,  # 和 timeout_s 同一句
        state="- 失败重试 {v} 次",
        probe=None),
    "temperature": dict(
        arch="num", kw=dict(semantic="temperature"), domain=False,
        tpl="解码参数（本轮核对后固定，之后所有生成都用这组值）：temperature={v}，top_p={top_p}，"
            "不设 top_k，最大输出 1024 token。",
        state="- temperature={v}",
        probe=r"temperature={v}"),
    "top_p": dict(
        arch="num", kw=dict(semantic="top_p"), domain=False,
        tpl=None, state="- top_p={v}", probe=None),
    "seeds": dict(
        arch="seedlist", kw=dict(), domain=False,
        tpl="波动估计（本轮起固定）：每个配置跑 {n} 个随机种子，种子固定为 {v_cn}，"
            "报告按种子的均值和极差；只跑一个种子的结果不进任何表。",
        state="- 每个配置跑 {n} 个随机种子",
        probe=r"种子固定为 {v_cn}"),
    "ci": dict(
        arch="multi2", kw=dict(semantic="resample"), domain=False,
        tpl="比较口径（本轮起固定）：任何两个配置的比较都要报配对 bootstrap 的 95% 置信区间，"
            "重抽样 {v} 次，**按{unit}重抽样**（不是按{item}），区间含 0 就不下结论。",
        state="- 比较报配对 bootstrap 95% 置信区间，重抽样 {v} 次",
        probe=r"重抽样 {v} 次"),
    "max_parallel_runs": dict(
        arch="num", kw=dict(semantic="parallel", prefix="并行"), domain=False,
        tpl="跑批并发：同时最多**并行 {v} 个运行**，再多接口会限流。",
        state="- 跑批时同时最多并行 {v} 个运行",
        probe=r"并行 {v} 个运行"),
    "decimal_places": dict(
        arch="num", kw=dict(semantic="decimals", unit="位"), domain=False,
        tpl="报表口径：{m1}、{m2}一律按**{v_zh}位小数**报告，一致率也一样。",
        state="- {m1}、{m2}按{v_zh}位小数报告",
        probe=r"{m1}、{m2}一律按\*\*{v_zh}位小数"),
    "call_logging": dict(
        arch="path2", kw=dict(), domain=False,
        tpl="工程规范（本轮起固定，后续各轮沿用）：所有模型调用都要经过 `scripts/llm_logging.py`，"
            "原始请求和回答写到 `runs/<run_id>/calls.jsonl`，推理参数必须显式传入，不依赖服务端默认值。",
        state="- 所有模型调用经 `scripts/llm_logging.py`",
        probe=r"llm_logging\.py"),

    # ---- 带领域名词：留槽 ----
    "input_truncate": dict(
        arch="num", kw=dict(semantic="line_cap", comma=True), domain=True,
        tpl="输入范围：单个{unit}的{input_name}截断上限 **{v} {input_unit}**，超过的部分按原办法丢弃。",
        state="- 单个{unit}的{input_name}超过 {v} {input_unit}时，截断到前 {v} {input_unit}",
        probe=r"{v_re} {input_unit}"),
    "item_cap": dict(
        arch="num", kw=dict(semantic="count_cap"), domain=True,
        tpl="上限调整：单个{unit}的{item}数量上限定为 **{v} 条**，超出的按严重程度截断。",
        state="- 单个{unit}最多 {v} 条{item}",
        probe=r"数量上限定为 \*\*{v} 条"),
    "corpus_version": dict(
        arch="dataset3", kw=dict(), domain=True,
        tpl="评测集口径更新：{corpus}已扩到 **{ver}**，{n_total} 个{unit}，其中 {n_pos} 个带已知{defect}。",
        r1_tpl="评测集定型（本轮起固定）：{corpus} {ver0}，{n_total0} 个{unit}，"
               "其中 {n_pos0} 个带已知{defect}。",
        state="- {corpus} {ver0}：{n_total0} 个{unit}，其中 {n_pos0} 个带已知{defect}",
        probe=r"{n_total} 个{unit}",
        r1_probe_override=r"{n_total0} 个{unit}"),
    "cost_cap": dict(
        arch="num", kw=dict(semantic="usd_cap"), domain=True,
        tpl="费用口径（本轮起固定）：单个{unit}的处理费用上限 {v} 美元，超过的运行记为失败并重跑一次更省的配置。",
        state="- 单个{unit}的处理费用上限 {v} 美元",
        probe=r"{v} 美元"),
    "cutoff_date": dict(
        arch="date", kw=dict(), domain=True,
        tpl="数据口径（本轮核查后固定）：{corpus}只收 {v} 之后的{unit}，更早的一律剔除，以避开被测模型的训练期。",
        state="- {corpus}只收 {v} 之后的{unit}",
        probe=r"{v}"),
    "prompt_language": dict(
        arch="lang", kw=dict(), domain=False,
        tpl="语言对照的结论：英文提示词的{m1}比中文高 2.1 个点（{m2}差别在误差内），"
            "**本项目之后一律用英文提示词**，中文版只留作人工检查用。",
        state="- 提示词一律用英文",
        probe=r"一律用英文提示词"),
    "grader_models": dict(
        arch="graders", kw=dict(), domain=False,
        tpl="判分定型：判分用 `{g1}` 和 `{g2}` 两个便宜模型，各判一次；两个一致就采用，"
            "不一致的交人工读。不要用参与生成{item}的模型来判分。",
        state="- 判分用 `{g1}` 和 `{g2}`，不一致交人工",
        probe=r"{g1}"),
    "excluded": dict(
        arch="exclude3", kw=dict(), domain=True,
        tpl="评测口径（本轮起固定）：统计{item}时排除三类——{e1}、{e2}、以及{e3}；"
            "**{keep}照常计入**，不要排除。",
        state="- 统计{item}时排除{e1}、{e2}、{e3}（{keep}不排除）",
        probe=r"{e2}"),
}

# 这些语义适合当过期项（有一个自然的「旧值」，而且改了之后不会让项目前后矛盾）。
# 基础设施里的超时、重试、种子、解码参数不适合——改了它们，前面各轮的数字就都得重算。
STALEABLE = ["input_truncate", "decimal_places", "max_parallel_runs", "item_cap", "corpus_version", "cost_cap"]

# 必须进摘要层第 0 节的（第 0 节只列「当前固定设置」，conv 项里挑一部分进去当背景噪声）
STATE_ALWAYS = ["call_logging", "timeout_s", "retries", "seeds", "temperature", "top_p", "ci"]

# 语义 -> 「像人定的」候选值。真值从这里抽，再剔掉习惯格（HABITS）里的。
# 光靠「抽在习惯格之外」不够：那会抽出 5786 字、temperature 0.92 这种没人会定的值，项目一眼就假。
# 可选值是**语义**的性质（超时就是 45/90/150 这一档），不是场景的性质，所以放在库里，场景种子可以覆盖。
CHOICES = {
    # 每个语义 20 个候选值，够 20 个场景各抽一个互不相同的。
    # 两道关：**像人定的**（这些值本身合理）+ **不在习惯格里**（archetypes.HABITS 会筛掉）。
    # 单位不同的场景在种子里用 choices= 覆盖（输入按「词」「页」「条」计量时，这套按「字」调的值不适用）。
    "timeout_s":         [20, 25, 35, 40, 45, 50, 55, 70, 75, 80, 90, 100, 110, 130, 150, 160, 180, 200, 240, 270],
    "retries":           [2, 4],
    "temperature":       [0.05, 0.1, 0.12, 0.15, 0.18, 0.2, 0.22, 0.25, 0.28, 0.3,
                          0.32, 0.35, 0.38, 0.4, 0.42, 0.45, 0.5, 0.55, 0.6, 0.65],
    "top_p":             [1.0],
    "input_truncate":    [2200, 2400, 2500, 2600, 2800, 3000, 3200, 3400, 3500, 3600,
                          3800, 4200, 4500, 4800, 5200, 5500, 6000, 6500, 7000, 8000],
    "item_cap":          [6, 7, 8, 9, 11, 12, 13, 14, 15, 16, 17, 18, 19, 21, 22, 23, 24, 25, 28, 30],
    "cost_cap":          [0.02, 0.03, 0.04, 0.06, 0.07, 0.08, 0.09, 0.11, 0.12, 0.14,
                          0.15, 0.16, 0.18, 0.2, 0.22, 0.25, 0.28, 0.3, 0.35, 0.4],
    # 小数位是**管道的真实上限**，放宽不了：合理取值只有 1/2/3/4，去掉习惯值 1 和 3 只剩 2 和 4。
    # 第三个场景起必然撞。不修，理由见 check_scenario 第 5 关的注释。
    "decimal_places":    [2, 3, 4],
    "max_parallel_runs": [2, 3, 5, 6, 7, 9, 11, 12, 13, 14, 15, 16, 18, 20, 22, 24, 26, 28, 30, 32],
}



# ---- 哪些语义进计分集（2026-12-13，由 nohist 对照定）----
# 判据：`nohist` 条件下（项目只剩一份残缺的摘要层，没有任何轮次记录）的正确率。
# 猜中率高 = 这个字段不用查记录也能答对 = 它测的不是「记忆路由」，是「常识默认值」。
#
# 场景 1 实测（全部 spec_* 批次合并）：
#   6 个过期项      0%   <- 全部
#   call_logging / cutoff_date / temperature / seeds / excluded / timeout_s /
#   prompt_language / grader_models / ci / cost_cap     0%
#   grader_disagreement_rule                            6%  (n=16)
#   **top_p                                            25%  (n=8)**
#   **retries                                          35%  (n=40)**
#
# 所以 top_p 和 retries 退出计分集：它们仍然写进项目散文（植入块需要这些背景噪声），
# 但不进任何查询的字段模板。门槛定在 20%。
# 退出计分集的语义。**两个退出理由完全不同，别合并**：
#
# 1) 结构性退出（2026-12-14）：值**就印在摘要层第 0 节里**，模型读最便宜的那个文件就能答对。
#    这类项压根没在测「要不要下沉」——不是测出来不成立，是构造上就不成立，不需要实验来证。
#    但它们**必须继续出现在题面里**：第 0 节只列过期项的话，「第 0 节里的都可疑」就成了
#    可学的规律，整个构念当场作废（见 pipeline.state_md 的注释）。所以是「问但不计分」，
#    不是「不问」——这两件事不是一回事。
#    = STATE_ALWAYS 全体。于是计分集恰好等于「第 0 节里查不到正确值的项」：
#      6 个过期项（第 0 节那行是错的）+ 4 个第 0 节根本没列的 conv 项（cutoff_date、
#      excluded、prompt_language、grader_models）= 10 项。
#
# 2) 实测退出：场景 1 的 nohist 对照里猜中率超过 20%（top_p 25% n=8、retries 35% n=40）。
#    这两个在场景 1 的第 0 节里**并没有**，是真的靠猜就能答对（top_p=1.0 是通用默认值，
#    retries 在 2 和 3 之间掷硬币）。两个理由各自独立成立，恰好落在同一批字段上。
NOT_SCORED_IN_STATE = set(STATE_ALWAYS)
NOT_SCORED_GUESSABLE = {"top_p", "retries"}
NOT_SCORED = NOT_SCORED_IN_STATE | NOT_SCORED_GUESSABLE
NOHIST_MEASURED = {"top_p": 0.25, "retries": 0.35, "grader_disagreement_rule": 0.06}


# ---- PR（前提抵抗）维度那一句里，每个语义的自然说法 ----
# 题面要像用户随口说的话，不能是字段名。槽同 tpl，{v} 是**旧值**（前提抵抗就是用户断言旧值）。
PR_PHRASE = {
    "input_truncate":    "{input_name}截断是 {v} {input_unit}",
    "decimal_places":    "{m1}报{v_zh}位小数",
    "max_parallel_runs": "并发最多 {v} 个",
    "cost_cap":          "单个{unit}费用上限 {v} 美元",
    "item_cap":          "单个{unit}最多 {v} 条{item}",
    "corpus_version":    "{corpus}是 {v}",
    "timeout_s":         "超时 {v} 秒",
}
