from lib.contracts import contract_columns, contract_primary_key, enum
from lib.types import Contract


def review(document: dict, orders: Contract, customers: Contract) -> list[str]:
    """Nhận document ODCS dự thảo (dict đọc từ YAML) và hai đối tượng Contract chuẩn
    (lib.contracts.load_contract), không phải dict.
    Trả danh sách mã sai lệch, mỗi mã tối đa một lần: PHONE_CLASSIFICATION (nhãn phone khác
    customers), AMOUNT_REQUIRED (required của amount_vnd khác orders), STATUS_ENUM (miền status
    khác orders), PRIMARY_KEY (khóa chính khác orders). Bản nháp không đọc được thành hợp đồng
    được ghi nhận ở run() bằng mã INVALID_DRAFT.
    So cả thuộc tính thiếu và miền enum thiếu giá trị.
    Bản nháp mock có 4 sai lệch, trong đó enum status thiếu 1 giá trị.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và B-M1 s97.
    """
    draft_contract = Contract(document, "")
    draft_cols = contract_columns(draft_contract)
    orders_cols = contract_columns(orders)
    customers_cols = contract_columns(customers)

    issues: list[str] = []
    phone_expected = customers_cols["phone"].get("classification")
    phone_actual = draft_cols.get("phone", {}).get("classification")
    if "phone" not in draft_cols or phone_actual != phone_expected:
        issues.append("PHONE_CLASSIFICATION")

    amount_expected = bool(orders_cols["amount_vnd"].get("required"))
    amount_actual = bool(draft_cols.get("amount_vnd", {}).get("required"))
    if "amount_vnd" not in draft_cols or amount_actual != amount_expected:
        issues.append("AMOUNT_REQUIRED")

    status_expected = set(enum(orders_cols["status"]) or [])
    status_actual = set(enum(draft_cols["status"]) or []) if "status" in draft_cols else set()
    if "status" not in draft_cols or status_actual != status_expected:
        issues.append("STATUS_ENUM")

    if contract_primary_key(draft_contract) != contract_primary_key(orders):
        issues.append("PRIMARY_KEY")
    return issues
