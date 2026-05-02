"""Airflow DAG for the Section 1 membership application pipeline."""

from __future__ import annotations

import os
from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator


REPO_ROOT = os.environ.get("DE_ASSESSMENT_REPO_ROOT", "/opt/airflow/DEAssesment")
PYTHON_BIN = os.environ.get("DE_ASSESSMENT_PYTHON_BIN", "python")


default_args = {
    "owner": "data-engineering",
    "depends_on_past": False,
    "retries": 1,
    "retry_delay": timedelta(minutes=5),
}


with DAG(
    dag_id="section_1_membership_applications",
    description="Hourly membership application processing and output contract validation.",
    default_args=default_args,
    schedule="0 * * * *",
    start_date=datetime(2026, 5, 1),
    catchup=False,
    max_active_runs=1,
    tags=["section-1", "membership", "data-contract"],
) as dag:
    # Each run writes to a hive partition based on Airflow execution date
    process_memberships = BashOperator(
        task_id="process_memberships",
        bash_command=(
            f"cd {REPO_ROOT} && "
            f"{PYTHON_BIN} section-1/scripts/process_memberships.py "
            "--input-dir data "
            "--output-dir section-1/output "
            "--partition-date {{ ds_nodash }}"
        ),
    )

    validate_outputs = BashOperator(
        task_id="validate_outputs",
        bash_command=(
            f"cd {REPO_ROOT} && "
            f"{PYTHON_BIN} section-1/scripts/validate_outputs.py "
            "--output-dir section-1/output "
            "--partition-date {{ ds_nodash }}"
        ),
    )

    process_memberships >> validate_outputs
