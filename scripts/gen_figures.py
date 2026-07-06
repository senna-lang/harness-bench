#!/usr/bin/env python3
"""harness-bench-comparison 記事用の図1-3を生成する。
データは §4 マトリクス（full run k=3 中央値, 2026-07-02）と初回ターン baseline 比較の実測値。
"""
import os
import matplotlib
import matplotlib.pyplot as plt
import numpy as np

matplotlib.rcParams["font.family"] = [
    "Hiragino Sans",
    "Arial Unicode MS",
    "DejaVu Sans",
]
matplotlib.rcParams["axes.edgecolor"] = "#444"
matplotlib.rcParams["axes.labelcolor"] = "#222"
matplotlib.rcParams["text.color"] = "#222"
matplotlib.rcParams["xtick.color"] = "#222"
matplotlib.rcParams["ytick.color"] = "#222"

# Default: this repo's run figures dir. Override with FIG_OUT=... for e.g. an article img dir.
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.environ.get(
    "FIG_OUT",
    os.path.join(_REPO, "results", "2026-07-02-qwen3-coder-30b", "figures"),
)
os.makedirs(OUT, exist_ok=True)

HARNESSES = ["Claude Code", "Codex CLI", "opencode", "Pi", "qwen-code"]
COLORS = ["#e07a5f", "#3d5a80", "#81b29a", "#f2cc8f", "#9b5de5"]
INPUT_TOK = [370314, 75227, 91702, 34909, 190233]
OUTPUT_TOK = [2495, 1277, 1261, 1473, 1730]
TURNS = [18.0, 13.0, 10.0, 11.0, 10.0]
TOK_PER_TURN = [20712, 5885, 9296, 3307, 19196]

# --- Figure 1: 主比較バー (input/output token 積み上げ) ---
fig, ax = plt.subplots(figsize=(8, 5), dpi=150)
x = np.arange(len(HARNESSES))
ax.bar(x, INPUT_TOK, color=COLORS, label="input tokens", alpha=0.85)
ax.bar(x, OUTPUT_TOK, bottom=INPUT_TOK, color="#333", label="output tokens", alpha=0.85)
for i, (inp, out) in enumerate(zip(INPUT_TOK, OUTPUT_TOK)):
    total = inp + out
    ax.text(i, total + 8000, f"{total:,}", ha="center", fontsize=9, color="#222")
ax.set_xticks(x)
ax.set_xticklabels(HARNESSES)
ax.set_ylabel("tokens (k=3 中央値, 共通成功タスク)")
ax.set_title("Harness別 token消費比較（固定モデル: Qwen3-Coder-30B-A3B, RunPod A6000）")
ax.legend()
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig(f"{OUT}/fig1-token-comparison.png")
plt.close(fig)

# --- Figure 2: token/turn 散布 (turns vs tok/turn) ---
fig, ax = plt.subplots(figsize=(7, 6), dpi=150)
for i, name in enumerate(HARNESSES):
    ax.scatter(TURNS[i], TOK_PER_TURN[i], s=220, color=COLORS[i], edgecolor="#222", linewidth=1.2, zorder=3)
    ax.annotate(
        name,
        (TURNS[i], TOK_PER_TURN[i]),
        textcoords="offset points",
        xytext=(10, 8),
        fontsize=10,
    )
ax.set_xlabel("turns (中央値)")
ax.set_ylabel("tok/turn (中央値)")
ax.set_title("「ターンが多い型」 vs 「1ターンが重い型」")
ax.axhline(np.median(TOK_PER_TURN), color="#aaa", linestyle="--", linewidth=1, zorder=1)
ax.axvline(np.median(TURNS), color="#aaa", linestyle="--", linewidth=1, zorder=1)
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig(f"{OUT}/fig2-turns-vs-tokperturn.png")
plt.close(fig)

# --- Figure 3: 初回ターン baseline vs 成長分の内訳 (Codex は baseline 不明のため除外) ---
names3 = ["Claude Code", "qwen-code", "opencode", "Pi"]
colors3 = ["#e07a5f", "#9b5de5", "#81b29a", "#f2cc8f"]
baseline = [19048, 17747, 7155, 1591]
total3 = [372810, 191963, 92964, 36382]
growth = [t - b for t, b in zip(total3, baseline)]
growth_x = [19.4, 10.7, 12.8, 21.9]  # 記事本文の公表値(median-of-ratios)に合わせる。ratio-of-medians とは一致しない

fig, ax = plt.subplots(figsize=(8, 5), dpi=150)
x = np.arange(len(names3))
ax.bar(x, baseline, color=colors3, alpha=0.9, label="初回ターン input (土台)")
ax.bar(x, growth, bottom=baseline, color="#333", alpha=0.55, label="会話成長分 (2ターン目以降の増加)")
for i, gx in enumerate(growth_x):
    ax.text(i, total3[i] + 8000, f"{gx:.1f}x", ha="center", fontsize=10, color="#222")
ax.set_xticks(x)
ax.set_xticklabels(names3)
ax.set_ylabel("input tokens (中央値)")
ax.set_title("初回ターンの土台 vs 会話成長分（Codex は turn単位 usage 非対応のため除外）")
ax.legend()
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig(f"{OUT}/fig3-baseline-vs-growth.png")
plt.close(fig)

print("saved:")
print(f"  {OUT}/fig1-token-comparison.png")
print(f"  {OUT}/fig2-turns-vs-tokperturn.png")
print(f"  {OUT}/fig3-baseline-vs-growth.png")
