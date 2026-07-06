# Run 2026-07-02 — Qwen3-Coder-30B-A3B (RunPod RTX A6000)

本番計測。固定モデル Qwen3-Coder-30B-A3B の上で 5 harness（Claude Code / Codex / opencode / Pi / qwen-code）を同一タスクに走らせ、token 消費を実測した。環境・バージョンの機械可読メタは [`manifest.json`](./manifest.json)。

## ディレクトリ

git 管理するのは**サマリのみ**。冗長な生ダンプ（`raw/`）は `.gitignore` 済みで、`scripts/run-bench.sh` / `scripts/wire-capture.sh` の再実行で生成できる。

| path | git | 中身 |
|---|---|---|
| `manifest.json` | ✅ | 実行環境（モデル・GPU・num_ctx・5 harness の version など） |
| `results-full.csv` | ✅ | 本番 75 run（5 harness × 5 問 × k3）の集計。harness,problem,k,pytest_exit,pass,input_tokens,output_tokens,exact,wall_s,raw_bytes |
| `results-smoke.csv` | ✅ | gate check（problem-01, k1）の集計 |
| `wire-capture/` の抽出物 | ✅ | 各 harness の system prompt 全文・tool 定義（`full/<harness>/` に生テキスト、`*.instructions.txt`/`*.tools.json`/`summary.json`/`PROMPT_TOOL_SUMMARY.md` に集計） |
| `cache-verify/` | ✅ | llama.cpp の prefix-cache on/off 直接検証（ollama bench とは別実験） |
| `logs/` | ✅ | pod 上の実行ログ（smoke / full / wire-capture のゲート結果） |
| `figures/` | ✅ | 記事用グラフ（`scripts/gen_figures.py` の出力先） |
| `raw/` | ⛔ ignore | 各 run の生 JSON（`<problem>__<harness>-<mode>-k<N>.raw.json`）と stderr。再実行で生成 |
| `wire-capture/raw/` | ⛔ ignore | 各 harness が送った生 HTTP body（上の抽出物の元データ）。再実行で生成 |

## 主要結果

| harness | 成功率 | input tok | output tok | turns |
|---|---:|---:|---:|---:|
| Claude Code | 93.3% | 370,314 | 2,495 | 18.0 |
| Codex CLI | 100% | 75,227 | 1,277 | 13.0 |
| opencode | 93.3% | 91,702 | 1,261 | 10.0 |
| Pi | 86.7% | 34,909 | 1,473 | 11.0 |
| qwen-code | 100% | 190,233 | 1,730 | 10.0 |

> input/output tok は **共通成功タスクの中央値**（失敗 run は早期終了で token が少なく見えるため除外）。
> `results-full.csv` の全 75 run 単純平均とは一致しない。生値は同 CSV を参照。

差はほぼ input 側に出る。
