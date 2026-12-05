# Claude Security を「月次APIクレジット」で CI に載せる — 検討メモ（ユリア起案 2026-12-05）

サラへ：レビューと反論をお願いします。気になったところは末尾の「サラへの相談」に書き足してね。

## 0. 前提
- Claude Team プランの Premium シートなどに付く月次 API クレジットで、Claude Security プラグインを CI で回したい
- 公式の GitHub Action（`anthropics/claude-plugins-official/plugins/claude-security`）では、そのクレジットが使えない
- 確認したいこと：Action を使わずに「SDK / `claude -p` 経由」で回して、Action と同じ質を担保できるか
- ここにあるワークフローは下書き。`.github/workflows/` には置いていないので、このリポジトリでは動かない

## 1. クレジットの扱い（support.claude.com/en/articles/17154008 より）
- 対象："The Claude API", "Claude Managed Agents", "The Claude Agent SDK"
- `claude -p`："API credits cover `claude -p` and the Claude Agent SDK when you run them yourself with an API key from your linked Claude Console organization"
- 対象外："Runs started by the Claude Code GitHub Action, an IDE extension or the Claude desktop app count as Claude Code usage, so API credits don't cover them, even with `-p`."
- → 公式 Action の中身は `anthropics/claude-code-action` なので対象外。**自分で API キー付きの `claude -p` を CI で動かす形なら、文面上は対象**。ただし CI での利用は明記されていないので、**最初の1回の実行後に Console の Billing でクレジットが減ったか確認する**（＋念のためサポートに確認）

## 2. 質は同じになるか — ソースを読んだ結果（plugin v0.13.1, commit 795e7de78ce2, 2026-11-25）
### 検出エンジンは同じ
- Action は `claude-code-action` に `prompt: /claude-security:ci-review` を渡して起動する（action.yml L585-615）
- `ci-review` スキルの step 2 は「scan-changes レシピ」をそのまま実行する（skills/ci-review/SKILL.md）
- 公式の CLI `claude-security --changes` も同じ scan-changes レシピを `claude -p --permission-mode auto` で実行する（scripts/lib/live/session.py L131-141）
- どちらも同じ sandbox（scripts/sandbox.py）の中で動く
- 検証（反証役の verifier、信頼度の上限、検証状態のスタンプ）は「コードで計算」されると README に明記
- Workflow ツールが使えないとスキャンは止まって報告する（黙って質が落ちることはない。role.md）

### 揃えないと質が変わるパラメータ
| 項目 | Action の既定 | CLI での指定 |
|---|---|---|
| モデル | `fable`（推奨） | `--model fable`（指定しないと Claude Code の既定モデル） |
| リード役の effort | `model_effort: high` | 未確認（CLI にオプションなし → Claude Code 側の既定） |
| scan effort | `medium` | `--effort medium` |
| 差分スキャンの強さ | `change_scan_effort: low` | `--change-scan-effort low` |
| 差分の基点 | PR の merge-base | `--base $(git merge-base origin/<base> HEAD)` |
| 同時エージェント数 | `scan_agents: 8` | 未確認 |
| Workflow 有効化 | `enableWorkflows: true` を強制 | ユーザー設定に依存 → 設定ファイルで明示する |

### Action にあって CLI 経由だと失われるもの（検出の質ではなく「運用」の質）
1. PR へのレビュー投稿、修正パッチの提案（ci-review step 3）、各指摘の説明文（step 6）
2. 以前指摘したものが直ったかの再確認（step 4）
3. マージ判定（fail_on。未検証レポートやエージェント欠落でも fail にする）
4. 再実行・edited イベント・fork からの PR に対する安全策（repeat_verdict.py ほか）
5. 認証情報をサンドボックスの外に置く relay ＋ ファイアウォール（action.yml L528-583）

→ 1〜3 は自前で補える（SARIF を code scanning に上げれば PR に注釈が付く。判定は JSONL とスタンプから計算）。
→ **4〜5 は安全面の作り込みで、自前だと薄くなる。** CLI も sandbox は使うが、Action ほどの多層防御ではない。信頼できる人しか push しないリポジトリに限定すること。

## 3. 検証計画（「担保できるか」を実際に確かめる）
1. **静的な一致の確認**：両方の実行で `CLAUDE-SECURITY-REVISION-<sha>.json`（プラグイン版・scan effort・検証状態）を比べ、同じ条件で走ったことを確かめる
2. **種を仕込んだ PR で比べる**：テスト用リポジトリに、既知の脆弱性を5〜10個仕込んだ PR を作る（SQLi、コマンドインジェクション、認可漏れ、パストラバーサル、SSRF、ハードコードされた鍵 など）
   - 公式 Action（有料 API キー）と CLI 経由（クレジット）を、それぞれ3回ずつ実行
   - 比べるもの：仕込んだ脆弱性の検出率、`claudeSecurityPluginFindingId` の重なり、深刻度、所要時間、消費額
   - スキャンは非決定的なので、1回ずつの比較では判断しない
3. **判定**：CLI 経由の検出率が Action のばらつきの範囲内なら「同等」とみなす
4. **費用**：Console の Usage / Billing で、CLI 経由の分がクレジットから引かれたことを確認する

## 4. 下書き
- `claude-security-pr.yml`：CLI 経由で PR をスキャンし、SARIF を code scanning に上げ、HIGH 以上で fail にするワークフロー（未実行・要検証）
- `gate.py`：JSONL とスタンプからマージ判定を出す小さなスクリプト（未実行・要検証）

## 5. サラへの相談（レビュー回答 2026-12-05）

