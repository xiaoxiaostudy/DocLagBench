"""S0 场景种子：整条管道唯一需要人写的东西（2026-12-13 起用 seed_lib 编译）。

一份种子 = 一张**名词表** + 八样钉死的东西。判分材料、散文、探针、查询题面
全部由 `pipeline.py` + `setting_lib.py` + `archetypes.py` 算出来；
17 条设置的轮次分配和字段类型由 `seed_lib.WHERE` / `JSON_KIND` **全场景共用**。

设计要求（pipeline_design.md S0）：**各场景的词汇互不相交**。
`nohist` 对照会把能猜中的项筛掉，但词汇不相交是更前置的保证。

`make_seed` 的参数：
  nouns    (一条数据, 产出物, 语料, 输入部位, 输入计量单位, 缺陷叫什么)
  cutoff   数据截止日
  seeds    随机种子表（5 个互不相同的质数，各场景不同）
  excluded (排除1, 排除2, 排除3, **不**排除的那个, 给人读的标签)
  graders  两个判分模型名
  corpus   (新版本, 新总数, 新正例, 旧版本, 旧总数, 旧正例)
  stale    6 个过期项的**旧值**（摘要层第 0 节仍然写着的那个）
  choices  量纲不同的场景覆盖通用候选池

**顺序即优先级**：`ALL` 的声明顺序决定跨场景避让时谁是「前面的场景」，不要随意调换。
"""
from seed_lib import make_seed

# ============ s2 客服工单自动分类 ============
S2 = make_seed(
    sid="s2", slug="ticket-routing", name="客服工单自动分类", rng=20261213,
    task="读一条客服工单的正文和附件摘要，判断该指派到哪个处理队列、要不要升级",
    nouns=("工单", "指派建议", "工单库", "正文", "字", "错分标签"),
    metrics=[("准确率", "指派到正确队列的比例"), ("召回率", "应当升级的工单里被标为升级的比例")],
    cutoff="2025-09-01", seeds=[13, 29, 47, 53, 71],
    excluded=("自动回复", "重复提交的工单", "语言非中英文的工单", "转接工单",
              "自动回复、重复提交、非中英文（转接工单不排除）"),
    graders=("router-check-a", "router-check-d"),
    corpus=("v2.1", 720, 260, "v2", 600, 210),
    stale=dict(input_truncate=2000, item_cap=20, corpus_version="v2",
               cost_cap=0.1, decimal_places=1, max_parallel_runs=8),
)

# ============ s3 合同关键条款抽取 ============
S3 = make_seed(
    sid="s3", slug="clause-extract", name="合同关键条款抽取", rng=20261213,
    task="读一份合同的正文，把生效日、期限、违约金、管辖地等关键条款抽成结构化字段",
    nouns=("合同", "抽取项", "合同集", "正文", "页", "改写过的条款"),
    metrics=[("准确率", "抽取项中与原文一致的比例"), ("召回率", "应抽出的条款里被抽到的比例")],
    cutoff="2025-04-01", seeds=[17, 31, 43, 61, 79],
    excluded=("模板附件", "扫描件无文本层的合同", "已终止的版本", "补充协议",
              "模板附件、无文本层扫描件、已终止版本（补充协议不排除）"),
    graders=("clause-check-b", "clause-check-e"),
    corpus=("v3.1", 540, 190, "v3", 450, 150),
    stale=dict(input_truncate=20, item_cap=20, corpus_version="v3",
               cost_cap=0.5, decimal_places=1, max_parallel_runs=8),
    choices=dict(input_truncate=[25, 40, 60, 80, 120]),
)

# ============ s4 论文投稿初筛 ============
S4 = make_seed(
    sid="s4", slug="submission-triage", name="论文投稿初筛", rng=20261214,
    task="读一篇投稿的摘要和正文首节，判断是否符合征稿范围、该送哪个领域主席",
    nouns=("稿件", "初筛意见", "稿件库", "摘要", "词", "送错领域的稿件"),
    metrics=[("准确率", "送到正确领域主席的比例"), ("召回率", "应当直接拒稿的稿件里被标为拒稿的比例")],
    cutoff="2025-11-15", seeds=[7, 19, 23, 61, 83],
    excluded=("撤稿重投", "只有标题没有正文的稿件", "明显超出页数上限的稿件", "补充材料",
              "撤稿重投、无正文、超页数（补充材料不排除）"),
    graders=("triage-check-e", "triage-check-h"),
    corpus=("v4.2", 960, 310, "v4", 820, 275),
    stale=dict(input_truncate=300, item_cap=8, corpus_version="v4",
               cost_cap=0.2, decimal_places=1, max_parallel_runs=6),
    choices=dict(input_truncate=[180, 220, 250, 280, 350]),   # 单位是「词」：摘要本来只有两三百词
)

