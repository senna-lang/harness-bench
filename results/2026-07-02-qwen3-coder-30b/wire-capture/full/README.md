# 生テキスト版 system prompt / tool定義（harnessごと）

`../*.instructions.txt` / `../*.tools.json`（文字数集計用の要約）を補完し、記事に生テキストを引用するための素材。
`../raw/*.req.raw`（wire captureの生HTTPリクエスト）から `../../../../scripts/extract_raw_content.py` で再抽出したもの。元データの `../raw/` は冗長なため gitignore 済み（`scripts/wire-capture.sh` の再実行で生成）。この抽出物側が git 管理対象。

harnessディレクトリごとに3ファイル:

- `system-prompt.txt` — 初回ターンでモデルに送られたsystem/instructions全文（無加工）
- `tools.full.json` — 全tool定義（`name` / `description` / `parameters` JSON schema）を無加工で配列化したもの
- `tools.full.txt` — 上記をtoolごとに見出し区切りしたプレーンテキスト版（記事への貼り付け用）

| harness | system-prompt.txt | tools数 |
|---|---:|---:|
| claude | 12,260字 | 25 |
| qwen | 39,378字 | 15 |
| opencode | 9,835字 | 10 |
| codex | 6,402字 | 10 |
| pi | 2,418字 | 4 |

注意点:
- opencodeは本体エージェント（"You are opencode, an interactive CLI tool..."）と、ファイル検索専用サブエージェント（1,476字・tool5個）の2種類のリクエストが同じ初回ターン内に混在する。ここでは本体側（tool数最大の方）を採用している。詳細は`../PROMPT_TOOL_SUMMARY.md`の訂正メモを参照。
- codexの`multi_agent_v1`は`type:"namespace"`で、`close_agent`等のサブtoolをネストして持つ。`web_search`は組み込みtool（`type:"web_search"`）でdescription/parametersを持たないため、`tools.full.json`ではraw構造をそのまま`parameters`に格納している。
