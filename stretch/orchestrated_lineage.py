"""S11: lineage cấp orchestrator. Mô phỏng sự kiện mà provider OpenLineage của Airflow 3 phát ra.

Một DAG run có job tên dag_id, jobType DAG. Mỗi task có job tên "{dag_id}.{task_id}", jobType TASK,
và facet parent trỏ về DAG run (root cũng là DAG run). Nhờ đó Marquez/DataHub nối task với DAG.
Hằng số và hàm kiểm nằm ở stretch/ol_facets.py; runId dùng lib.clock.run_id(batch, job).
"""


from datetime import timedelta

from lib.clock import parse_utc, run_id, utc
from lib.runevent import RUN_SCHEMA
from stretch.ol_facets import JOB_TYPE_SCHEMA, NAMESPACE, PARENT_SCHEMA, PRODUCER


def _job_type_facet(kind: str) -> dict:
    return {
        "_producer": PRODUCER,
        "_schemaURL": JOB_TYPE_SCHEMA,
        "processingType": "BATCH",
        "integration": "AIRFLOW",
        "jobType": kind,
    }


def _datasets(names: list[str]) -> list[dict]:
    return [{"namespace": NAMESPACE, "name": name, "facets": {}} for name in names]


def dag_run_events(dag_id: str, logical_date: str, tasks: list, failed_task: str | None = None) -> list:
    """Nhận dag_id, logical_date UTC dạng "...Z", danh sách task theo thứ tự chạy
    [{"task_id", "inputs": [tên dataset], "outputs": [tên dataset]}] và task lỗi (nếu có).
    Trả danh sách RunEvent 2-0-2 theo thứ tự thời gian:
    DAG START, rồi mỗi task START và COMPLETE (task lỗi phát FAIL, các task sau không chạy),
    cuối cùng DAG COMPLETE hoặc FAIL.

    Quy ước:
    - batch = "{dag_id}/{logical_date}"; runId = run_id(batch, tên job).
    - eventTime = logical_date + i giây, i là chỉ số sự kiện trong danh sách (0, 1, 2, ...).
    - job.facets.jobType: processingType "BATCH", integration "AIRFLOW", jobType "DAG" hoặc "TASK".
    - Sự kiện task có run.facets.parent: run.runId và job của DAG, root cũng trỏ về DAG run.
    - Dataset dùng namespace NAMESPACE, facets rỗng. Sự kiện DAG không có inputs/outputs.
    Mọi facet có _producer = PRODUCER và _schemaURL đúng phiên bản. validate_full phải qua.

    Khi bị kẹt, xem docs/STRETCH.md mục S11 và tài liệu Airflow OpenLineage "Job hierarchy".
    """
    base_time = parse_utc(logical_date)
    batch = f"{dag_id}/{logical_date}"
    dag_run_id = run_id(batch, dag_id)
    parent_facet = {
        "_producer": PRODUCER,
        "_schemaURL": PARENT_SCHEMA,
        "run": {"runId": dag_run_id},
        "job": {"namespace": NAMESPACE, "name": dag_id},
        "root": {"run": {"runId": dag_run_id}, "job": {"namespace": NAMESPACE, "name": dag_id}},
    }

    events: list[dict] = []

    def emit(event_type: str, job_name: str, rid: str, job_kind: str,
             inputs: list[dict], outputs: list[dict], run_facets: dict) -> None:
        events.append({
            "eventType": event_type,
            "eventTime": utc(base_time + timedelta(seconds=len(events))),
            "producer": PRODUCER,
            "schemaURL": RUN_SCHEMA + "#/$defs/RunEvent",
            "run": {"runId": rid, "facets": run_facets},
            "job": {"namespace": NAMESPACE, "name": job_name, "facets": {"jobType": _job_type_facet(job_kind)}},
            "inputs": inputs,
            "outputs": outputs,
        })

    emit("START", dag_id, dag_run_id, "DAG", [], [], {})
    failed = False
    for task in tasks:
        task_job = f"{dag_id}.{task['task_id']}"
        task_run_id = run_id(batch, task_job)
        ins = _datasets(task.get("inputs", []))
        outs = _datasets(task.get("outputs", []))
        emit("START", task_job, task_run_id, "TASK", ins, outs, {"parent": parent_facet})
        if task["task_id"] == failed_task:
            emit("FAIL", task_job, task_run_id, "TASK", ins, outs, {"parent": parent_facet})
            failed = True
            break
        emit("COMPLETE", task_job, task_run_id, "TASK", ins, outs, {"parent": parent_facet})
    emit("FAIL" if failed else "COMPLETE", dag_id, dag_run_id, "DAG", [], [], {})
    return events


def derive_task_graph(events: list) -> list:
    """Nhận danh sách sự kiện do dag_run_events tạo.
    Chỉ xét sự kiện COMPLETE của task (có facet parent). Một cạnh nối task A → task B khi một output
    của A là input của B và cả hai cùng DAG run. Trả [{"upstream", "downstream", "dataset"}]
    với upstream/downstream là tên job, sắp theo (upstream, downstream, dataset).
    """
    by_parent: dict[str, list[dict]] = {}
    for event in events:
        if event.get("eventType") != "COMPLETE":
            continue
        parent = event.get("run", {}).get("facets", {}).get("parent")
        if not parent:
            continue
        by_parent.setdefault(parent["run"]["runId"], []).append(event)

    edges: set[tuple[str, str, str]] = set()
    for task_events in by_parent.values():
        for upstream in task_events:
            out_names = {ds["name"] for ds in upstream.get("outputs", [])}
            for downstream in task_events:
                if upstream is downstream:
                    continue
                in_names = {ds["name"] for ds in downstream.get("inputs", [])}
                for ds_name in out_names & in_names:
                    edges.add((upstream["job"]["name"], downstream["job"]["name"], ds_name))
    return [
        {"upstream": u, "downstream": d, "dataset": ds}
        for u, d, ds in sorted(edges)
    ]
