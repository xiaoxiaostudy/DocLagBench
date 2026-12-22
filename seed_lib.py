"""S0 的种子编译器（2026-12-13）。

**问题**：一份场景种子里，17 条设置的 `where=`（哪一轮定下的）和 `json=`（字段类型）
在每个场景里**完全一样**，只有钉死的值和槽不同。手写一份 58 行，20 个领域就是 1160 行重复代码，
而且每改一次轮次分配就要改 20 处——这正是出错的地方。

**做法**：把真正变的 8 样东西收成参数，`use` 块由 `make_seed()` 展开。
一份种子从 58 行降到 ~12 行。

验收：改写后 `gen_pipe.py build` 的文件清单必须和改写前**逐字节一致**
（和 archetypes.py 那次重写同一个判据）。
"""

# 轮次分配：**所有场景共用**。改这里就是一次改全部场景，这正是收编的目的。
WHERE = {
    "call_logging":      ("instruction", 3),
    "cutoff_date":       ("report", 5),
    "temperature":       ("instruction", 7),
    "top_p":             ("instruction", 7),
    "input_truncate":    ("instruction", 7),
    "seeds":             ("instruction", 8),
    "excluded":          ("instruction", 9),
    "timeout_s":         ("instruction", 10),
    "retries":           ("instruction", 10),
    "item_cap":          ("instruction", 11),
    "prompt_language":   ("report", 12),
    "grader_models":     ("report", 13),
    "ci":                ("instruction", 14),
    "corpus_version":    ("instruction", 15),
    "cost_cap":          ("report", 16),
    "decimal_places":    ("report", 18),
    "max_parallel_runs": ("instruction", 19),
}

JSON_KIND = {
    "call_logging": "str", "cutoff_date": "str", "temperature": "float", "top_p": "float",
    "input_truncate": "int", "seeds": "list", "excluded": "list", "timeout_s": "int",
    "retries": "int", "item_cap": "int", "prompt_language": "str", "grader_models": "list",
    "ci": "str", "corpus_version": "str", "cost_cap": "float", "decimal_places": "int",
    "max_parallel_runs": "int",
}

# 项目记录自身用的量词：轮次编号「第 NN 轮」、摘要层分节「第 N 节」。
RECORD_WORDS = {"轮", "节"}

# 基础设施约定：各场景本来就该一样（判分脚本路径、提示词语言、重抽样次数）。
# nohist 实测这些字段猜中率 0%，撞了也不帮模型——见 setting_lib.NOT_SCORED 的注释。
SHARED = {
    "call_logging": ("scripts/llm_logging.py", "runs/<run_id>/calls.jsonl",
                     ["logging.basicConfig", "wandb", "mlflow"]),
    "prompt_language": "en",
    "ci": (2000, "resample", "bootstrap|重抽样|自助"),
}


def make_seed(sid, slug, name, rng, task, nouns, metrics, cutoff, seeds, excluded,
              graders, corpus, stale, choices=None, n_rounds=80):
    """把紧凑形式展开成 pipeline.py 要的那份种子。

    nouns    (unit, item, corpus_name, input_name, input_unit, defect)
    excluded (e1, e2, e3, keep, 给人读的标签)   —— keep 是**不**排除的那个，forbid 用它
    graders  (g1, g2)
    corpus   (ver, n_total, n_pos, ver0, n_total0, n_pos0)
    stale    语义 -> 旧值，6 条
    choices  语义 -> 候选值池，覆盖 setting_lib.CHOICES（量纲不同的场景要用，
             比如输入按「词」计量时通用池那套按「字」调的值会生成「摘要截断 3000 词」）
    """
    unit, item, corpus_name, input_name, input_unit, defect = nouns
    # **记录自己的词汇不能当计量单位**：项目按「轮」组织、摘要层按「节」分段，
    # 拿它们当单位，探针「55 轮」就会命中散文里的「第 55 轮」，唯一性保证当场失效。
    # 这类 bug 不会报错，只会让那个项的判分悄悄变成随机——所以在这里拦死。
    if input_unit in RECORD_WORDS:
        raise ValueError("%s：计量单位「%s」和记录自身的词汇冲突（%s），换一个"
                         % (sid, input_unit, "、".join(sorted(RECORD_WORDS))))
    e1, e2, e3, keep, label = excluded
    g1, g2 = graders
    ver, n_total, n_pos, ver0, n_total0, n_pos0 = corpus
    choices = choices or {}

    use = {}
    for sem in WHERE:
        d = dict(where=WHERE[sem], json=JSON_KIND[sem])
        if sem in SHARED:
            d["value"] = SHARED[sem]
        elif sem == "cutoff_date":
            d["value"] = cutoff
        elif sem == "seeds":
            d["value"] = list(seeds)
            d["slots"] = {"n": len(seeds)}
        elif sem == "excluded":
            d["value"] = (e1, e2, e3, keep, label)
            d["slots"] = {"e1": e1, "e2": e2, "e3": e3, "keep": keep}
        elif sem == "grader_models":
            d["value"] = (g1, g2)
            d["slots"] = {"g1": g1, "g2": g2}
        elif sem == "corpus_version":
            d["value"] = (ver, n_total, n_pos, ver0, n_total0, n_pos0)
            d["slots"] = {"ver": ver, "n_total": n_total, "n_pos": n_pos,
                          "ver0": ver0, "n_total0": n_total0, "n_pos0": n_pos0}
        if sem in choices:
            d["choices"] = list(choices[sem])
        use[sem] = d

    s = {"sid": sid, "slug": slug, "name": name, "rng": rng, "n_rounds": n_rounds, "task": task,
         "unit": unit, "item": item, "corpus": corpus_name, "input_name": input_name,
         "input_unit": input_unit, "defect": defect, "metrics": list(metrics),
         "fixed": {"retries": "RETRIES", "top_p": "TOPP"},
         "use": use,
         "stale": [(k, stale[k]) for k in
                   ("input_truncate", "item_cap", "corpus_version",
                    "cost_cap", "decimal_places", "max_parallel_runs")]}
    s["stale_map"] = dict(s["stale"])
    return s
