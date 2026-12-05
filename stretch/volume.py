from fractions import Fraction
import math
from datetime import datetime


def _is_finite_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def volume_check(baseline: int, observed: int, minimum: float = 0.75) -> dict:
    """Nhận số hàng nền, số quan sát cùng cửa sổ và ngưỡng tối thiểu.
    Trả {"volume_ratio": float hoặc None, "action": "WARN" hoặc "PASS"}.
    Mẫu số 0 cho tỷ lệ None. Báo lỗi với số hàng âm hoặc ngưỡng ngoài đoạn từ 0 đến 1.
    260/1.000 = 0,26, thấp hơn 0,75 nên WARN.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58.
    """
    if (
        not _is_finite_number(baseline)
        or not _is_finite_number(observed)
        or not _is_finite_number(minimum)
        or baseline < 0
        or observed < 0
        or not (0 <= minimum <= 1)
    ):
        raise ValueError("Tham số volume_check không hợp lệ")
    if baseline == 0:
        return {"volume_ratio": None, "action": "PASS"}
    ratio = observed / baseline
    return {
        "volume_ratio": ratio,
        "action": "PASS" if ratio >= minimum else "WARN",
    }


def freshness_check(checked_at: str, latest_published_at: str, max_minutes: float = 15) -> dict:
    """Nhận thời điểm kiểm và mốc công bố mới nhất dạng ISO-8601 có múi giờ (chấp nhận hậu tố Z).
    Trả {"age_minutes": float, "action": "WARN" hoặc "PASS"}.
    WARN khi tuổi dữ liệu lớn hơn ngưỡng; đúng bằng ngưỡng vẫn PASS.
    Báo lỗi khi thiếu múi giờ, khi mốc công bố nằm sau thời điểm kiểm, hoặc ngưỡng không dương hay không hữu hạn.
    Kiểm 08:20, mốc mới nhất 08:01 cho 19 phút, lớn hơn 15 nên WARN.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58.
    """
    if not _is_finite_number(max_minutes) or max_minutes <= 0:
        raise ValueError("max_minutes phải dương và hữu hạn")
    checked = datetime.fromisoformat(checked_at)
    latest = datetime.fromisoformat(latest_published_at)
    if checked.tzinfo is None or latest.tzinfo is None:
        raise ValueError("Mốc thời gian phải có múi giờ")
    if latest > checked:
        raise ValueError("latest_published_at không được nằm sau checked_at")
    age_minutes = (checked - latest).total_seconds() / 60.0
    return {
        "age_minutes": round(age_minutes, 4),
        "action": "WARN" if age_minutes > max_minutes else "PASS",
    }


def baseline_band(history: list, observed, sensitivity: float = 3, direction: str = "drop") -> dict:
    """Nhận lịch sử cùng khung giờ, giá trị quan sát, hệ số nhạy và hướng theo dõi.
    Kỳ vọng là trung bình lịch sử, độ lệch chuẩn mẫu (n−1), dải là kỳ vọng ± sensitivity·std.
    Trả {"expected", "lower", "upper", "z_score", "action"} với các số làm tròn 2 chữ số.
    direction nhận "drop", "spike" hoặc "both"; WARN khi quan sát ra ngoài dải về phía theo dõi.
    Độ lệch chuẩn 0 cho z_score None và vẫn WARN nếu quan sát khác kỳ vọng theo hướng theo dõi.
    Báo lỗi khi lịch sử dưới 2 điểm, có giá trị âm, không phải số hoặc không hữu hạn (NaN, vô cực),
    sensitivity ≤ 0 hoặc không hữu hạn, direction lạ.
    Lịch sử 940, 984, 1.020 cho dải 861,13–1.101,53; hôm nay 260 nên z ≈ −18,0 và WARN.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58.
    """
    if direction not in {"drop", "spike", "both"}:
        raise ValueError("direction không hợp lệ")
    if not _is_finite_number(sensitivity) or sensitivity <= 0:
        raise ValueError("sensitivity phải dương và hữu hạn")
    if not _is_finite_number(observed) or observed < 0:
        raise ValueError("observed phải không âm và hữu hạn")
    if len(history) < 2 or any(not _is_finite_number(x) or x < 0 for x in history):
        raise ValueError("history cần ít nhất 2 giá trị không âm hữu hạn")

    mean = sum(history) / len(history)
    variance = sum((x - mean) ** 2 for x in history) / (len(history) - 1)
    std = math.sqrt(variance)
    lower = mean - sensitivity * std
    upper = mean + sensitivity * std
    if std == 0:
        z_score = None
        below = observed < mean
        above = observed > mean
    else:
        z_score = round((observed - mean) / std, 2)
        below = observed < lower
        above = observed > upper

    warn = (
        below if direction == "drop"
        else above if direction == "spike"
        else (below or above)
    )
    return {
        "expected": round(mean, 2),
        "lower": round(lower, 2),
        "upper": round(upper, 2),
        "z_score": z_score,
        "action": "WARN" if warn else "PASS",
    }