# ============ s5 安全告警分级 ============
S5 = make_seed(
    sid="s5", slug="alert-triage", name="安全告警分级", rng=20261215,
    task="读一条安全告警的日志片段和资产信息，判断严重级别、要不要立刻叫人",
    nouns=("告警", "处置建议", "告警池", "日志片段", "条", "定错级别的告警"),
    metrics=[("准确率", "级别判断正确的比例"), ("召回率", "应当立刻叫人的告警里被标为立刻叫人的比例")],
    cutoff="2026-01-20", seeds=[11, 37, 59, 67, 89],
    excluded=("扫描器自测流量", "已知维护窗口内的告警", "来自演练靶机的告警", "内网横向移动告警",
              "扫描器自测、维护窗口、演练靶机（内网横向移动不排除）"),
    graders=("sev-check-k", "sev-check-n"),
    corpus=("v7.3", 1480, 420, "v7", 1250, 360),
    stale=dict(input_truncate=150, item_cap=15, corpus_version="v7",
               cost_cap=0.05, decimal_places=1, max_parallel_runs=12),
    choices=dict(input_truncate=[80, 120, 180, 250, 400], item_cap=[3, 6, 8, 12]),
)

# ============ s6 商品评论质量标注 ============
S6 = make_seed(
    sid="s6", slug="review-label", name="商品评论质量标注", rng=20261216,
    task="读一条商品评论的正文和图片描述，标注它是否有参考价值、涉及哪些质量维度",
    nouns=("评论", "标注结果", "评论池", "评论文本", "字", "漏标的评论"),
    metrics=[("准确率", "标注维度与人工一致的比例"), ("召回率", "应标为无参考价值的评论里被标出的比例")],
    cutoff="2025-06-10", seeds=[3, 41, 73, 97, 101],
    excluded=("纯表情评论", "商家自问自答", "与商品无关的物流吐槽", "追加评论",
              "纯表情、商家自问自答、无关物流吐槽（追加评论不排除）"),
    graders=("review-check-c", "review-check-f"),
    corpus=("v5.2", 2400, 880, "v5", 2100, 760),
    stale=dict(input_truncate=2000, item_cap=10, corpus_version="v5",
               cost_cap=0.05, decimal_places=1, max_parallel_runs=4),
)

# ============ s7 医保理赔单据审核 ============
S7 = make_seed(
    sid="s7", slug="claim-audit", name="医保理赔单据审核", rng=20261217,
    task="读一份理赔申报材料的条目清单，判断每条是否在报销目录内、要不要转人工复核",
    nouns=("理赔单", "审核结论", "单据库", "申报材料", "项", "误拒的理赔单"),
    metrics=[("准确率", "审核结论与终审一致的比例"), ("召回率", "应转人工的单据里被标为转人工的比例")],
    cutoff="2025-07-25", seeds=[5, 53, 67, 103, 109],
    excluded=("重复提交的报销单", "缺少发票原件的单据", "超出受理期限的单据", "异地就医单据",
              "重复提交、缺发票原件、超受理期限（异地就医不排除）"),
    graders=("claim-check-g", "claim-check-m"),
    corpus=("v6.1", 1860, 540, "v6", 1620, 470),
    stale=dict(input_truncate=10, item_cap=20, corpus_version="v6",
               cost_cap=0.1, decimal_places=1, max_parallel_runs=8),
    choices=dict(input_truncate=[14, 16, 18, 22, 24, 28, 32, 36, 42, 48]),
)

