"""A worker process that only runs CELERY_IMPORTS can raise a change request from ingestion."""
import os
import subprocess
import sys

import pytest

pytest.importorskip("openg2p_registry_core")

PACKAGE = "openg2p_registry_livestock_extension"
SCRIPT = f"""
import importlib, sys
sys.modules['openg2p_registry_extensions'] = importlib.import_module('{PACKAGE}')
importlib.import_module('{PACKAGE}.intake_worker')
from openg2p_registry_core.services import G2PChangeRequestSectionPayloadService
from openg2p_registry_core.services.g2p_change_request_worker_service import G2PChangeRequestWorkerService
assert type(G2PChangeRequestWorkerService.get_component()).__name__ == 'PipelineChangeRequestWorkerService'
assert G2PChangeRequestSectionPayloadService.get_component() is not None
"""


def test_intake_worker_alone_installs_the_pipeline_change_request_fix():
    result = subprocess.run([sys.executable, "-c", SCRIPT], capture_output=True, text=True, env=os.environ.copy())
    assert result.returncode == 0, result.stderr[-2000:]