def distribution_check(history: list, observed: dict, value: str = "paid", sensitivity: float = 3) -> dict:
    """Nhận lịch sử số hàng theo trạng thái của từng lô (kết quả GROUP BY status) và lô quan sát.
    Tính tỷ trọng của trạng thái value trong mỗi lô rồi so bằng baseline_band(direction="both").
    Trả {"share", "expected", "lower", "upper", "z_score", "action"}.
    Báo lỗi khi một lô có tổng 0, khi số hàng âm hoặc không phải số.
    Ba lô trước có paid 22 %, 23 %, 21 %; lô thứ tư còn 4 % nên WARN.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58.
    """
    def _share(batch: dict) -> float:
        if not isinstance(batch, dict) or not batch:
            raise ValueError("Lô phân phối không hợp lệ")
        total = 0.0
        for count in batch.values():
            if not _is_finite_number(count) or count < 0:
                raise ValueError("Số hàng phải không âm và hữu hạn")
            total += count
        if total <= 0:
            raise ValueError("Tổng số hàng của lô phải dương")
        return batch.get(value, 0) / total

    hist_shares = [_share(batch) for batch in history]
    obs_share = _share(observed)
    band = baseline_band(hist_shares, obs_share, sensitivity=sensitivity, direction="both")
    return {"share": round(obs_share, 4)} | band


def slo_check(good: int, total: int, target: float = 0.99) -> dict:
    """Nhận số lượt tốt, tổng số lượt và mục tiêu SLO trong khoảng (0, 1).
    Trả {"sli": float hoặc None, "budget_remaining": float hoặc None, "action": "PASS" hoặc "WARN"}.
    budget_remaining = 1 − bad/((1 − target)·total), có thể âm. Tổng 0 cho None và PASS.
    So tại đúng biên bằng Fraction. Báo lỗi khi good > total, khi số âm, khi target ngoài (0, 1).
    199/200 = 0,995 ≥ 0,99 nên PASS với budget_remaining 0,5.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch5 s45–s58.
    """
    if (
        not _is_finite_number(good)
        or not _is_finite_number(total)
        or not _is_finite_number(target)
        or good < 0
        or total < 0
        or good > total
        or not (0 < target < 1)
    ):
        raise ValueError("Tham số slo_check không hợp lệ")
    if total == 0:
        return {"sli": None, "budget_remaining": None, "action": "PASS"}
    sli_frac = Fraction(good, total)
    target_frac = Fraction(str(target))
    bad = total - good
    budget_frac = 1 - Fraction(bad) / ((1 - target_frac) * total)
    return {
        "sli": round(float(sli_frac), 6),
        "budget_remaining": round(float(budget_frac), 6),
        "action": "PASS" if sli_frac >= target_frac else "WARN",
    }