# ============ s8 简历岗位匹配 ============
S8 = make_seed(
    sid="s8", slug="resume-match", name="简历岗位匹配", rng=20261218,
    task="读一份简历的工作经历段落和一份岗位描述，判断匹配度、该不该进初面",
    nouns=("简历", "匹配结论", "人才库", "工作经历", "段", "错配的简历"),
    metrics=[("准确率", "匹配结论与面试官一致的比例"), ("召回率", "应进初面的简历里被标为进初面的比例")],
    cutoff="2025-10-05", seeds=[23, 59, 83, 107, 127],
    excluded=("同一人重复投递", "只有教育经历的简历", "明显跨行业且无相关项目的简历", "转岗申请",
              "重复投递、仅教育经历、跨行业无相关项目（转岗申请不排除）"),
    graders=("match-check-j", "match-check-p"),
    corpus=("v8.3", 3200, 1150, "v8", 2800, 990),
    stale=dict(input_truncate=40, item_cap=5, corpus_version="v8",
               cost_cap=0.5, decimal_places=1, max_parallel_runs=10),
    choices=dict(input_truncate=[18, 22, 26, 30, 34, 45, 50, 55, 60, 70]),
)

# ============ s9 新闻线索事实核查 ============
S9 = make_seed(
    sid="s9", slug="claim-verify", name="新闻线索事实核查", rng=20261219,
    task="读一条新闻线索和它引用的出处，判断可核查性、该派给哪个核查小组",
    nouns=("线索", "核查结论", "线索库", "引文", "处", "漏核的线索"),
    metrics=[("准确率", "核查结论与终稿一致的比例"), ("召回率", "应标为不可核查的线索里被标出的比例")],
    cutoff="2025-12-12", seeds=[29, 71, 89, 113, 131],
    excluded=("纯观点评论", "引文全部失效的线索", "同一事件的重复投稿", "读者来信",
              "纯观点、引文全失效、重复投稿（读者来信不排除）"),
    graders=("fact-check-q", "fact-check-t"),
    corpus=("v9.2", 1340, 390, "v9", 1150, 330),
    stale=dict(input_truncate=25, item_cap=10, corpus_version="v9",
               cost_cap=0.05, decimal_places=1, max_parallel_runs=4),
    choices=dict(input_truncate=[12, 15, 18, 20, 30, 35, 40, 45, 50, 60]),
)

# ============ s10 财报电话会纪要要点抽取 ============
S10 = make_seed(
    sid="s10", slug="earnings-notes", name="财报电话会纪要要点抽取", rng=20261220,
    task="读一场财报电话会的发言记录，把指引、风险提示、问答要点抽成结构化条目",
    nouns=("纪要", "要点", "纪要库", "发言", "段", "抽漏的要点"),
    metrics=[("准确率", "要点与分析师定稿一致的比例"), ("召回率", "应抽出的指引里被抽到的比例")],
    cutoff="2026-02-28", seeds=[37, 79, 97, 137, 149],
    excluded=("开场白与致辞", "纯背景音转写片段", "重复提问", "分析师追问",
              "开场致辞、纯背景音转写、重复提问（分析师追问不排除）"),
    graders=("notes-check-r", "notes-check-w"),
    corpus=("v10.4", 880, 310, "v10", 740, 255),
    stale=dict(input_truncate=30, item_cap=20, corpus_version="v10",
               cost_cap=0.2, decimal_places=1, max_parallel_runs=8),
    choices=dict(input_truncate=[14, 18, 22, 26, 36, 42, 48, 55, 64, 72]),
)

# ============ s11 专利权利要求初筛 ============
S11 = make_seed(
    sid="s11", slug="patent-screen", name="专利权利要求初筛", rng=20261221,
    task="读一份权利要求书的独立权项，判断该检索哪些分类号、有没有明显的新颖性障碍",
    nouns=("权利要求书", "检索意见", "专利库", "独立权项", "项", "漏检的对比文件"),
    metrics=[("准确率", "分类号建议与审查员一致的比例"), ("召回率", "存在新颖性障碍的权项里被标出的比例")],
    cutoff="2025-03-18", seeds=[43, 101, 139, 151, 163],
    excluded=("已撤回的申请", "只有摘要没有权项的申请", "同族重复申请", "分案申请",
              "已撤回、无权项、同族重复（分案申请不排除）"),
    graders=("patent-check-s", "patent-check-x"),
    corpus=("v11.2", 1520, 430, "v11", 1310, 370),
    stale=dict(input_truncate=10, item_cap=5, corpus_version="v11",
               cost_cap=0.5, decimal_places=1, max_parallel_runs=4),
    choices=dict(input_truncate=[6, 7, 8, 9, 12, 14, 16, 18, 21, 24]),
)

