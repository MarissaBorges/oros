from concurrent.futures import ThreadPoolExecutor
import pytest
from backend.infrastructure.persistence.database import SQLiteDatabase
from backend.integrations.workspace_usage import WorkspaceUsage
from backend.integrations.google_workspace import GoogleWorkspaceError


def test_atomic_persistent_reservations_and_fail_closed(tmp_path):
    db=SQLiteDatabase(tmp_path/'test.sqlite')
    with pytest.raises(GoogleWorkspaceError): WorkspaceUsage(db,'project').reserve('messages.list')
    def reserve(_):
        try: WorkspaceUsage(db,'project',standard_tier=True).reserve('messages.list'); return True
        except GoogleWorkspaceError: return False
    with ThreadPoolExecutor(8) as pool:
        assert sum(pool.map(reserve,range(50)))==30
    with pytest.raises(GoogleWorkspaceError): WorkspaceUsage(db,'project',standard_tier=True).reserve('messages.get')
    assert WorkspaceUsage(db,'project').status()['counts']['endpoint:messages.list']==30


def test_retry_after_blocks_new_requests(tmp_path):
    usage=WorkspaceUsage(SQLiteDatabase(tmp_path/'test.sqlite'),'project',standard_tier=True)
    usage.cooldown('120')
    with pytest.raises(GoogleWorkspaceError): usage.reserve('events.list')
