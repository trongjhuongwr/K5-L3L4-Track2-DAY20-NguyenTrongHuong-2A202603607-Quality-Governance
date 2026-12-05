import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import duckdb
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.harness import ci_matrix
from lib.io import read_jsonl, read_yaml, write_json
from lib.paths import CONTRACTS, FIXTURES, RESULTS, ROOT, SCHEMAS


def _dcc_cmd():
    binary = shutil.which("datacontract")
    if binary:
        return [binary]
    uv_bin = shutil.which("uv")
    if uv_bin:
        return [uv_bin, "tool", "run", "--python", "3.12",
                "--from", "datacontract-cli[duckdb]==1.2.12", "datacontract"]
    raise RuntimeError("Không tìm thấy datacontract hoặc uv để chạy S2")


def _with_duckdb_server(contract_path: Path, db_path: Path, target_path: Path) -> Path:
    doc = read_yaml(contract_path)
    doc["servers"] = [{"server": "lab", "type": "duckdb", "database": str(db_path)}]
    target_path.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return target_path


def _seed_duckdb(db_path: Path, rows_path: Path) -> None:
    rows = read_jsonl(rows_path)
    con = duckdb.connect(":memory:")
    try:
        con.execute(f"ATTACH '{db_path.as_posix()}' AS dcc (STORAGE_VERSION 'v1.4.0')")
        con.execute(
            "CREATE TABLE dcc.orders "
            "(order_id VARCHAR, customer_id VARCHAR, order_status VARCHAR, amount_vnd BIGINT, currency VARCHAR)"
        )
        for row in rows:
            status_val = row.get("order_status") if "order_status" in row else row.get("status")
            con.execute(
                "INSERT INTO dcc.orders VALUES (?, ?, ?, ?, ?)",
                [row.get("order_id"), row.get("customer_id"), status_val,
                 row.get("amount_vnd"), row.get("currency")],
            )
    finally:
        con.close()


def run(out):
    """Nhận thư mục đích cho JUnit và JSON parity.
    Trả danh sách kết quả DCC và core theo ca, đồng thời ghi out/dcc_parity.json dạng
    {"cases": [{"case", "core", "breaking_exit", "ci_exit", ...}], "explanation": "..."}.
    Báo lỗi rõ nếu thiếu CLI. Ghi kết quả CLI kể cả khi phát hiện breaking.
    Ghi 3 ca đối chiếu cho 1 minor và 2 major.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch4 s38–s44.
    """
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    cmd_base = _dcc_cmd()
    core_outcomes = ci_matrix(out / "core_ci")
    fixture = FIXTURES / "cp3"
    case_specs = [
        ("minor_rename", "minor_rename.odcs.yaml"),
        ("major_unapproved", "major.odcs.yaml"),
        ("major_approved", "major.odcs.yaml"),
    ]
    cases = []
    with TemporaryDirectory(prefix="dcc-") as tmp:
        scratch = Path(tmp)
        db_path = scratch / "orders.duckdb"
        _seed_duckdb(db_path, fixture / "orders_v2.jsonl")
        base_contract = _with_duckdb_server(
            CONTRACTS / "orders.odcs.yaml", db_path, scratch / "base.odcs.yaml"
        )
        for case_name, candidate_file in case_specs:
            cand_contract = _with_duckdb_server(
                fixture / candidate_file, db_path, scratch / f"{case_name}.odcs.yaml"
            )
            breaking_proc = subprocess.run(
                [*cmd_base, "breaking", str(base_contract), str(cand_contract)],
                cwd=ROOT, capture_output=True, text=True,
            )
            junit_path = out / f"dcc_{case_name}.xml"
            ci_proc = subprocess.run(
                [*cmd_base, "ci", str(cand_contract), "--server", "lab",
                 "--output-format", "junit", "--output", str(junit_path)],
                cwd=ROOT, capture_output=True, text=True,
            )
            core_res = core_outcomes[case_name]
            cases.append({
                "case": case_name,
                "core": core_res.decision,
                "core_reason": core_res.reason,
                "breaking_exit": breaking_proc.returncode,
                "ci_exit": ci_proc.returncode,
                "junit_file": junit_path.name,
            })
    payload = {
        "cases": cases,
        "explanation": (
            "datacontract-cli kiểm tra tương thích cấu trúc schema và test server DuckDB "
            "nhưng không kiểm tra registry phê duyệt consumer (approvals.json) hay digest SHA-256 "
            "như cổng core contract_gate."
        ),
    }
    write_json(out / "dcc_parity.json", payload)
    return cases


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Chạy so chéo datacontract-cli")
    parser.add_argument("--out", type=Path, default=RESULTS / "stretch")
    run(parser.parse_args().out)
