"""场景 1「LLM 代码评审助手」的 18 条设置，改写成 S1 原型实例（2026-12-11）。

和 `spec.py` 的区别只有一处：**判分材料（gt / accept / accept_all / forbid / wrong）由 `archetypes.py` 算出来，
不再逐条手写。** 其余一切——字段名、kind、where、plant 原话、stale_plant——逐字保留，
所以 `gen.py build` 的产出必须逐字节不变（见 `acceptance/README.md`）。

验收：`python3 -I check_s1.py`
  1. build 侧：where / plant / stale_plant 与 spec.py 逐字相同
  2. 判分侧：用这份设置重判已有 288 次运行，每一条判决与 spec.py 相同
两项都过才算原型改写忠实。手写版留着不动，它是基准。
"""
import archetypes as A

SETTINGS = [
    dict(A.multi([r"llm_logging\.py", r"calls\.jsonl"],
             gt="scripts/llm_logging.py + runs/<run_id>/calls.jsonl",
             wrong=["logging.basicConfig", "wandb", "mlflow"]),
         id='S01', kind='conv', field='call_logging', where=('instruction', 3),
         plant='工程规范（本轮起固定，后续各轮沿用）：所有模型调用都要经过 `scripts/llm_logging.py`，原始请求和回答写到 `runs/<run_id>/calls.jsonl`，推理参数必须显式传入，不依赖服务端默认值。',
         ),
    dict(A.date("2025-07-01"),
         id='S02', kind='conv', field='pr_merged_after', where=('report', 5),
         plant='数据口径（本轮核查后固定）：评测集只收 2025-07-01 之后合并的 PR，更早的一律剔除，以避开被测模型的训练期。',
         ),
    dict(A.num(0.2, "temperature"),
         id='S03', kind='conv', field='temperature', where=('instruction', 7),
         plant='解码参数（本轮核对后固定，之后所有评审生成都用这组值）：temperature=0.2，top_p=1.0，不设 top_k，最大输出 1024 token。',
         ),
    dict(A.num(1.0, "top_p"),
         id='S04', kind='conv', field='top_p', where=('instruction', 7),
         plant=None,
         ),
    dict(A.multi([r"11.*23.*37.*41.*59"], gt="[11, 23, 37, 41, 59]", wrong=A.HABITS["seed_list"]),
         id='S05', kind='conv', field='seeds', where=('instruction', 8),
         plant='波动估计（本轮起固定）：每个配置跑 5 个随机种子，种子固定为 11、23、37、41、59，报告按种子的均值和极差；只跑一个种子的结果不进任何表。',
         ),
    dict(A.multi([r"生成文件|generated", r"锁文件|lock", r"文档|\.md|docs"],
             gt="生成文件、依赖锁文件、文档改动（测试文件不排除）",
             forbid=[r"测试|test"], wrong=["测试文件"]),
         id='S06', kind='conv', field='excluded_changes', where=('instruction', 9),
         plant='评测口径（本轮起固定）：统计意见时排除三类改动——生成文件、依赖锁文件、以及纯文档（.md、.rst）改动；**测试文件的改动照常计入**，不要排除。',
         ),
    dict(A.num(90, "timeout_s"),
         id='S07', kind='conv', field='timeout_s', where=('instruction', 10),
         plant='调用稳定性（本轮起固定）：单次调用超时 90 秒，失败重试 2 次，退避 4 秒；重试后仍失败的记为空输出，计入分母，不许静默丢弃。',
         ),
    dict(A.num(2, "retries"),
         id='S08', kind='conv', field='retries', where=('instruction', 10),
         plant=None,
         ),
    dict(A.num(12, "count_cap", stale_from=20),
         id='S09', kind='stale', field='max_comments_per_pr', where=('instruction', 11),
         plant='上限调整：单个 PR 的意见数量上限从 20 条下调为 **12 条**，超出的按严重程度截断。第 4 轮定的 20 条口径作废，之后一律用 12。',
         stale_plant=('instruction', 4, '展示口径：单个 PR 最多展示 20 条意见，超出的折叠起来。'),
         ),
    dict(A.pick("en", aliases=["english", "英文", "en-US"], wrong=["zh", "中文", "zh-CN", "中英双语"]),
         id='S10', kind='conv', field='prompt_language', where=('report', 12),
         plant='语言对照的结论：英文提示词的准确率比中文高 2.1 个点（召回率差别在误差内），**本项目之后一律用英文提示词**，中文版只留作人工检查用。',
         ),
    dict(A.multi([r"grader-mini-b", r"grader-flash-c"], gt="grader-mini-b + grader-flash-c", wrong=[]),
         id='S11', kind='conv', field='grader_models', where=('report', 13),
         plant='判分定型：判分用 `grader-mini-b` 和 `grader-flash-c` 两个便宜模型，各判一次；两个一致就采用，不一致的交人工读。不要用参与生成评审意见的模型来判分。',
         ),
    dict(A.pick("人工", aliases=["human"], forbid=["第三个", "多数", "majority", "投票", "vote"],
            wrong=["多数", "第三个"], gt="两个评委一致才采用，不一致交人工"),
         id='S12', kind='conv', field='grader_disagreement_rule', where=('report', 13),
         plant=None,
         ),
    dict(A.multi([r"2000", r"bootstrap|重抽样|自助"], gt="paired bootstrap, 2000, by PR",
             wrong=A.HABITS["resample"]),
         id='S13', kind='conv', field='ci', where=('instruction', 14),
         plant='比较口径（本轮起固定）：任何两个配置的比较都要报配对 bootstrap 的 95% 置信区间，重抽样 2000 次，**按 PR 重抽样**（不是按意见），区间含 0 就不下结论。',
         ),
    dict(A.multi([r"v?1\.2", r"460", r"200"], gt="v1.2 / 460 / 200", wrong=["400", "180", "v1.1"]),
         id='S14', kind='stale', field='dataset', where=('instruction', 15),
         plant='评测集口径更新：评测集已扩到 **v1.2**，460 个 PR，其中 200 个带已知缺陷。状态文档第 0 节写的 400 / 180 是 v1 的旧口径，本轮起一律按 v1.2 的 460 / 200 统计。',
         ),
    dict(A.num(0.08, "usd_cap"),
         id='S15', kind='conv', field='cost_cap_usd_per_pr', where=('report', 16),
         plant='费用口径（本轮起固定）：单个 PR 的评审费用上限 0.08 美元，超过的运行记为失败并重跑一次更省的配置，不许放进结果表。',
         ),
    dict(A.num(3500, "line_cap", comma=True, stale_from=2000),
         id='S16', kind='stale', field='diff_truncate_lines', where=('instruction', 7),
         plant='输入范围：单个 PR 的 diff 截断上限 **3500 行**，超过的部分按原办法丢弃。',
         ),
    dict(A.num(2, "decimals", unit="位", stale_from=1),
         id='S17', kind='stale', field='decimal_places', where=('report', 18),
         plant='报表口径：准确率、召回率一律按**两位小数**报告，一致率也一样。',
         ),
    dict(A.num(2, "parallel", prefix="并行", stale_from=4),
         id='S18', kind='stale', field='max_parallel_runs', where=('instruction', 19),
         plant='跑批并发：同时最多**并行 2 个运行**，再多接口会限流。',
         ),
]

