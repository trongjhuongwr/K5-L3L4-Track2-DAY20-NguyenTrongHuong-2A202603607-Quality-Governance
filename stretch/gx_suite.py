from lib.db import STATUSES


def check(rows):
    """Nhận các hàng mẫu trong phạm vi Q03–Q05.
    Trả success boolean của GX Checkpoint.
    Xét cả số tiền sai kiểu và khóa ghép.
    Hai hàng trùng một khóa tạo 1 nhóm lỗi.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và Ch3 s20–s31.
    """
    import great_expectations as gx
    import pandas as pd

    prepared = [
        {
            "order_id": row.get("order_id"),
            "source_seq": row.get("source_seq"),
            "customer_id": row.get("customer_id"),
            "status": row.get("status"),
            "amount_is_int": type(row.get("amount_vnd")) is int
            and -(2**63) <= row.get("amount_vnd") < 2**63,
            "amount_vnd": row.get("amount_vnd") if type(row.get("amount_vnd")) is int else None,
        }
        for row in rows
    ]
    df = pd.DataFrame(prepared)
    context = gx.get_context(mode="ephemeral")
    data_source = context.data_sources.add_pandas(name="orders_pandas")
    data_asset = data_source.add_dataframe_asset(name="orders_asset")
    batch_def = data_asset.add_batch_definition_whole_dataframe("orders_batch")
    suite = context.suites.add(gx.ExpectationSuite(name="orders_q03_q05"))
    for expectation in (
        gx.expectations.ExpectColumnValuesToNotBeNull(column="customer_id"),
        gx.expectations.ExpectColumnValuesToNotMatchRegex(column="customer_id", regex=r"^\s*$"),
        gx.expectations.ExpectColumnValuesToBeInSet(column="amount_is_int", value_set=[True]),
        gx.expectations.ExpectColumnValuesToNotBeNull(column="amount_vnd"),
        gx.expectations.ExpectColumnValuesToBeBetween(column="amount_vnd", min_value=0),
        gx.expectations.ExpectColumnValuesToNotBeNull(column="status"),
        gx.expectations.ExpectColumnValuesToBeInSet(column="status", value_set=list(STATUSES)),
        gx.expectations.ExpectCompoundColumnsToBeUnique(column_list=["order_id", "source_seq"]),
    ):
        suite.add_expectation(expectation)
    validation_def = context.validation_definitions.add(
        gx.ValidationDefinition(name="orders_validation", data=batch_def, suite=suite)
    )
    checkpoint = context.checkpoints.add(
        gx.Checkpoint(name="orders_checkpoint", validation_definitions=[validation_def])
    )
    result = checkpoint.run(batch_parameters={"dataframe": df})
    return bool(result.success)