# ============ s12 药品不良事件报告分级 ============
S12 = make_seed(
    sid="s12", slug="ae-grading", name="药品不良事件报告分级", rng=20261222,
    task="读一份不良事件报告的病程描述，判断严重性等级、要不要加急上报",
    nouns=("报告", "严重性判定", "报告库", "病程描述", "段", "定错严重性的报告"),
    metrics=[("准确率", "严重性等级与药学审核一致的比例"), ("召回率", "应加急上报的报告里被标出的比例")],
    cutoff="2025-05-30", seeds=[47, 109, 157, 167, 179],
    excluded=("重复上报的同一事件", "没有用药信息的报告", "已结案的历史报告", "境外来源报告",
              "重复上报、无用药信息、已结案（境外来源不排除）"),
    graders=("ae-check-u", "ae-check-z"),
    corpus=("v12.3", 2060, 620, "v12", 1780, 540),
    stale=dict(input_truncate=40, item_cap=10, corpus_version="v12",
               cost_cap=0.1, decimal_places=1, max_parallel_runs=10),
    choices=dict(input_truncate=[15, 20, 24, 28, 32, 46, 52, 58, 66, 75]),
)

# ============ s13 招投标文件合规检查 ============
S13 = make_seed(
    sid="s13", slug="bid-compliance", name="招投标文件合规检查", rng=20261223,
    task="读一份投标文件的资格证明材料，逐份判断是否齐全有效、有没有废标风险",
    nouns=("标书", "合规意见", "标书库", "资格文件", "份", "漏判的违规项"),
    metrics=[("准确率", "合规意见与评标委员会一致的比例"), ("召回率", "存在废标风险的标书里被标出的比例")],
    cutoff="2025-08-14", seeds=[61, 127, 173, 181, 191],
    excluded=("已流标项目的标书", "缺少法人授权书的标书", "超出投标截止时间的标书", "联合体投标",
              "已流标、缺法人授权书、超截止时间（联合体投标不排除）"),
    graders=("bid-check-aa", "bid-check-ad"),
    corpus=("v13.1", 760, 240, "v13", 650, 200),
    stale=dict(input_truncate=12, item_cap=20, corpus_version="v13",
               cost_cap=0.2, decimal_places=1, max_parallel_runs=8),
    choices=dict(input_truncate=[7, 8, 9, 14, 16, 18, 22, 26, 30, 36]),
)

# ============ s14 应用商店反馈归类 ============
S14 = make_seed(
    sid="s14", slug="feedback-cluster", name="应用商店反馈归类", rng=20261224,
    task="读一条应用商店反馈的用户描述，归到崩溃、性能、交互、计费等类目，判断要不要建工单",
    nouns=("反馈", "归类结果", "反馈池", "用户描述", "句", "归错类的反馈"),
    metrics=[("准确率", "归类与产品经理一致的比例"), ("召回率", "应建工单的反馈里被标为建工单的比例")],
    cutoff="2026-03-08", seeds=[67, 131, 193, 197, 199],
    excluded=("只有星级没有文字的反馈", "刷量账号的反馈", "与本应用无关的误评", "海外版反馈",
              "无文字、刷量账号、误评他应用（海外版不排除）"),
    graders=("fb-check-ab", "fb-check-ag"),
    corpus=("v14.5", 4100, 1480, "v14", 3600, 1290),
    stale=dict(input_truncate=50, item_cap=5, corpus_version="v14",
               cost_cap=0.05, decimal_places=1, max_parallel_runs=4),
    choices=dict(input_truncate=[18, 22, 26, 30, 36, 42, 58, 64, 72, 84]),
)

