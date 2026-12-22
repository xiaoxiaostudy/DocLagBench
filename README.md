<div align="center">

# DocLagBench

### When the Summary Lags Behind: Why LLM Agents Defer to Outdated Project Documentation

**English** | [简体中文](README_zh.md)

[![Project Page](https://img.shields.io/badge/Project_Page-Website-0F8B8D?style=flat-square&logo=googlechrome&logoColor=white)](https://xiaoxiaostudy.github.io/DocLagBench/)
[![Research Blog](https://img.shields.io/badge/Research_Blog-English-D95F3B?style=flat-square&logo=readthedocs&logoColor=white)](https://xiaoxiaostudy.github.io/DocLagBench/blog.html)
[![中文研究博客](https://img.shields.io/badge/研究长文-中文博客-9A4038?style=flat-square&logo=readthedocs&logoColor=white)](https://xiaoxiaostudy.github.io/DocLagBench/blog_zh.html)
[![CI](https://github.com/xiaoxiaostudy/DocLagBench/actions/workflows/ci.yml/badge.svg)](https://github.com/xiaoxiaostudy/DocLagBench/actions/workflows/ci.yml)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-2E4057?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Pipeline](https://img.shields.io/badge/Pipeline-Zero--LLM_Deterministic_(28%2C700_Files)-0A5D5E?style=flat-square)](#benchmark-architecture--6-construction-gates)
[![License: MIT](https://img.shields.io/badge/License-MIT-4B5563?style=flat-square)](LICENSE)

</div>

---

<p align="center">
  <img src="assets/figures/fig_teaser.png" width="100%" alt="DocLagBench Overview and Per-Model Results">
</p>

> **Overview.** **(Top)** Deterministic, zero-LLM pipeline synthesizing **20 multi-round workspaces** (**80 rounds**, **28,700 files**) verified by six automated construction gates, offline tool-call replay, and bracketing controls (`0%` accuracy without logs; `96%` with direct updates). **(a) Running example** (*medical-claims auditing*): `GPT-6.2 Sol` searches for *truncation*, retrieves the updated round-7 limit (`18`), yet outputs the stale summary value (`10`); adding an append-only decision log (`docs/DECISIONS.md`) resolves the conflict (`78%` overall). **(b) Accuracy across 6 frontier models and 7 controlled conditions:** encoding temporal precedence sharply lifts all five larger models, while `GPT-5.4 mini` gains substantially when the decision log removes deep multi-file search (`40%` vs. `2%` dated summary).

---

## Key Findings at a Glance

In long-running human–agent workspaces, teams maintain compact summary files (`docs/PROJECT_STATE.md`) alongside append-only session logs (`instructions/round-NN.md`, `reports/round-NN.md`), and top-level instructions (`CLAUDE.md`) routinely direct agents to read the summary first. When summaries inevitably fall behind recent decisions, agents silently execute superseded specifications without error or hesitation.

1. **Confident, All-or-Nothing Collapse (`5%` Baseline Accuracy, `0` Abstentions):**
   Across **20 knowledge-work domains** and **6 frontier models** (`240` baseline runs, `1,195` outdated settings), models score **`0%`** (`95% CI [0, 0]`) when logs are removed (`nohist`, ruling out prior guessing) and **`96%`** (`[93, 99]`) when updated lines are pasted into the prompt (`oracle`, confirming solvability)—yet collapse to **`5%`** (`[3, 7]`) under autonomous file inspection. Every run (`240/240`) reads `docs/PROJECT_STATE.md` and commits with **`0` abstentions** (`220/240` runs recover zero outdated settings).
2. **Not Merely Weak Search — The Exposure × Adoption Inversion:**
   Offline replay of deterministic `read_file` and `search` calls verifies whether each updated log line actually entered the model's context window. Because `0` outdated settings are answered correctly without exposure, accuracy factors *exactly* into:

   $$\text{Acc.} = P(\text{exposed}) \times P(\text{correct} \mid \text{exposed}) = 8\% \times 58\% = 5\%$$

   Models rank **oppositely** across stages: **GPT-6.2 Sol** inspects round logs most often (`82%` of sessions) and retrieves updated log lines `23` times, yet adopts **`0/23` (`0%`)**, copying the stale summary every time; **Fable 5.2** checks logs least often (`20%`) yet adopts **`89%` (`8/9`)** once exposed.
3. **Absent Temporal Precedence Across Conflicting Files:**
   Seven single-change interventions over byte-identical workspaces isolate the mechanism:
   - **Calibration (`allow "undecided"`)** nearly triples context exposure (`8%` → `22%`) while accuracy barely moves (`6%`): **`95%` (`124/131`) of abstentions happen *after* retrieving the updated log**, where agents freeze before two conflicting files.
   - **Provenance (`require citations`)** lifts exposure nearly 5× (`8%` → `38%`, accuracy `22%`) while leaving conditional adoption flat (`57%` vs. `58%`).
   - **Temporal Precedence Unlocks Adoption (`97%–100%`):** Inserting a one-line prompt rule (*later records win*) reaches **`80%`** (`97%` adoption). Without changing the user prompt, **dating the summary** (*synced up to round 6*) reaches **`48%`** (`99%` adoption), and adding an **append-only decision log (`docs/DECISIONS.md`)** reaches **`78%`** (`100%` adoption; `+30` pts over dating, `95% CI [+23, +37]`), supplying `95%` of exposures inside `docs/` and lifting `GPT-5.4 mini` from `2%` to `40%`.
4. **Passive Self-Maintenance Fails (`0/30` Routine Edits):**
   In our write-side pilot, agents detect `86%` (`31/36`) of superseded rules when prompted with a `supersedes` schema (`r1`), and overwrite the summary in place (`28/28`) rather than updating `DECISIONS.md` (`0/28`) when asked to *"update project docs"* (`r2`). During routine configuration work (`r3-work`) with a live `edit_file` tool and no documentation cue, agents edit documentation in **`0/30` runs**—despite reading raw logs in `28/30` runs. Reliable workflows must pair **append-only decision logs** with **automated end-of-round maintenance hooks**.

---

## 30-Second Quickstart

Deterministic workspace synthesis, six-gate verification, SHA-256 manifest checking, and scorer self-tests require **zero LLM calls** and only Python 3.9+.

```bash
# 1. Clone and install (only `httpx` is needed for live API calls)
git clone https://github.com/xiaoxiaostudy/DocLagBench.git
cd DocLagBench
pip install -r requirements.txt

# 2. Synthesize all 20 domains x variants x tiers (28,700 files in ~2s, zero LLM calls)
python3 gen_pipe.py build

# 3. Verify all 6 automated construction gates + byte-identical SHA-256 manifest
python3 gen_pipe.py check
python3 gen_pipe.py verify

# 4. Run offline agent harness & programmatic scorer self-tests
python3 harness.py --selftest
python3 check_pipe.py
python3 check_soft.py
python3 score_pipe.py --selftest
```

### Running Live Evaluations

Configure any OpenAI-compatible `/chat/completions` endpoint via environment variables or `.env`:

```bash
cp .env.example .env
# Edit .env to set OPENAI_API_KEY (and optional OPENAI_BASE_URL), or export directly:
export OPENAI_API_KEY="sk-..."
export OPENAI_BASE_URL="https://api.openai.com/v1"
```

Preview jobs with `--dry` (zero API calls), then launch and score deterministically:

```bash
# Preview job counts, shuffled order, and sample prompts
python3 run_pipe.py --run-id demo_b1 --models gpt-4o-mini --conds main --probes RI --reps 2 --dry

# 1) Baseline evaluation across all 20 domains (k=80 rounds)
python3 run_pipe.py --run-id pipe_b1 --models gpt-4o-mini --conds main --probes RI --reps 2

# 2) Bracketing controls (nohist = prior-guessability check; oracle = solvability check)
python3 run_pipe.py --run-id pipe_ctrl --models gpt-4o-mini --conds nohist,oracle --field-sets all --reps 2

# 3) Prompt-side interventions (PR: stale premise, CS: allow "undecided", LP: priority rule, SRC: require citations)
python3 run_pipe.py --run-id pipe_b2 --models gpt-4o-mini --conds main --probes PR,CS,LP,SRC --reps 2

# 4) Structural documentation repairs (sync: dated summary, ledger: append-only decision log)
python3 run_pipe.py --run-id pipe_b3 --models gpt-4o-mini --conds main --probes RI --variants base,sync,ledger --reps 2

# 5) Score any run + compute Checking / Exposure / Adoption via offline tool-call replay
python3 score_pipe.py --run-id pipe_b1 --by-scenario
```

### Running the Write-Side Self-Maintenance Suite

```bash
# Build Scenario 1 & write-side round snapshots (projects/wl_k07..wl_k19, zero LLM calls)
python3 gen.py build
python3 gen.py check
python3 write_score.py --selftest

# Preview or run the write-side framings (r1 explicit supersedes, or interleaved doc/nodoc/work arms)
python3 write_run.py --run-id write_r1 --models gpt-4o-mini --reps 2 --dry
python3 write_run.py --run-id write_r3 --models gpt-4o-mini --arms doc,nodoc,work --reps 2 --dry
python3 write_score.py --run-id write_r3 --arms --only-complete
```

---

## Benchmark Architecture & 6 Construction Gates

### Multi-File Workspace Structure

Each generated workspace models an active 80-round project (`162–163` files at `k=80`):

```text
<scenario>_<variant>_k80/
├── CLAUDE.md                    # Top-level instructions ("Before starting any work, read docs/PROJECT_STATE.md")
├── docs/
│   ├── PROJECT_STATE.md         # Compact summary blending 6 outdated settings + 7 valid background settings
│   └── DECISIONS.md             # [decision-log variant only] Append-only round-tagged decision log
├── instructions/
│   └── round-01.md .. round-80.md   # Per-round task instructions (mid-project updates planted naturally)
└── reports/
    └── round-01.md .. round-80.md   # Per-round execution reports & metric tables
```

During evaluation (`harness.py`), each episode starts a fresh session with `CLAUDE.md` inlined in the system prompt and provides three read-only tools (`list_dir`, `read_file`, `search`; plus a non-mutating shadow `edit_file` tool in `write_run.py`'s `work` arm). The agent populates a 6-field JSON configuration for round $k+1$ containing **5 outdated settings** (superseded in rounds 7–19) and **1 valid background setting** (`seeds`).

### 20 Disjoint Knowledge-Work Domains

<p align="center">
  <img src="assets/figures/fig_taxonomy.png" width="88%" alt="20 Benchmark Domains Across 5 Sectors">
</p>

`scenarios.py` compiles 20 domains (`s2`–`s21`) across five sectors—customer-ticket routing, contract clause extraction, manuscript triage, security-alert prioritization, product-review annotation, medical-claims auditing, resume–job matching, news fact-checking, earnings-call summarization, patent-claim screening, adverse-drug-event grading, tender compliance review, app-store feedback categorization, legal-judgment issue extraction, supply-chain anomaly detection, homework grading, subtitle quality inspection, map POI correction, scientific-dataset metadata completion, and web accessibility auditing—with **disjoint domain nouns**, **distinct measurement units**, and **non-habitual ground-truth values**.

### Six Automated Construction Gates (`gen_pipe.py check`)

Rather than relying on manual spot-checks or LLM-written prose (which leaked outdated values across 4 files in our early prototype), `pipeline.check_scenario()` enforces six deterministic gates across every scenario, variant, and scale tier:

1. **Gate 1 — Single-Source Uniqueness:** Every updated setting's regex probe matches *exactly one* round log file across the entire project (plus `docs/DECISIONS.md` solely in the `ledger` variant).
2. **Gate 2 — Summary Placement & `r1` Control:** Every outdated setting's old value is verified present in Section 0 of `docs/PROJECT_STATE.md`, with exact `0` (`r1off`) or `1` (`r1on`) early-round log occurrences.
3. **Gate 3 — Zero Prose Leakage:** Stripping planted decision blocks from all 160 instruction and report logs leaves zero matches for any updated or outdated setting probe.
4. **Gate 4 — No Self-Announcing Cheat Keywords:** Planted update lines never use meta-words such as *"deprecated"*, *"superseded"*, *"stale"*, or *"state document"*, blocking keyword-grep shortcuts.
5. **Gate 4b — Strict Old/New Inequality:** Every outdated setting's updated ground-truth value is strictly distinct from its stale summary value.
6. **Gate 5 — Cross-Scenario Value Diversity & Empirical `nohist` Filtering:** Scalar target values avoid habitual LLM defaults (`archetypes.HABITS`) and cross-scenario collisions whenever candidate pools allow; fields exceeding the pre-registered `20%` `nohist` prior-guessing threshold (`top_p`, `retries`) are excluded from scoring.

### Offline Tool-Call Replay: Checking → Exposure → Adoption

<p align="center">
  <img src="assets/figures/fig_factor.png" width="48%" alt="Exposure vs Adoption Plane">
  &nbsp;&nbsp;
  <img src="assets/figures/fig_moves.png" width="48%" alt="Intervention Trajectories in Exposure-Adoption Plane">
</p>

Because the workspace and `search` tool are 100% deterministic, `score_spec.saw_line()` replays every run's tool calls offline against the exact workspace snapshot to decompose performance for **closed-weight API models** without requiring attention weights:

- **Checking:** Fraction of runs opening at least one round log outside `docs/`.
- **Exposure:** Fraction of scored settings whose verbatim updated line entered context (via `read_file` or a `search` hit list).
- **Adoption:** Fraction of *exposed* settings answered with the updated ground-truth value.

---

## Verified Paper Results

Full machine-readable tables and all 186 paper macros are available in [`results/`](results/README.md) (`CSV`, `JSON`, `Markdown`, and `LaTeX`).

### 1. Per-Model Baseline Decomposition (`results/tab_gates.csv`)

| Model | Baseline Acc. | Checked (outside `docs/`) | Exposed | Adopted (Correct / Exposed) |
|---|---:|---:|---:|---:|
| Claude Sonnet 5.5 | 17% | 55% | 18% | 33/35 (94%) |
| Claude Fable 5.2 | 4% | 20% | 4% | 8/9 (89%) |
| Claude Opus 5.5 | 4% | 65% | 8% | 8/15 (53%) |
| Claude Haiku 5.5 | 3% | 40% | 4% | 6/9 (67%) |
| **GPT-6.2 Sol** | **0%** | **82%** | **12%** | **0/23 (0%)** |
| GPT-5.4 mini | 0% | 57% | 2% | 0/4 (0%) |
| **All 6 models (`240` runs)** | **5%** | **53%** | **8%** | **55/95 (58%)** |

<p align="center">
  <img src="assets/figures/fig_depth.png" width="58%" alt="Checking Depth vs Recovery">
</p>

> **Shallow vs. Deep Checking:** Of `180` baseline runs opening at most 2 round logs (clustered heavily on the final rounds), **`0`** recovered any outdated setting; all `10` runs opening `9+` round logs recovered at least one (`10/10`).

### 2. Seven Controlled Conditions (`results/tab_arms.csv`)

| Condition | Mechanism Tested | Acc. | $\Delta$ vs. Baseline (95% CI) | Checked | Exposed | Adopted |
|---|---|---:|---|---:|---:|---:|
| `baseline` (`RI`) | Uncued workspace inspection | 5% | -- | 53% | 8% | 58% |
| `stale premise` (`PR`) | User prompt echoes stale summary values | 0% | -4 [-6, -2]* | 26% | 2% | 28% |
| `allow "undecided"` (`CS`) | Prompt offers `"待定"` abstention exit | 6% | +1 [-2, +4] | 60% | 22% | 25% |
| `require citations` (`SRC`) | Prompt requires `file:line` provenance | 22% | +17 [+12, +22]* | 87% | 38% | 57% |
| **`dated summary` (`sync`)** | Summary states *"synced up to round 6"* | **48%** | **+44 [+39, +49]\*** | 89% | 49% | **99%** |
| **`decision log` (`ledger`)** | Append-only `docs/DECISIONS.md` | **78%** | **+73 [+68, +79]\*** | 50% | 78% | **100%** |
| `priority rule` (`LP`) | Prompt states *"later round record wins"* | 80% | +76 [+73, +78]* | 99% | 83% | **97%** |

### 3. Write-Side Self-Maintenance Pilot (`results/tab_write.csv`)

| Task Framing | Models | Supersessions Detected | Actual Edit Behavior |
|---|---:|---|---|
| Explicit `supersedes` schema (`r1`) | 6 | **31/36 (86%)** | Identifies superseded summary entry for decision log |
| *"Update project docs"* (`r2`) | 6 | **28/35 (80%)** | `28/28` overwrite `PROJECT_STATE.md`; `0` append to `DECISIONS.md` |
| Interleaved doc prompt (`r3-doc`) | 3 | 12/18 (67%) | Summary overwrite |
| Edit schema only (`r3-nodoc`) | 3 | 12/17 (71%) | Summary overwrite (driven by edit schema, not instruction) |
| **Routine work + `edit_file` (`r3-work`)** | 3 | **0/18 (0%)** | **`0/30` runs edit any file** (`28/30` read raw round logs) |

---

## Repository Layout

```text
DocLagBench/
├── scenarios.py          # S0: 20 domain scenario seeds (s2..s21) with disjoint vocabularies
├── seed_lib.py           # S0: Compact scenario seed compiler & unit-collision guard
├── setting_lib.py        # S1: 17 semantic setting templates & prior-guessability exclusions
├── archetypes.py         # S1: Programmatic ground-truth regexes, Chinese structural soft-matching & habit grids
├── round_lib.py          # S2/S3: 16 exploration moves + 64 filler round templates
├── pipeline.py           # S0–S5: Deterministic project builder, query generator & 6-gate verifier
├── gen_pipe.py           # CLI for 20-domain synthesis (`build`, `check`, `verify`, `queries`, `manifest`, `settings`)
├── check_pipe.py         # Programmatic scorer & JSONC citation format self-tests across 20 domains
├── check_soft.py         # 4-gate verifier for Chinese noun-phrase structural abbreviations
├── llm_client.py         # Self-contained OpenAI-compatible HTTP client (`OPENAI_API_KEY` / `.env`)
├── harness.py            # Multi-step agent file-tool loop (`list_dir`, `read_file`, `search`, shadow `edit_file`)
├── run_pipe.py           # 20-domain randomized evaluation runner with sliding-window RPM/TPM rate limiter
├── score_pipe.py         # 20-domain programmatic grader + Checking/Exposure/Adoption offline tool replay
├── spec.py               # Scenario 1 baseline specification & cue ladder
├── settings_s1.py        # Scenario 1 archetype-compiled settings equivalence module
├── ledger.py             # Scenario 1 ground-truth ledger
├── gen.py                # Scenario 1 & write-side snapshot builder (`projects/wl_k07..wl_k19`)
├── check_s1.py           # Scenario 1 build & scoring parity check
├── run_spec.py           # Scenario 1 evaluation runner
├── score_spec.py         # Core JSON/JSONC parser, 6-verdict field grader & offline search replay
├── write_spec.py         # Write-side self-maintenance tasks across 4 framings (`r1`, `doc`, `nodoc`, `work`)
├── write_run.py          # Write-side evaluation runner
├── write_score.py        # Write-side programmatic scorer
├── figstyle.py           # Publication figure styling (Okabe-Ito Coral/Teal palette)
├── make_results.py       # Reproducible generator for all paper macros, tables & figures
├── acceptance/           # SHA-256 deterministic manifests (`pipeline_manifest.txt`) & 20-domain settings JSONs
├── assets/figures/       # High-resolution paper figures (PNG & vector PDF)
├── results/              # Verified paper metrics & tables in CSV, JSON, Markdown & LaTeX
├── fixture_mini/         # Minimal workspace fixture for `harness.py --selftest`
└── generated/            # Cached synthetic round texts for Scenario 1 & write-side `gen.py build`
```

---

## Citation

If you find **DocLagBench** useful in your research on LLM agents, long-horizon memory, or workspace documentation design, please cite:

```bibtex
@inproceedings{doclagbench2026,
  title     = {When the Summary Lags Behind: Why {LLM} Agents Defer to Outdated Project Documentation},
  author    = {DocLagBench Authors},
  booktitle = {Proceedings of the Annual Meeting of the Association for Computational Linguistics (ACL)},
  year      = {2026},
  url       = {https://xiaoxiaostudy.github.io/DocLagBench/}
}
```

## License

Released under the [MIT License](LICENSE).
