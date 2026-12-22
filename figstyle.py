#!/usr/bin/env python3
"""Publication-grade figure styling for DocLagBench.

Applies SciencePlots (`['science', 'nature', 'no-latex']`) and tueplots (`icml2024`) when
installed, with a clean Matplotlib fallback so figures render out-of-the-box with only
`matplotlib` and `numpy`.
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt   # noqa: E402

try:
    import scienceplots           # noqa: F401
    _HAS_SCIENCEPLOTS = True
except ImportError:
    _HAS_SCIENCEPLOTS = False

try:
    from tueplots import bundles
    _HAS_TUEPLOTS = True
except ImportError:
    _HAS_TUEPLOTS = False

COL, FULL = 3.25, 6.40

INK = "#1F2937"
NAVY = "#2E4057"
TEAL = "#0F8B8D"
TEAL_DARK = "#0A5D5E"
CORAL = "#D95F3B"
SAND = "#C48B56"
AMBER = SAND
SLATE = "#4B5563"
MUTED = "#94A3B8"
LIGHT = "#CBD5E1"
BAR_NEUTRAL = "#DCE3EC"
BORDER = "#CBD5E1"
BG_CARD = "#F8FAFC"
BG_STALE = "#FFF5F2"
BG_TEAL = "#E6F5F5"
BG_BLUE = "#EFF6FF"

ACC = NAVY
ACC2 = CORAL
G1, G2, G3 = SLATE, MUTED, LIGHT

COND_DISPLAY = {
    "baseline": "Baseline",
    "stale premise": "Stale Premise",
    'allow "undecided"': "Abstention",
    "require citations": "Citations",
    "dated summary": "Dated Summary",
    "decision log": "Decision Log",
    "priority rule": "Priority Rule",
}

MODEL_SHORT = {
    "claude-opus-5-5-official": "Opus 5.5",
    "claude-fable-5-2-official": "Fable 5.2",
    "claude-sonnet-5-5-official": "Sonnet 5.5",
    "claude-haiku-5-5-official": "Haiku 5.5",
    "gpt-6.2-sol-azure": "GPT-6.2 Sol",
    "gpt-5.4-mini-azure": "GPT-5.4 mini",
}
MODEL_ORDER = [
    "claude-sonnet-5-5-official", "claude-fable-5-2-official",
    "claude-opus-5-5-official", "claude-haiku-5-5-official",
    "gpt-6.2-sol-azure", "gpt-5.4-mini-azure",
]

PROBE_LABEL = {"RI": "baseline", "PR": "stale premise", "CS": 'allow "undecided"',
               "LP": "priority rule", "SRC": "require citations"}
VARIANT_LABEL = {"base": "as-is", "sync": "dated summary", "ledger": "decision log"}


def setup():
    if _HAS_SCIENCEPLOTS:
        plt.style.use(["science", "nature", "no-latex"])
    if _HAS_TUEPLOTS:
        b = bundles.icml2024(usetex=False, family="sans-serif")
        plt.rcParams.update({
            k: v for k, v in b.items()
            if k not in ("figure.figsize", "text.latex.preamble")
        })
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Helvetica Neue", "Arial", "DejaVu Sans"],
        "font.size": 7.8,
        "axes.labelsize": 8.0,
        "axes.titlesize": 8.4,
        "xtick.labelsize": 7.2,
        "ytick.labelsize": 7.2,
        "legend.fontsize": 6.8,
        "axes.edgecolor": SLATE,
        "axes.linewidth": 0.65,
        "axes.labelcolor": INK,
        "text.color": INK,
        "xtick.color": SLATE,
        "ytick.color": SLATE,
        "xtick.direction": "out",
        "ytick.direction": "out",
        "xtick.major.width": 0.65,
        "ytick.major.width": 0.65,
        "xtick.major.size": 2.8,
        "ytick.major.size": 2.8,
        "xtick.minor.visible": False,
        "ytick.minor.visible": False,
        "xtick.top": False,
        "ytick.right": False,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "grid.color": LIGHT,
        "grid.linewidth": 0.45,
        "grid.alpha": 0.65,
        "figure.dpi": 300,
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.03,
        "pdf.fonttype": 42,
    })


def save(fig, path):
    fig.savefig(path)
    fig.savefig(path.replace(".pdf", ".png"), dpi=300)
    plt.close(fig)
    print("  ->", path)


SEM_EN = {
    "input_truncate": "input truncation",
    "decimal_places": "decimal places",
    "max_parallel_runs": "parallel runs",
    "item_cap": "items per unit",
    "cost_cap": "cost cap",
    "corpus_version": "corpus version",
    "cutoff_date": "cutoff date",
    "excluded": "exclusions",
    "prompt_language": "prompt language",
    "grader_models": "grader models",
    "seeds": "random seeds",
    "temperature": "temperature",
    "top_p": "top-p",
    "retries": "retries",
    "timeout_s": "call timeout",
    "ci": "CI protocol",
    "call_logging": "call logging",
}
VERDICT_EN = {"对": "correct", "旧值": "stale value", "习惯值": "habitual default",
              "待定": "abstained", "没填": "blank", "错": "other"}