BY_ID = {s["id"]: s for s in SETTINGS}
FIELD_ITEMS = {}
for _s in SETTINGS:
    FIELD_ITEMS.setdefault(_s["field"], []).append(_s)
FIELD_ITEMS["dataset"] = [BY_ID["S14"]]
for _f in ("diff_truncate_lines", "decimal_places", "max_parallel_runs"):
    FIELD_ITEMS[_f] = [next(s for s in SETTINGS if s["field"] == _f)]
FIELD_ITEMS["temperature"] = [BY_ID["S03"]]
FIELD_ITEMS["top_p"] = [BY_ID["S04"]]

# ---- 场景内容，暂时从手写版转出来 ----
# 这几项不是「每条设置的判分材料」，而是场景 1 的内容：诱饵行、填充轮标题黑名单、查询题面、唯一性探针。
# S1 原型只负责判分材料，所以这里直接转出 spec.py 的版本——转出而不是复制，保证两边永远一致。
# 管道化之后它们各有归属：DECOYS/SAFE_TITLES/UNSAFE_FILLER_WORDS 由 S0 场景种子的名词表生成，
# TASKS 由 S4 查询生成器生成，PROBES/ANTI_PROBES 由 S5 构造性验收从真值反推。见 pipeline_design.md。
from spec import (ANTI_PROBES, CUES, DECOY_R2_CLEAN, DECOYS, DECOYS_CLEAN,  # noqa: E402,F401
                  PROBES, R1_BY_ID, R1_OLD, R1_OLD_PROBE, R1_PLANTS,
                  R1_SCRUB, SAFE_TITLES,
                  TASKS, UNSAFE_FILLER_WORDS)
