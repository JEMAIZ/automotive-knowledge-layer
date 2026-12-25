"""DAG Airflow 3 : ingestion NHTSA (EL) puis transformations dbt (T).

- dbt n'est PAS installé dans l'environnement Airflow (dépendances en conflit) :
  on appelle le binaire dbt de son propre venv (AKL_DBT_BIN).
- Deux tâches dbt : si la source est cassée, on s'arrête avant les marts,
  et on relance une seule étape.
- DuckDB n'accepte qu'un écrivain : max_active_runs=1, max_active_tasks=1.
- La tâche marts publie un Asset : un DAG aval (réindexation du RAG) peut
  se déclencher sur cet Asset plutôt que sur un horaire.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta
from pathlib import Path

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import Asset, chain, dag

REPO_ROOT = Path(os.getenv("AKL_HOME", Path(__file__).resolve().parents[2]))
DBT_DIR = REPO_ROOT / "dbt"
DBT_BIN = os.getenv("AKL_DBT_BIN", "dbt")
PYTHON_BIN = os.getenv("AKL_PYTHON", "python")
DB_PATH = os.getenv("AKL_DB_PATH", str(REPO_ROOT / "data" / "akl.duckdb"))

FCT_CAMPAIGN = Asset(name="akl_fct_campaign", uri="duckdb://akl/marts/fct_campaign")

DBT_ENV = {"DBT_PROFILES_DIR": str(DBT_DIR), "AKL_DB_PATH": DB_PATH}
FULL_REFRESH = "{{ '--full-refresh' if params.full_refresh else '' }}"


@dag(
    dag_id="akl_nhtsa_recalls",
    description="Rappels NHTSA : ingestion DuckDB puis dbt build",
    schedule="@daily",
    start_date=datetime(2026, 12, 1),
    catchup=False,
    max_active_runs=1,
    max_active_tasks=1,
    default_args={"retries": 1, "retry_delay": timedelta(minutes=5)},
    params={
        "source_file": "data/FLAT_RCL_POST_2010.txt",
        "full_refresh": False,
    },
    tags=["nhtsa", "dbt", "duckdb"],
    doc_md=__doc__,
)
def akl_nhtsa_recalls():
    ingest = BashOperator(
        task_id="ingest_raw_recalls",
        bash_command=f"{PYTHON_BIN} scripts/run_ingest.py {{{{ params.source_file }}}} --db {DB_PATH}",
        cwd=str(REPO_ROOT),
        env={"AKL_DB_PATH": DB_PATH},
        append_env=True,
    )

    dbt_staging = BashOperator(
        task_id="dbt_build_staging",
        # cautious : sinon dbt embarque le test singulier qui lit fct_campaign (lab 5)
        bash_command=f"{DBT_BIN} build --select path:models/staging --indirect-selection cautious",
        cwd=str(DBT_DIR),
        env=DBT_ENV,
        append_env=True,
    )

    dbt_downstream = BashOperator(
        task_id="dbt_build_marts_and_snapshots",
        bash_command=f"{DBT_BIN} build --select path:seeds path:models/intermediate path:models/marts path:snapshots {FULL_REFRESH}",
        cwd=str(DBT_DIR),
        env=DBT_ENV,
        append_env=True,
        outlets=[FCT_CAMPAIGN],
    )

    dbt_docs = BashOperator(
        task_id="dbt_docs_generate",
        bash_command=f"{DBT_BIN} docs generate",
        cwd=str(DBT_DIR),
        env=DBT_ENV,
        append_env=True,
    )

    chain(ingest, dbt_staging, dbt_downstream, dbt_docs)


akl_nhtsa_recalls()
