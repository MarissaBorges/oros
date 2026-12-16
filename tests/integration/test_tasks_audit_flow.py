"""Human approval must be bound to the exact gateway call submitted to runtime."""

import json
import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")

import django
django.setup()

from django.test import Client

from backend import views
from backend.app import bootstrap
from backend.contracts.policies import PermissionLevel


def test_approved_task_receives_bound_gateway_approval(monkeypatch, tmp_path):
    class GuardianStub:
        def __init__(self):
            self.consumed = False

        def audit(self, limit=500):
            status = "consumed" if self.consumed else "approved"
            return [{"id": "human-approval", "status": status, "action": "edit code", "resource": str(tmp_path)}]

        def consume_approved(self, record_id, action, resource=""):
            if record_id == "human-approval" and action == "edit code" and resource == str(tmp_path) and not self.consumed:
                self.consumed = True
                return True
            return False

        def refund_consumed(self, record_id, action, resource=""):
            if self.consumed and record_id == "human-approval":
                self.consumed = False
                return True
            return False

    class ApprovalStub:
        def __init__(self):
            self.requested = None
            self.approved = None

        def request(self, name, domain, level, args, task_id):
            self.requested = (name, domain, level, args, task_id)
            return "gateway-approval"

        def approve(self, approval_id, *, approved_by):
            self.approved = (approval_id, approved_by)
            return True

    class RuntimeStub:
        def __init__(self):
            self.submitted = None

        def list_tasks(self):
            return []

        def submit_task(self, task, **kwargs):
            self.submitted = (task, kwargs)
            return task, True

    approvals = ApprovalStub()
    runtime = RuntimeStub()
    app = type("AppStub", (), {"approval_manager": approvals, "background_runtime": runtime})()
    monkeypatch.setattr(views, "Guardian", GuardianStub)
    monkeypatch.setattr(bootstrap, "get_application", lambda: app)

    response = Client().post("/api/runtime/tasks/submit", data=json.dumps({
        "title": "edit code", "prompt": "edit code", "project_dir": str(tmp_path),
        "approval_resource": str(tmp_path), "permission": "P2", "approval_id": "human-approval",
    }), content_type="application/json")

    assert response.status_code == 202
    task, kwargs = runtime.submitted
    name, domain, level, args, task_id = approvals.requested
    assert (name, domain, level, task_id) == ("antigravity_execute", "shell", PermissionLevel.P2, task.id)
    assert args == kwargs["handler_args"]["request"]
    assert kwargs["handler_args"]["approval_id"] == "gateway-approval"
    assert approvals.approved == ("gateway-approval", "tasks_ui")