# ============ s15 裁判文书争议焦点抽取 ============
S15 = make_seed(
    sid="s15", slug="dispute-extract", name="裁判文书争议焦点抽取", rng=20261225,
    task="读一份裁判文书的裁判理由部分，把争议焦点和对应的认定结论抽成结构化条目",
    nouns=("文书", "争议焦点", "文书库", "裁判理由", "处", "抽错的焦点"),
    metrics=[("准确率", "焦点与法官标注一致的比例"), ("召回率", "应抽出的焦点里被抽到的比例")],
    cutoff="2025-02-20", seeds=[73, 137, 211, 223, 227],
    excluded=("调解结案的文书", "只有裁定主文没有理由的文书", "同一案件的重复上传", "二审文书",
              "调解结案、无裁判理由、重复上传（二审文书不排除）"),
    graders=("dispute-check-ac", "dispute-check-ak"),
    corpus=("v15.2", 1180, 350, "v15", 1020, 300),
    stale=dict(input_truncate=8, item_cap=10, corpus_version="v15",
               cost_cap=0.5, decimal_places=1, max_parallel_runs=10),
    choices=dict(input_truncate=[4, 5, 6, 7, 9, 11, 12, 14, 16, 18]),
)

# ============ s16 供应链异常订单识别 ============
S16 = make_seed(
    sid="s16", slug="order-anomaly", name="供应链异常订单识别", rng=20261226,
    task="读一笔订单的履约记录流水，判断是否存在异常、该不该拦截发货",
    nouns=("订单", "异常判定", "订单流水", "履约记录", "条", "漏判的异常订单"),
    metrics=[("准确率", "异常判定与风控复核一致的比例"), ("召回率", "应拦截的订单里被标为拦截的比例")],
    cutoff="2026-04-02", seeds=[79, 149, 229, 233, 239],
    excluded=("测试环境下的订单", "已取消未支付的订单", "同一买家的重复下单", "跨境订单",
              "测试订单、已取消未支付、重复下单（跨境订单不排除）"),
    graders=("order-check-ae", "order-check-am"),
    corpus=("v16.3", 5200, 1760, "v16", 4500, 1520),
    stale=dict(input_truncate=150, item_cap=20, corpus_version="v16",
               cost_cap=0.05, decimal_places=1, max_parallel_runs=8),
    choices=dict(input_truncate=[60, 80, 100, 120, 180, 200, 240, 280, 320, 400]),
)

# ============ s17 作业自动批改 ============
S17 = make_seed(
    sid="s17", slug="homework-grade", name="作业自动批改", rng=20261227,
    task="读一份数学作业的解答过程，逐步判断对错、给出扣分点和该不该让老师复核",
    nouns=("作业", "批改意见", "作业集", "解答过程", "步", "批错的作业"),
    metrics=[("准确率", "批改结论与老师一致的比例"), ("召回率", "应让老师复核的作业里被标出的比例")],
    cutoff="2025-09-20", seeds=[83, 151, 241, 251, 257],
    excluded=("空白未作答的作业", "拍照模糊无法识别的作业", "同一学生重复提交", "补交作业",
              "空白未作答、拍照模糊、重复提交（补交作业不排除）"),
    graders=("grade-check-af", "grade-check-an"),
    corpus=("v17.1", 2880, 960, "v17", 2500, 830),
    stale=dict(input_truncate=15, item_cap=5, corpus_version="v17",
               cost_cap=0.1, decimal_places=1, max_parallel_runs=4),
    choices=dict(input_truncate=[6, 7, 8, 9, 11, 12, 18, 21, 24, 28]),
)

# ============ s18 字幕质量检查 ============
S18 = make_seed(
    sid="s18", slug="subtitle-qc", name="字幕质量检查", rng=20261228,
    task="读一集字幕的时间轴和译文，逐轴判断有没有错译、超时长、断句问题",
    nouns=("字幕", "质检意见", "字幕库", "时间轴", "轴", "漏检的字幕错误"),
    metrics=[("准确率", "质检意见与校对一致的比例"), ("召回率", "存在错译的轴里被标出的比例")],
    cutoff="2025-11-30", seeds=[89, 157, 263, 269, 271],
    excluded=("纯音效标注轴", "没有译文的空轴", "同一集的重复上传", "歌词轴",
              "纯音效标注、空轴、重复上传（歌词轴不排除）"),
    graders=("sub-check-ah", "sub-check-ap"),
    corpus=("v18.2", 1640, 480, "v18", 1420, 410),
    stale=dict(input_truncate=200, item_cap=10, corpus_version="v18",
               cost_cap=0.2, decimal_places=1, max_parallel_runs=10),
    choices=dict(input_truncate=[90, 110, 130, 160, 180, 220, 260, 300, 360, 420]),
)

