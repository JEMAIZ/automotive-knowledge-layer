"""Le DAG doit s'importer sans erreur et garder sa structure. Ignoré si Airflow est absent."""
from pathlib import Path

import pytest

pytest.importorskip("airflow")

try:  # Airflow 3 : DagBag a été déplacé
    from airflow.dag_processing.dagbag import DagBag
except ImportError:  # pragma: no cover
    from airflow.models.dagbag import DagBag

DAGS = Path(__file__).resolve().parent.parent / "orchestration" / "dags"


@pytest.fixture(scope="module")
def dagbag():
    return DagBag(dag_folder=str(DAGS))


def test_no_import_errors(dagbag):
    assert dagbag.import_errors == {}


def test_pipeline_order(dagbag):
    dag = dagbag.get_dag("akl_nhtsa_recalls")
    assert dag is not None
    assert dag.max_active_runs == 1  # DuckDB : un seul écrivain
    order = ["ingest_raw_recalls", "dbt_build_staging",
             "dbt_build_marts_and_snapshots", "dbt_docs_generate"]
    for upstream, downstream in zip(order, order[1:]):
        assert downstream in dag.get_task(upstream).downstream_task_ids


def test_downstream_selects_instead_of_excluding(dagbag):
    """Situation 11 : --exclude du staging faisait tomber le test singulier."""
    cmd = dagbag.get_dag("akl_nhtsa_recalls").get_task("dbt_build_marts_and_snapshots").bash_command
    assert "--exclude" not in cmd
