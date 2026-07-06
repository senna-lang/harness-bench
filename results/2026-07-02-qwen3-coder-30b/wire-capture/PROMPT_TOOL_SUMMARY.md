# 5harness system prompt / tool定義 中身まとめ

wire captureで実際にモデルへ送られた生リクエストボディ(problem-01、初回ターン)から抽出。生データは同ディレクトリの`*.instructions.txt`・`*.tools.json`・`summary.json`、生バイトは`raw/`。抽出手順は`../../../scripts/extract_final.py`。

⚠️ **2026-07-02訂正**: opencodeは当初、本体エージェントではなく「ファイル検索専用サブエージェント」のprompt(1,476文字・tool5個)を誤って本体として集計していた。正しい本体prompt(`opencode.000003`接続、"You are opencode, an interactive CLI tool...")は9,835文字・tool10個。サブエージェント版は`opencode.subagent.instructions.txt`に別途保存。SETUP.mdの比較表も訂正済み。

## claude (Anthropic `/v1/messages`, system 12,260文字 + tool定義 70,918文字, tool 25個)

**ペルソナ**: 「Claude Agent SDK上のClaude agent」「ソフトウェアエンジニアリングを助けるinteractive agent」。CTF/セキュリティ調査は許可、破壊的技術は拒否という安全指針から始まる。

**特徴的な構成要素**:
- Harness動作規則(system-reminder・permission mode・parallel tool call等)
- **永続ファイルメモリ機構**(`user/feedback/project/reference`の4分類、`MEMORY.md`インデックス方式)の使い方を丸ごと説明——他harnessには無い長大なセクション
- 環境情報(cwd, git status, model ID, プラットフォーム)
- Agent種別一覧(`Explore`/`general-purpose`/`Plan`等)
- **13個のデフォルトskillカタログ**(`deep-research`/`update-config`/`keybindings-help`/`verify`/`code-review`/`simplify`/`fewer-permission-prompts`/`loop`/`claude-api`/`run`/`init`/`review`/`security-review`)——`CLAUDE_CONFIG_DIR`を空にしても消えない。npmパッケージのバイナリ本体(`claude.exe`/linux-x64)に文字列として焼き込まれていることを`grep -rl`で確認済み

**tool(25個)**: `Bash/Read/Write/Edit/NotebookEdit`(基本操作)、`Agent/Skill`(委任)、`WebFetch/WebSearch`、`TaskCreate/TaskGet/TaskList/TaskOutput/TaskStop/TaskUpdate`(タスク管理)、`CronCreate/CronDelete/CronList/ScheduleWakeup`(スケジューリング)、`SendMessage/Workflow`(マルチエージェント編成)、`DesignSync/EnterWorktree/ExitWorktree/ReportFindings`(その他)。単純なバグ修正タスクには過剰な、長期エージェント運用機能が標準搭載。

## qwen(-code) (OpenAI `/v1/chat/completions`, system 39,378文字 + tool定義 37,232文字, tool 15個)

**ペルソナ**: 「対話型CLIエージェント」。章立ては`Core Mandates`/`Task Management`/`Primary Workflows`/`Operational Guidelines`/`Security and Safety Rules`/`Git Repository`/`Examples`。

**特徴**: **5harness中system promptが単体最大**。後半に丸々「auto memory」セクション(`Types of memory`/`What NOT to save`/`How to save memories`/`Memory and other forms of persistence`)を持ち、見出し構成・文言がclaudeのメモリ機構説明とほぼ一致——模倣の可能性が高い。「Examples」セクションで会話例を複数提示するのも冗長さの一因。

**tool(15個)**: `read_file/write_file/edit/list_directory/grep_search/glob/run_shell_command`(基本)、`todo_write`(タスク管理)、`web_fetch`、`skill/tool_search`、`agent/send_message/task_stop/monitor`(委任・マルチエージェント寄り)。claudeほどではないがスケジューリング系以外は似た方向性の拡張を持つ。

## opencode (OpenAI `/v1/chat/completions`, system 9,835文字 + tool定義 20,050文字, tool 10個)

**ペルソナ**: 「opencode, an interactive CLI tool」。`Tone and style`/`Proactiveness`/`Following conventions`/`Code style`/`Doing tasks`/`Tool usage policy`——**章立てがclaudeとほぼ同型**(「4行以内で答えよ」「絵文字禁止」等、文言レベルでclaude系system promptの影響が見える箇所も)。

**tool(10個)**: `bash/read/write/edit/glob/grep`(基本)、`webfetch`、`skill/task`(委任)、`todowrite`(タスク管理)。skillは1つだけ登録(`customize-opencode`——opencode自身の設定変更用)。

**特筆点**: 本編とは別に**専用サブエージェント**を持つ設計——「file search specialist」というペルソナで`bash/glob/grep/read/webfetch`の5toolだけを与えた軽量な子callを別途発行する(system prompt 1,476文字)。さらに「タイトル生成」用のtool無し補助call(~2KB)も毎回打つ。§4のトークン集計にこれらが混ざっていた可能性は要注意点。

## codex (OpenAI `/v1/responses`, "system"文字数=0(`role:developer`扱い) 実質6,402文字 + tool定義 8,144文字, tool 10個)

**ペルソナ的記述は無し**——`system`/`messages`ではなく`role:"developer"`のinput itemとして2ブロックのみ:
1. `<permissions instructions>`: sandbox_mode/approval policyの説明のみ(2〜3行、非常に簡潔)
2. `<skills_instructions>`: **5個のskillカタログ**(`imagegen`/`openai-docs`/`plugin-creator`/`skill-creator`/`skill-installer`)——Codex/OpenAI自身の運用ツール群で、claudeの13skillと同種の「バイナリ焼き込みオーバーヘッド」

**tool(10個)**: `exec_command/write_stdin`(シェル実行系、対話的)、`update_plan`、`request_user_input`、`view_image`、`multi_agent_v1`(マルチエージェント)、`get_goal/create_goal/update_goal`(ゴール管理)。ファイル編集専用tool(`read`/`edit`/`write`相当)が見当たらず——`exec_command`(シェル経由)で代替している可能性が高く、他4harnessと設計思想が異なる。

## pi (OpenAI `/v1/chat/completions`, system 2,418文字 + tool定義 2,680文字, tool 4個)

**ペルソナ**: 「piの中で動くexpert coding assistant」。tool一覧を明示列挙した後、使い方の具体的ガイドライン(`edit`の`oldText`は正確一致必須、複数編集は1callにまとめよ等)のみで完結。pi自身のドキュメント参照先の案内はあるが、余計なメタ情報(agent一覧・memory機構・skillカタログ)は一切無い。

**tool(4個)**: `read/bash/edit/write`のみ。5harness中最小・最も「素の基本操作」に絞った設計。

---

## 全体像

pi(最小限) → codex(sandbox説明+小さめskillカタログ) → opencode/qwen(claude風の詳細な章立て+マルチエージェント/タスク管理寄りのtool、おそらくclaudeのprompt構造を参考にしている) → claude(memory機構・13skill・スケジューリング/マルチエージェントtoolをフル装備)、という段階的な重さの序列。

opencode・qwenの2つがそれぞれ「claudeのsystem prompt構造の模倣」に見える構成(章立て・文言・memory機構の相似)を持っているのが、今回の中身比較で一番目を引く発見。単なる「claudeが重い」ではなく、「claude的な設計思想がハーネス業界に広く伝播している」ことを示唆する。