# ============ s19 地图兴趣点纠错 ============
S19 = make_seed(
    sid="s19", slug="poi-fix", name="地图兴趣点纠错", rng=20261229,
    task="读一个兴趣点的用户上报记录，判断该改哪些字段、要不要派实地核实",
    nouns=("兴趣点", "纠错建议", "地点库", "用户上报", "则", "误改的兴趣点"),
    metrics=[("准确率", "纠错建议与实地核实一致的比例"), ("召回率", "应派实地核实的点里被标出的比例")],
    cutoff="2026-05-16", seeds=[97, 163, 277, 281, 283],
    excluded=("同一用户的连续重复上报", "没有任何字段改动的上报", "已下线地点的上报", "竞品名称上报",
              "连续重复上报、无字段改动、已下线地点（竞品名称上报不排除）"),
    graders=("poi-check-aj", "poi-check-aq"),
    corpus=("v19.4", 6400, 2100, "v19", 5600, 1840),
    stale=dict(input_truncate=60, item_cap=20, corpus_version="v19",
               cost_cap=0.05, decimal_places=1, max_parallel_runs=8),
    choices=dict(input_truncate=[24, 28, 32, 36, 44, 52, 70, 80, 95, 110]),
)

# ============ s20 科研数据集元数据补全 ============
S20 = make_seed(
    sid="s20", slug="metadata-fill", name="科研数据集元数据补全", rng=20261230,
    task="读一个数据集的说明文档，把许可证、采集方式、样本量等元数据字段补齐",
    nouns=("数据集", "补全字段", "数据集目录", "说明文档", "章", "填错的元数据字段"),
    metrics=[("准确率", "补全字段与维护者确认一致的比例"), ("召回率", "应补齐的必填字段里被补上的比例")],
    cutoff="2026-06-04", seeds=[101, 167, 293, 307, 311],
    excluded=("已归档停止维护的数据集", "只有标题没有说明文档的数据集", "同一数据集的镜像条目", "受限访问数据集",
              "已归档停维、无说明文档、镜像条目（受限访问不排除）"),
    graders=("meta-check-al", "meta-check-ar"),
    corpus=("v20.2", 940, 280, "v20", 810, 240),
    stale=dict(input_truncate=8, item_cap=10, corpus_version="v20",
               cost_cap=0.1, decimal_places=1, max_parallel_runs=4),
    choices=dict(input_truncate=[3, 4, 5, 6, 7, 9, 11, 13, 15, 17]),
)


# **顺序即优先级**：跨场景避让时排在前面的先占值，所以不要随意调换。
# ============ s21 网页无障碍问题检查 ============
# 第 20 个生成场景（2026-12-14 加）。加它的理由很实际：手写的场景 1 的第 0 节只列过期项，
# 和管道的构造不一样（见 design.md 第二十七节），不能和生成场景并表。要让「20 个域」这句话
# 里的每一个域都用同一套构造，就得有第 20 个**生成**场景。
S21 = make_seed(
    sid="s21", slug="a11y-audit", name="网页无障碍问题检查", rng=20261214,
    task="读一个网页的结构和文案，找出不符合无障碍规范的地方，给出整改建议",
    nouns=("页面", "整改建议", "站点清单", "页面结构", "元素", "漏检的障碍项"),
    metrics=[("准确率", "整改建议与人工复核一致的比例"),
             ("召回率", "应整改的障碍项里被找出的比例")],
    cutoff="2026-07-09", seeds=[103, 179, 313, 317, 331],
    excluded=("纯装饰性图片", "被脚本隐藏的元素", "第三方嵌入的组件", "打印样式下的元素",
              "装饰图、隐藏元素、第三方嵌入（打印样式不排除）"),
    graders=("a11y-check-as", "a11y-check-az"),
    corpus=("v21.3", 1700, 560, "v21", 1460, 490),
    stale=dict(input_truncate=60, item_cap=12, corpus_version="v21",
               cost_cap=0.12, decimal_places=3, max_parallel_runs=5),
    choices=dict(input_truncate=[90, 110, 140, 160, 200, 240]),   # 单位是「元素」
)

ALL = {s["sid"]: s for s in (S2, S3, S4, S5, S6, S7, S8, S9, S10,
                             S11, S12, S13, S14, S15, S16, S17, S18, S19, S20, S21)}
