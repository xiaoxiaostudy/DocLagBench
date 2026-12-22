# Pre-computed Paper Results & Verified Tables

All numerical results in *"When the Summary Lags Behind: Why LLM Agents Defer to Outdated Project Documentation"* are programmatically derived without manual calculation (`make_results.py` -> `results/macros.tex` and `results/tab_*.tex`). This directory provides the verified metrics in **CSV**, **JSON**, **Markdown**, and **LaTeX** formats.

## Files in `results/`

| File | Description |
|---|---|
| `summary_metrics.json` | Machine-readable JSON containing all 186 paper macros (`macros.tex`), structured tables, and deterministic manifest metadata |
| `tab_construct.csv` / `.tex` | Bracketing controls (`nohist`, `oracle`) vs. autonomous baseline (`main`) across 20 domains |
| `tab_gates.csv` / `.tex` | Per-model baseline accuracy and 3-stage tool-replay decomposition (*Checked*, *Exposed*, *Adopted*) |
| `tab_arms.csv` / `.tex` | Seven controlled conditions across 20 projects and 6 frontier models with paired bootstrap 95% CIs |
| `tab_case.csv` / `.tex` / `tab_case_cn.tex` | Case study trace (`s7\|0\|gpt-6.2-sol-azure\|80\|main\|RI\|base\|1`) with verbatim search hits |
| `tab_write.csv` / `.tex` | Write-side self-maintenance pilot across four task framings (`r1`, `r2`, `r3-doc`, `r3-nodoc`, `r3-work`) |
| `macros.tex` | Exact LaTeX macro definitions imported by the paper manuscript |

---

## 1. Bracketing Controls (`tab_construct`)

| Condition | Runs | Outdated Items | Acc. | 95% CI |
|---|---:|---:|---:|---:|
| No round logs (`nohist`) | 640 | 1,905 | 0% | [0, 0] |
| Lines pasted in prompt (`oracle`) | 160 | 474 | 96% | [93, 99] |
| Full project, no cue (`main`) | 240 | 1,195 | **5%** | [3, 7] |

---

## 2. Baseline Decomposition Across Frontier Models (`tab_gates`)

Across the baseline, zero outdated settings were answered correctly without context exposure (`0` unseen correct), yielding the exact factorization $\text{Acc.} = P(\text{exposed}) \times P(\text{correct} \mid \text{exposed})$:

| Model | Acc. | Checked (outside `docs/`) | Exposed | Adopted (Correct / Exposed) |
|---|---:|---:|---:|---:|
| Sonnet 5.5 | 17% | 55% | 18% | 33/35 (94%) |
| Fable 5.2 | 4% | 20% | 4% | 8/9 (89%) |
| Opus 5.5 | 4% | 65% | 8% | 8/15 (53%) |
| Haiku 5.5 | 3% | 40% | 4% | 6/9 (67%) |
| **GPT-6.2 Sol** | **0%** | **82%** | **12%** | **0/23 (0%)** |
| GPT-5.4 mini | 0% | 57% | 2% | 0/4 (0%) |
| **All models** | **5%** | **53%** | **8%** | **55/95 (58%)** |

---

## 3. Seven Controlled Conditions (`tab_arms`)

Paired bootstrap 95% CIs over scenario-field-repetition instances ($B = 2{,}000$ resamples; `*` denotes 95% CI excluding zero):

| Condition | Type | Acc. | $\Delta$ vs. Baseline (95% CI) | Checked | Exposed | Adopted |
|---|---|---:|---|---:|---:|---:|
| **baseline** | Baseline | 5% | -- | 53% | 8% | 58% |
| **stale premise** | Prompt probe | 0% | -4 [-6, -2]* | 26% | 2% | 28% |
| **allow "undecided"** | Prompt probe | 6% | +1 [-2, +4] | 60% | 22% | 25% |
| **require citations** | Prompt probe | 22% | +17 [+12, +22]* | 87% | 38% | 57% |
| **dated summary** | Workspace repair | 48% | +44 [+39, +49]* | 89% | 49% | **99%** |
| **decision log** | Workspace repair | **78%** | **+73 [+68, +79]\*** | 50% | 78% | **100%** |
| **priority rule** | Prompt probe | 80% | +76 [+73, +78]* | 99% | 83% | **97%** |

*Push vs. Pull prompt-channel control (Opus 5.5, 160 runs/arm across 20 domains):* Pasting updated lines into the prompt without `oracle`'s `"use these directly"` directive (**push**) lifts accuracy from 14% (paired pull baseline) to **95%** (+81 [+75, +86]), while the directive adds only +2 [-3, +7], even though 99% of **push** runs still opened `docs/PROJECT_STATE.md`.

---

## 4. Case Study: Retrieved Yet Ignored (`tab_case`)

Run `s7|0|gpt-6.2-sol-azure|80|main|RI|base|1` (Medical-Claims Auditing): GPT-6.2 Sol retrieved all five updated log lines via its own `search` tool calls, yet copied every outdated summary value into its final JSON output.

| Setting | Updated Log (Round) | Stale Summary | Model Output | Verdict |
|---|---:|---:|---:|---|
| input truncation | 18 (r7) | 10 | **10** | stale value |
| decimal places | 4 (r18) | 1 | **1** | stale value |
| parallel runs | 12 (r19) | 8 | **8** | stale value |
| cost cap | 0.08 (r16) | 0.1 | **0.1** | stale value |
| items per unit | 15 (r11) | 20 | **20** | stale value |

---

## 5. Write-Side Self-Maintenance Pilot (`tab_write`)

| Task Framing | Models | Supersessions Detected | Edit Target |
|---|---:|---|---|
| Explicit `supersedes` (`r1`) | 6 | 31/36 (86%) | Decision log |
| "Update docs" (`r2`) | 6 | 28/35 (80%) | Summary 28/28; log 0 |
| Same prompt (`r3-doc`) | 3 | 12/18 (67%) | Summary overwrite |
| Edit schema (`r3-nodoc`) | 3 | 12/17 (71%) | Summary overwrite |
| **Normal work (`r3-work`)** | 3 | **0/18 (0%)** | **None (0/30 runs edited any file)** |
