import argparse
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.contracts import load_contract
from lib.io import canonical, read_jsonl, write_json, write_text
from lib.llm import draft
from lib.paths import CONTRACTS, DATA, RESULTS
from stretch.draft_review import review


def _strip_fence(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if lines[-1].strip().startswith("```"):
            lines = lines[1:-1]
        else:
            lines = lines[1:]
        return "\n".join(lines).strip()
    return stripped


def run(out):
    """Nhận thư mục results cần ghi bản nháp, đối chiếu và usage.
    Trả danh sách vấn đề từ bản nháp so với hợp đồng chuẩn.
    Xử lý YAML sai hoặc YAML bọc trong code fence. Mặc định mock.
    Mẫu tối đa 50 lần nhận cho bản nháp mock có 4 sai lệch.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và B-M1 s97.
    """
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    raw = read_jsonl(DATA / "integration/order_events.jsonl")[:50]
    field_types: dict[str, set[str]] = {}
    statuses: set[str] = set()
    for row in raw:
        after = row.get("after") if isinstance(row, dict) else None
        if not isinstance(after, dict):
            continue
        for key in ("order_id", "customer_id", "status", "amount_vnd", "currency"):
            if key in after and after[key] is not None:
                field_types.setdefault(key, set()).add(type(after[key]).__name__)
        if isinstance(after.get("status"), str):
            statuses.add(after["status"])

    summary = {
        "sample_count": len(raw),
        "fields": {k: sorted(v) for k, v in sorted(field_types.items())},
        "observed_statuses": sorted(statuses),
    }
    messages = [
        {
            "role": "system",
            "content": "Draft an ODCS v3.2.0 YAML DataContract for table orders. Return YAML only.",
        },
        {
            "role": "user",
            "content": f"Observed schema summary (no raw PII): {canonical(summary)}",
        },
    ]
    reply = draft(messages, out)
    write_text(out / "draft_contract.yaml", reply)

    orders = load_contract(CONTRACTS / "orders.odcs.yaml")
    customers = load_contract(CONTRACTS / "customers.odcs.yaml")
    try:
        doc = yaml.safe_load(_strip_fence(reply))
    except yaml.YAMLError:
        doc = None

    if (
        not isinstance(doc, dict)
        or not isinstance(doc.get("schema"), list)
        or not doc["schema"]
        or not isinstance(doc["schema"][0], dict)
        or not isinstance(doc["schema"][0].get("properties"), list)
    ):
        issues = ["INVALID_DRAFT"]
    else:
        issues = review(doc, orders, customers)

    write_json(out / "draft_review.json", {"issues": issues})
    return issues


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="So bản nháp ODCS với hợp đồng chuẩn")
    parser.add_argument("--out", type=Path, default=RESULTS)
    print("\n".join(run(parser.parse_args().out)))
