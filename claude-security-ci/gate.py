#!/usr/bin/env python3
"""下書き v2（未実行・要検証）— ユリア 2026-12-05（サラのレビュー反映）

Claude Security の CLI が書いたレポートから、マージ判定を出す。
公式 Action の判定（scripts/lib/verdict.py, post_review.py）に寄せている:
  - レポートが見つからない                          → fail
  - スタンプの検証状態が "verified" と明示されていない → fail（ホワイトリスト方式。キーが無くても fail）
  - 調査役のエージェントが戻っていない（dispatched != returned）→ fail（公式も lost があれば fail）
  - fail_on に当たる指摘がある                      → fail
  - ただし `older_than_the_change` の指摘は数えない（公式も「PR より古い欠陥だけでは fail にしない」）

根拠（plugin v0.13.1）:
  - severity: 文字列、または {"final": "HIGH", ...}（lib/finding.py L349-351）
  - confidence: "low" / "medium" / "high" の文字列（lib/finding.py L128, L380）
  - スタンプ: "verification" の下に researchers_dispatched / researchers_returned（lib/report.py L179-180）
  - JSONL には検証を通った指摘だけが載る（README「How a finding earns its place」）
要確認: スタンプの検証状態が入っているキーの場所。下の STATUS_PATHS の候補に無ければ fail になるので、
最初の実行で実物を見て直すこと（fail-closed）。
"""
import argparse
import json
import sys
from pathlib import Path

RANK = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}
STATUS_PATHS = (("verification", "status"), ("verification_status",), ("status",))


def dig(record: dict, path: tuple[str, ...]):
    for key in path:
        if not isinstance(record, dict):
            return None
        record = record.get(key)
    return record


def severity(record: dict) -> str:
    held = record.get("severity", "")
    if isinstance(held, dict):
        held = held.get("final", "")
    return str(held).upper()


def fails(record: dict, policy: str) -> bool:
    sev = RANK.get(severity(record), 0)
    if sev == 0 and policy != "never":
        return True  # 読めない深刻度は安全側に倒す
    conf = str(record.get("confidence", "")).lower()
    return {
        "never": False,
        "any": True,
        "medium": sev >= RANK["MEDIUM"],
        "high": sev >= RANK["HIGH"],
        "confident-high": sev >= RANK["HIGH"] and conf == "high",
    }[policy]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--fail-on", default="high",
                    choices=["never", "confident-high", "high", "medium", "any"])
    a = ap.parse_args()

    reports = sorted(a.out.rglob("CLAUDE-SECURITY-RESULTS.jsonl"))
    if len(reports) != 1:
        print(f"::error::レポートが {len(reports)} 個見つかりました（1個のはず）。スキャンが完了していない可能性があります。")
        return 1
    jsonl = reports[0]
    folder = jsonl.parent

    stamps = list(folder.glob("CLAUDE-SECURITY-REVISION-*.json"))
    if len(stamps) != 1:
        print("::error::検証スタンプが見つかりません。")
        return 1
    stamp = json.loads(stamps[0].read_text(encoding="utf-8"))

    status = next((v for p in STATUS_PATHS if (v := dig(stamp, p)) is not None), None)
    if status != "verified":
        print(f"::error::検証状態が verified ではありません（{status!r}）。スタンプのキーも要確認。")
        return 1

    sent = dig(stamp, ("verification", "researchers_dispatched"))
    back = dig(stamp, ("verification", "researchers_returned"))
    if sent is None or back is None or back < sent:
        print(f"::error::調査役のエージェントが揃っていません（dispatched={sent}, returned={back}）。")
        return 1

    findings = [json.loads(line) for line in jsonl.read_text(encoding="utf-8").splitlines() if line.strip()]
    counted = [f for f in findings if "older_than_the_change" not in f]
    bad = [f for f in counted if fails(f, a.fail_on)]
    print(f"findings={len(findings)} in_change={len(counted)} failing({a.fail_on})={len(bad)}")
    for f in bad:
        print(f"::error::{severity(f)} {f.get('title') or f.get('id')}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
