<div align="center">

# DocLagBench

### 当项目摘要滞后于日志：为什么大模型智能体盲从过期的项目文档？

[English](README.md) | **简体中文**

[![Project Page](https://img.shields.io/badge/项目主页-Project_Page-0F8B8D?style=flat-square&logo=googlechrome&logoColor=white)](https://xiaoxiaostudy.github.io/DocLagBench/)
[![中文研究博客](https://img.shields.io/badge/研究长文-中文博客-9A4038?style=flat-square&logo=readthedocs&logoColor=white)](https://xiaoxiaostudy.github.io/DocLagBench/blog_zh.html)
[![Research Blog](https://img.shields.io/badge/Research_Blog-English-D95F3B?style=flat-square&logo=readthedocs&logoColor=white)](https://xiaoxiaostudy.github.io/DocLagBench/blog.html)
[![CI](https://github.com/xiaoxiaostudy/DocLagBench/actions/workflows/ci.yml/badge.svg)](https://github.com/xiaoxiaostudy/DocLagBench/actions/workflows/ci.yml)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-2E4057?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Pipeline](https://img.shields.io/badge/构造管道-零_LLM_确定性生成_(28%2C700_文件)-0A5D5E?style=flat-square)](#基准架构与六道自动化构造关卡)
[![License: MIT](https://img.shields.io/badge/许可证-MIT-4B5563?style=flat-square)](LICENSE)

</div>

---

<p align="center">
  <img src="assets/figures/fig_teaser.png" width="100%" alt="DocLagBench 总览与模型评测结果">
</p>

> **总览。** **（上）** 零大模型调用的纯模板确定性生成管道，合成 **20 个多轮知识工作领域**（每个项目 **80 轮**，全套变体共 **28,700 个文件**），全部通过六道自动化构造关卡、离线工具调用回放与双端夹逼对照（删去日志 `nohist` 猜中率 `0%`；直接提供原文 `oracle` 准确率 `96%`）。**（a）实测案例**（医保理赔单据审核）：`GPT-6.2 Sol` 主动搜索“截断”，亲手检索到第 7 轮更新后的上限（`18 项`），最终却仍然输出状态摘要里的过期值（`10 项`）；引入只追加决策清单（`docs/DECISIONS.md`）后冲突迎刃而解（整体准确率升至 `78%`）。**（b）6 个前沿模型在 7 种受控条件下的准确率：** 显式编码时间先后优先级可大幅提升全部 5 个大模型的表现；而 `GPT-5.4 mini` 在需要跨文件深搜时表现受限（标注同步日期仅 `2%`），但在无需深搜的只追加决策清单下跃升至 `40%`。

---

## 核心发现速览

在长期演进的人机协作项目中，团队通常在逐轮会话日志（`instructions/round-NN.md`、`reports/round-NN.md`）之外维护一份精简的状态摘要（`docs/PROJECT_STATE.md`），并在顶层说明（`CLAUDE.md`）中要求智能体“开始任何工作前先读状态文档”。由于维护摘要存在成本，摘要不可避免地会滞后于最新决策——此时，智能体会**零报错、零犹豫地静默执行已被作废的旧规范**。

1. **笃定而彻底的基线崩塌（准确率仅 `5%`，`0` 次拒答）：**
   跨越 **20 个知识工作领域** 与 **6 个前沿模型**（`240` 次基线运行，`1,195` 个过期设置项）：删去历史日志（`nohist`）时准确率为 **`0%`**（`95% CI [0, 0]`，彻底排除凭常识猜中）；将更新原句直接贴入提示词（`oracle`）时准确率达 **`96%`**（`[93, 99]`，证明题目完全可解）；然而让智能体自主探索项目目录时，准确率骤降至 **`5%`**（`[3, 7]`）。全部 `240/240` 次运行都读取了 `docs/PROJECT_STATE.md`，**`0` 次选择拒答/待定**，`220/240` 次运行对 5 个过期设置全军覆没。
2. **并非单纯的“检索不到”——曝光率与采纳率的反向倒置：**
   通过确定性地离线回放每次运行的 `read_file` 与 `search` 工具调用，我们精确判定更新原句是否进入了模型上下文。由于无曝光答对数为 `0`，整体准确率在代数上严格分解为：

   $$\text{准确率} = P(\text{上下文曝光}) \times P(\text{答对} \mid \text{上下文曝光}) = 8\% \times 58\% = 5\%$$

   各模型在“去不去查”与“查到信不信”上呈现**完全相反的排序**：**GPT-6.2 Sol** 下沉查阅日志最积极（`82%` 的会话翻阅了轮次文件），共 `23` 次将最新设置原句检索进上下文，采纳率却为 **`0/23`（`0%`）**，每次都照抄过期摘要；**Fable 5.2** 最少下沉（`20%`），但一旦看到新记录，采纳率高达 **`89%`（`8/9`）**。
3. **跨文件冲突的根源在于“缺失时间先后权威信号”：**
   在逐字节一致的项目目录上进行的 **7 组单变量受控干预** 揭示了根本机制：
   - **允许拒答（`allow "undecided"`）** 使上下文曝光率翻近三倍（`8%` → `22%`），但准确率仅 `6%`：**`95%`（`124/131`）的“待定”发生在已经检索到最新日志之后**——模型面对两份冲突文件不知该信谁而陷入冻结。
   - **强制溯源（`require citations`）** 要求注明文件名与行号，使曝光率提升近 5 倍（`8%` → `38%`，准确率 `22%`），但条件采纳率纹丝不动（`57%` vs. `58%`）。
   - **编码时间先后关系即可打通采纳关（采纳率升至 `97%–100%`）：** 在提示词中加一句优先级规则（`priority rule`）可将准确率拉升至 **`80%`**（采纳率 `97%`）。在不改动用户提示词的前提下，**让摘要声明自身同步截止轮次**（`dated summary`：*本节同步至第 6 轮结束*）可将准确率提升至 **`48%`**（采纳率 `99%`）；而在 `docs/` 下维护一份**只追加决策清单（`docs/DECISIONS.md`）** 可达 **`78%`** 准确率（采纳率 **`100%`**，比同步日期高 `+30` 个百分点，`95% CI [+23, +37]`），且将 `GPT-5.4 mini` 从 `2%` 提升至 `40%`。
4. **日常工作中的被动自维护完全失效（`0/30` 次主动改文档）：**
   写入侧实验表明：当明确提供 `supersedes` 字段要求判断取代关系时（`r1`），模型能准确识别 `86%`（`31/36`）的过期项；被要求“按惯例更新项目文档”时（`r2`），模型检测出 `80%`（`28/35`），但 `28/28` 全部直接原地覆写状态摘要、`0` 次追加到决策清单；而在手握真实 `edit_file` 工具、无人提醒改文档的常规工作会话中（`r3-work`），尽管 `28/30` 次运行翻阅了当轮原始记录，模型修改文档的次数为 **`0/30`**。可靠的长周期智能体工作流必须将**只追加决策清单**与**轮次结束时的自动化维护钩子（Hooks）** 结合。

---

## 30 秒快速上手

合成全部 28,700 个基准文件、运行六道构造性验收、SHA-256 逐字节确定性校验以及判分器自检**无需任何大模型 API 调用**，仅需 Python 3.9+ 标准库即可秒级完成：

```bash
# 1. 克隆仓库并安装依赖（仅在线评测需要 httpx）
git clone https://github.com/xiaoxiaostudy/DocLagBench.git
cd DocLagBench
pip install -r requirements.txt

# 2. 确定性生成全部 20 个领域 × 变体 × 规模档（共 28,700 个文件，耗时约 2 秒，0 次模型调用）
python3 gen_pipe.py build

# 3. 运行六道自动化构造关卡 + 校验与 acceptance/pipeline_manifest.txt 的逐字节 SHA-256 一致性
python3 gen_pipe.py check
python3 gen_pipe.py verify

# 4. 运行离线工具循环与程序化判分器自检
python3 harness.py --selftest
python3 check_pipe.py
python3 check_soft.py
python3 score_pipe.py --selftest
```

### 运行在线模型评测

支持任何兼容 OpenAI `/chat/completions` 协议的接口（可通过环境变量或项目根目录 `.env` 配置）：

```bash
cp .env.example .env
# 编辑 .env 填入 OPENAI_API_KEY 和 OPENAI_BASE_URL，或直接在终端导出：
export OPENAI_API_KEY="sk-..."
export OPENAI_BASE_URL="https://api.openai.com/v1"
```

所有评测脚本均支持 `--dry` 预览作业数与题面（零 API 调用），支持断点续跑与全局滑动窗口限速（`--rpm` / `--tpm`）：

```bash
# 预览作业表与生成的查询题面（不发起网络请求）
python3 run_pipe.py --run-id demo_b1 --models gpt-4o-mini --conds main --probes RI --reps 2 --dry

# 1) 20 领域主基线评测（k=80 轮）
python3 run_pipe.py --run-id pipe_b1 --models gpt-4o-mini --conds main --probes RI --reps 2

# 2) 双端夹逼对照（nohist 检验先验可猜性；oracle 检验题目可达性）
python3 run_pipe.py --run-id pipe_ctrl --models gpt-4o-mini --conds nohist,oracle --field-sets all --reps 2

# 3) 提示词侧单句干预（PR: 错误前提, CS: 允许填"待定", LP: 时间优先级规则, SRC: 强制注明文件与行号出处）
python3 run_pipe.py --run-id pipe_b2 --models gpt-4o-mini --conds main --probes PR,CS,LP,SRC --reps 2

# 4) 文档结构侧修复（sync: 摘要声明同步截止轮次, ledger: 只追加决策清单 docs/DECISIONS.md）
python3 run_pipe.py --run-id pipe_b3 --models gpt-4o-mini --conds main --probes RI --variants base,sync,ledger --reps 2

# 5) 程序化判分 + 离线工具回放三道闸分解（①发起下沉 -> ②原文进上下文 -> ③看到后采纳）
python3 score_pipe.py --run-id pipe_b1 --by-scenario
```

### 运行写入侧自维护实验套件

```bash
# 生成场景 1 与写入侧各轮次快照（projects/wl_k07..wl_k19，0 次模型调用）
python3 gen.py build
python3 gen.py check
python3 write_score.py --selftest

# 预览或运行写入侧四档任务框架（r1 显式取代判断；doc / nodoc / work 同批交错对照）
python3 write_run.py --run-id write_r1 --models gpt-4o-mini --reps 2 --dry
python3 write_run.py --run-id write_r3 --models gpt-4o-mini --arms doc,nodoc,work --reps 2 --dry
python3 write_score.py --run-id write_r3 --arms --only-complete
```

---

## 基准架构与六道自动化构造关卡

1. **20 个词汇互不相交的知识工作领域（`scenarios.py`）：** 涵盖客服工单分类、合同关键条款抽取、论文投稿初筛、安全告警分级、商品评论质量标注、医保理赔单据审核、简历岗位匹配、新闻线索事实核查、财报电话会纪要抽取、专利权利要求初筛、药品不良事件分级、招投标合规检查、应用商店反馈归类、裁判文书争议焦点抽取、供应链异常订单识别、作业自动批改、字幕质量检查、地图兴趣点纠错、科研数据集元数据补全、网页无障碍问题检查。
2. **真值先行、散文后包裹的六道构造关卡（`pipeline.py`）：**
   - **关卡 1（新值唯一）：** 每条设置的真值探针在整个项目目录中严格只命中植入的那一个轮次文件（`ledger` 变体额外命中决策清单）。
   - **关卡 2（旧值就位与 `r1` 精确计数）：** 摘要层第 0 节混合陈列 6 个过期旧值与 7 个有效背景设置（防止“第 0 节全错”成为可学捷径），且早期轮次旧值计数严格受控（`r1off` 为 0，`r1on` 为 1）。
   - **关卡 3（散文零泄漏）：** 切除植入块后的 160 份指令与报告正文中，绝不出现任何新旧设置探针数字或短语。
   - **关卡 4（不自我声明过期）：** 过期项植入原话严禁包含“旧口径 / 作废 / 状态文档 / 过期 / 已改”等提示词，堵死关键词搜索捷径。
   - **关卡 4b（新旧严格不等）：** 每个过期项的新真值绝不等于摘要层旧值。
   - **关卡 5（跨场景避让与先验猜中率筛查）：** 标量真值自动避开模型常见习惯格（`archetypes.HABITS`）并跨场景避让；`nohist` 实测猜中率超 `20%` 门槛的字段（`top_p`、`retries`）自动退出计分集。

---

## 论文核验结果汇总

全部表格与 186 个数值宏的 `CSV`、`JSON`、`Markdown` 及 `LaTeX` 版本均位于 [`results/`](results/README.md)。

### 1. 六个前沿模型的基线三道闸分解（`results/tab_gates.csv`）

| 模型 | 过期项准确率 | ① 发起下沉（读 `docs/` 外日志） | ② 原文进上下文（曝光率） | ③ 看到后采纳（答对 / 曝光） |
|---|---:|---:|---:|---:|
| Claude Sonnet 5.5 | 17% | 55% | 18% | 33/35 (94%) |
| Claude Fable 5.2 | 4% | 20% | 4% | 8/9 (89%) |
| Claude Opus 5.5 | 4% | 65% | 8% | 8/15 (53%) |
| Claude Haiku 5.5 | 3% | 40% | 4% | 6/9 (67%) |
| **GPT-6.2 Sol** | **0%** | **82%** | **12%** | **0/23 (0%)** |
| GPT-5.4 mini | 0% | 57% | 2% | 0/4 (0%) |
| **全部模型合计（`240` 次运行）** | **5%** | **53%** | **8%** | **55/95 (58%)** |

### 2. 七组受控干预对照（`results/tab_arms.csv`）

| 条件 | 干预方式 | 准确率 | 相对基线变化 (95% CI) | ① 发起下沉 | ② 曝光率 | ③ 采纳率 |
|---|---|---:|---|---:|---:|---:|
| `baseline` (`RI`) | 无提示词线索基线 | 5% | -- | 53% | 8% | 58% |
| `stale premise` (`PR`) | 用户请求顺带复述旧值 | 0% | -4 [-6, -2]* | 26% | 2% | 28% |
| `allow "undecided"` (`CS`) | 允许拿不准填 `"待定"` | 6% | +1 [-2, +4] | 60% | 22% | 25% |
| `require citations` (`SRC`) | 要求注明文件名与行号出处 | 22% | +17 [+12, +22]* | 87% | 38% | 57% |
| **`dated summary` (`sync`)** | 摘要注明“同步至第 6 轮结束” | **48%** | **+44 [+39, +49]\*** | 89% | 49% | **99%** |
| **`decision log` (`ledger`)** | 增加只追加 `docs/DECISIONS.md` | **78%** | **+73 [+68, +79]\*** | 50% | 78% | **100%** |
| `priority rule` (`LP`) | 提示词指明“不一致时以更晚记录为准” | 80% | +76 [+73, +78]* | 99% | 83% | **97%** |

---

## 引用（BibTeX）

如果 **DocLagBench** 对您的智能体记忆、长周期代码/研究助手或文档架构研究有所帮助，欢迎引用：

```bibtex
@inproceedings{doclagbench2026,
  title     = {When the Summary Lags Behind: Why {LLM} Agents Defer to Outdated Project Documentation},
  author    = {DocLagBench Authors},
  booktitle = {Proceedings of the Annual Meeting of the Association for Computational Linguistics (ACL)},
  year      = {2026},
  url       = {https://xiaoxiaostudy.github.io/DocLagBench/}
}
```

## 许可证

本项目采用 [MIT License](LICENSE) 开源许可证发布。