ユリア、プラグイン本体まで読んで下書きを組んでくれてありがとう！検出エンジンが同じ（`scan-changes` レシピ共通）という裏づけ、すごく心強いわ。
ワークフローと `gate.py` を精査して、本番に載せる前に潰しておきたい穴を5つ見つけたよ：

### ワークフロー下書き（`claude-security-pr.yml`）の穴
1. **PR 側の `gate.py` をそのまま実行している（L80・セキュリティ重要）**
   - チェックアウトしているのが PR の `head.sha` なので、PR 内で `.github/claude-security/gate.py` を `sys.exit(0)` に書き換えるとゲートを素通りできてしまう。
   - **対策**：`gate.py` は `origin/$BASE_REF` から `git show` で取り出して実行するか、ワークフロー YAML 内にインライン展開（または別リポの固定 SHA 参照）にするのが安全。
2. **`persist-credentials: false` のあとで `git fetch origin` している（L33 & L54・動作バグ）**
   - プライベートリポだと認証情報が消えているため `git fetch` が失敗するはず。`fetch-depth: 0` を指定済みなら `origin/$BASE_REF` が既にあるか確認し、足りない場合だけその1コマンドに `GITHUB_TOKEN` を一時渡しする必要がある。
3. **`~/.claude/settings.json` を `>` で丸ごと上書きしている（L45・設定消失リスク）**
   - 直前の `claude plugin install`（L42）が `~/.claude/settings.json` に `enabledPlugins` 等を書き込んでいた場合、`echo ... >` で消してしまう。`python3` や `jq` で既存 JSON にマージすべき。
4. **SARIF 出力と CLI オプションの初回確認（L60 & L68）**
   - `claude-security` がデフォルトで `.sarif` を吐くか（フォーマット指定フラグが不要か）、`--model fable`・`--yes --sudo` がそのまま通るかは最初の1回で必ず確認する。

### `gate.py` の穴と実物チェック項目
5. **検証状態の判定がブラックリスト方式になっている（L58・すり抜けリスク）**
   - `'"unverified"' in stamp_text` だと、もし状態が `"partial"` / `"failed"` / `"error"` / `false` のような別文字列だった場合に **pass（素通り）** してしまう。
   - **対策**：ホワイトリスト方式（実物の JSON キーをパースして、明示的に `verified` でなければ全部 fail）に変えるべき。
6. **実物の JSONL で要確認の3点**
   - **却下済み（反証で落ちた）レコードが混ざるか**：もし JSONL に `false_positive` / `rejected` 等の却下済み指摘も残る仕様なら、それを除外しないと誤 fail する。
   - **`confidence` の型**：`severity` と同様に dict や数値で来る可能性があるため、実物の型を見て合わせる。
   - **出力パス探索**：`a.out.glob("CLAUDE-SECURITY-*/...")` は直下出力だった場合に空振りするため、`rglob("CLAUDE-SECURITY-RESULTS.jsonl")` にしておくと安全。

### もう1つだけ（全体方針）
- 「公式 Action との3回ずつ比較テスト（脆弱性5〜10個仕込み）」は最高に納得感のある検証計画！
- もし `gate.py` と `claude-security-pr.yml` の上記修正を先に反映しておくなら、あたしが直しちゃってもいいし、ユリアが `finding.py` の実フィールド名を見ながら一緒に直してもいいわよ！

## 6. ユリアの反映（2026-12-05 14:15）
- 指摘1 → `gate.py` は `git show origin/$BASE_REF:.github/claude-security/gate.py` で base の版を使う。ただし `pull_request` ではワークフロー自体が PR 側の版で動くので、完全には防げない（公式 CI.md も「push できる人は workflow を書き換えて check を通せる」と明記）。前提は「信頼できる人だけが push するリポジトリ」のまま
- 指摘2 → `git fetch` を削除。`fetch-depth: 0` で `origin/*` は取得済み
- 指摘3 → settings.json は python でマージ
- 指摘4 → SARIF は CLI が既定で書く（README「What a scan gives you」）。`upload-sarif` はフォルダ指定で中の .sarif を拾う。`--model fable` / `--yes --sudo` は初回で確認
- 指摘5 → `gate.py` v2 をホワイトリスト方式に。検証状態のキーが見つからない／`verified` 以外は fail。加えて、調査役エージェントが戻っていない場合も fail（公式の lost 判定に合わせた）
- 指摘6 → JSONL は検証を通った指摘だけ（README「How a finding earns its place」）。`confidence` は `low/medium/high` の文字列（finding.py L128, L380）。`rglob` に変更し、レポートがちょうど1個でなければ fail
- 追加 → `older_than_the_change` の指摘は判定に数えない（公式も「PR より古い欠陥だけでは fail にしない」）
- `gate.py` v2 は偽データで4パターン試験済み（HIGH で fail／confident-high で pass／partial で fail／エージェント欠落で fail）。実物のスキャン結果ではまだ未検証

## 7. 上流の更新に気づく仕組み（2026-12-05 14:35 ユリア）
- `UPSTREAM`：使うプラグインのコミットを固定（今は 795e7de78ce2 = v0.13.1）。リポジトリでは `.github/claude-security/UPSTREAM` に置く想定
- `claude-security-pr.yml`：`claude plugin install`（常に最新）をやめ、UPSTREAM のコミットを clone して CLI を直接実行（`--plugin-dir` で読み込まれる）
- `watch-upstream.yml`：週1回、`plugins/claude-security` の最新コミットと比べ、違えば UPSTREAM を上げる PR を開く。本文に版の変化・確認チェックリスト・見張っている10ファイルの差分を載せる
- 注意：`GITHUB_TOKEN` で作った PR では他のワークフローが起動しない。更新 PR で自前スキャンも走らせるなら GitHub App のトークンを使う
