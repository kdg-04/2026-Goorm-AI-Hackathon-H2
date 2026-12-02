import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(monkeypatch):
    from app.engine import adapter
    from app.routers import analysis
    from app.routers import reports
    from app.services import mock_data
    import app.config

    orig_stub = adapter._using_stub
    orig_batch = analysis._batch_done
    orig_complaints = mock_data._complaints
    orig_cleaned = mock_data._using_cleaned
    orig_evals = dict(reports._evaluation_store)
    orig_reports = dict(reports._report_store)

    monkeypatch.setattr(app.config, "COMPLAINTS_PATH", None)
    mock_data._complaints = None
    mock_data._using_cleaned = False
    reports._evaluation_store.clear()
    reports._report_store.clear()
    adapter._using_stub = True
    adapter._risk_cache.clear()
    analysis._batch_done = False

    if not hasattr(adapter, "_stub") or adapter._stub is None:
        from app.engine import stub as _stub_mod
        adapter._stub = _stub_mod

    from app.main import app
    yield TestClient(app)

    adapter._using_stub = orig_stub
    analysis._batch_done = orig_batch
    mock_data._complaints = orig_complaints
    mock_data._using_cleaned = orig_cleaned
    reports._evaluation_store.clear()
    reports._evaluation_store.update(orig_evals)
    reports._report_store.clear()
    reports._report_store.update(orig_reports)
