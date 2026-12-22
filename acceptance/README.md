# 管道验收基准（2026-12-11）

`baseline_manifest.txt` = 手写版生成器 `gen.py build` 产出的 `projects/` 全部 1016 个文件的 sha256。

已核实 `gen.py build` 在 `generated/` 缓存固定时**逐字节确定**（快照后重跑，`diff -rq` 空）。
所以管道的验收不需要跑评测：

```
python3 -I gen.py build          # 改成走管道之后
cd projects && find . -type f | sort | xargs shasum -a 256 | diff - ../acceptance/baseline_manifest.txt
```

**空 diff = 管道没有引入任何线索、任何噪声。** 这比跑 192 次评测再比数字强得多，
因为评测有 ±9 个点的批次噪声（T3 c0 在 r5/r6 是 10%、r9 是 19%、r10 是 16%），
根本分辨不出管道引入的小偏差。

评测复现（spec_r9/r10 的四档数字）留作空 diff 之后的一次确认，不作为主要判据。

验收通过后才允许加 `r1` 因子（见 `../stale_r1_audit.md`）和扩场景。

---

## 第一次验收结果（2026-12-11）—— 通过

S1 原型模块 `archetypes.py` + 场景 1 的原型实例 `settings_s1.py`。
切换方式：`PROJMEM_SETTINGS=s1 python3 -I gen.py build`（手写版 `spec.py` 原样保留，它是基准）。

| 判据 | 结果 |
|---|---|
| build 侧：field/kind/where/plant/stale_plant 与手写版逐字相同 | **一致**（18/18） |
| 真值 | **一致**（18/18） |
| 判分侧：重判 `runs_local/spec_*` 全部运行 | **4742 条判决全部一致** |
| `projects/` 1016 个文件 sha256 | **空 diff** |
| `gen.py check`（唯一性探针 + 反探针 + 措辞检查） | 与手写版同样通过，3 个 LEAK note 是已知遗留 |

正则字面与手写版不同但判决一致的条目：S07、S08、S09、S10。
前三个是 `^90$` vs `^\s*90\s*$`（`score_field` 已 strip，等价），S10 是 `re.escape` 把 `-` 转义了。

**S16 / S17 / S18——也就是 T3/T5 主实验的三个字段——的 accept 和 wrong 由原型逐字符算出，和手写版完全一样。**

### 这次验收顺手查出一个标签 bug

S09 的 `wrong` 原来是 `["20", "10", "5"]`。过期项的 `wrong` 只该放摘要层喂的那个旧值（20）；
10 和 5 是习惯值，填它们是「错」，不是「旧值」。

`spec_r1` 里有一条运行答了 `max_comments_per_pr: 5`，被误标成「旧值」。
4742 条判决里 1 条，**不影响任何准确率**（「对」的判定没动），只影响错误类型的拆分。
已在 `spec.py` 修正并注明。原型版的规则（stale 项 wrong = 仅旧值）是对的，手写版是错的。

### 还没做的

- `UNSAFE_FILLER_WORDS` / `SAFE_TITLES` / `DECOYS` / `TASKS` / `PROBES` / `ANTI_PROBES`
  目前从 `spec.py` 转出，不是生成的。它们是场景内容，归 S0 / S4 / S5 管（见 `../pipeline_design.md`）。
- `A.derived` 原型（传播型 PI 过期项）写好了但一条实例都没有。
- `A.draw`（真值抽在习惯格之外）写好了但只有新场景会用到。
