"""S13: xuất kết quả chất lượng thành metric Prometheus (Track 5 / Module 6: Prometheus + Grafana).

Job batch không sống đủ lâu để Prometheus scrape, nên mẫu chuẩn là đẩy lên Pushgateway
rồi Prometheus scrape Pushgateway với honor_labels: true. Bài này viết định dạng text exposition
bằng tay để hiểu nó; khi làm thật có thể dùng prometheus-client (CollectorRegistry + push_to_gateway).
"""

from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

from lib.clock import parse_utc

ACTION_LEVEL = {"PASS": 0, "WARN": 1, "QUARANTINE": 2, "HOLD": 3}


def _escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _format_labels(labels: dict[str, str]) -> str:
    parts = [f'{key}="{_escape_label(str(labels[key]))}"' for key in sorted(labels)]
    return "{" + ",".join(parts) + "}"


def render_metrics(rules: list, batch_action: str, finished_at: str) -> str:
    """Nhận kết quả luật [{"rule_id", "dimension", "pass_rate" (0–100 hoặc None), "eligible_count"}],
    hành động của batch (PASS/WARN/QUARANTINE/HOLD) và mốc kết thúc UTC "...Z".
    Trả văn bản text exposition 0.0.4, mỗi họ metric có dòng # HELP và # TYPE gauge:
    - n20_quality_rule_pass_ratio{dimension,rule_id}: pass_rate / 100, làm tròn 4 chữ số.
      Luật có pass_rate None (không có hàng đủ điều kiện) thì bỏ qua, không phát NaN.
    - n20_quality_rule_eligible_rows{dimension,rule_id}: eligible_count (mọi luật).
    - n20_quality_batch_action_level: theo ACTION_LEVEL.
    - n20_quality_last_success_timestamp_seconds: epoch giây của finished_at, chỉ khi batch PASS hoặc WARN.
    Nhãn sắp theo tên; giá trị nhãn thoát \\ thành \\\\, " thành \\" và xuống dòng thành \\n.
    Mẫu trong cùng họ sắp theo rule_id. Văn bản kết thúc bằng một ký tự xuống dòng.
    """
    if batch_action not in ACTION_LEVEL:
        raise ValueError(f"batch_action không hợp lệ: {batch_action}")
    finished_dt = parse_utc(finished_at)
    sorted_rules = sorted(rules, key=lambda item: item["rule_id"])

    lines: list[str] = []
    pass_ratio_rules = [rule for rule in sorted_rules if rule.get("pass_rate") is not None]
    if pass_ratio_rules:
        lines.append("# HELP n20_quality_rule_pass_ratio Pass ratio per quality rule.")
        lines.append("# TYPE n20_quality_rule_pass_ratio gauge")
        for rule in pass_ratio_rules:
            labels = _format_labels({"dimension": rule["dimension"], "rule_id": rule["rule_id"]})
            ratio = round(rule["pass_rate"] / 100.0, 4)
            lines.append(f"n20_quality_rule_pass_ratio{labels} {ratio}")

    lines.append("# HELP n20_quality_rule_eligible_rows Eligible row count per quality rule.")
    lines.append("# TYPE n20_quality_rule_eligible_rows gauge")
    for rule in sorted_rules:
        labels = _format_labels({"dimension": rule["dimension"], "rule_id": rule["rule_id"]})
        lines.append(f"n20_quality_rule_eligible_rows{labels} {rule['eligible_count']}")

    lines.append("# HELP n20_quality_batch_action_level Batch action level (0=PASS,1=WARN,2=QUARANTINE,3=HOLD).")
    lines.append("# TYPE n20_quality_batch_action_level gauge")
    lines.append(f"n20_quality_batch_action_level {ACTION_LEVEL[batch_action]}")

    if batch_action in ("PASS", "WARN"):
        ts = finished_dt.timestamp()
        ts_str = str(int(ts)) if ts.is_integer() else str(ts)
        lines.append("# HELP n20_quality_last_success_timestamp_seconds Unix timestamp of last successful batch.")
        lines.append("# TYPE n20_quality_last_success_timestamp_seconds gauge")
        lines.append(f"n20_quality_last_success_timestamp_seconds {ts_str}")

    return "\n".join(lines) + "\n"


def push_metrics(text: str, gateway_url: str, job: str = "n20_quality") -> int:
    """Tùy chọn, cần Pushgateway (compose profile obs). Gửi PUT {gateway_url}/metrics/job/{job}
    với Content-Type "text/plain; version=0.0.4". Trả mã HTTP. Chỉ chạy với địa chỉ 127.0.0.1.
    """
    parsed = urlsplit(gateway_url)
    if parsed.scheme not in {"http", "https"} or parsed.hostname != "127.0.0.1":
        raise ValueError("Chỉ cho phép đẩy metric lên 127.0.0.1")
    target = f"{gateway_url.rstrip('/')}/metrics/job/{quote(job)}"
    req = Request(
        target,
        data=text.encode("utf-8"),
        headers={"Content-Type": "text/plain; version=0.0.4"},
        method="PUT",
    )
    with urlopen(req, timeout=15) as resp:
        return resp.status
