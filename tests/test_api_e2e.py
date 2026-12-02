"""FastAPI TestClient end-to-end tests for /v1/* endpoints, P-7 approvals, SSE, and /v1/lab/perturb."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scripts.seed import seed_all
from server.app import app


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    var_dir = tmp_path_factory.mktemp("munim_api_var")
    # Copy replay_cache path or point MUNIM_VAR while runner reads REPO_ROOT/var/replay_cache
    os.environ["MUNIM_VAR"] = str(var_dir)
    os.environ["MUNIM_MODE"] = "replay"
    seed_all(reset=True)
    with TestClient(app) as tc:
        yield tc


def test_health_vendors_ledger_benchmarks(client):
    h = client.get("/v1/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"
    assert h.json()["vendors_seeded"] == 6

    v = client.get("/v1/vendors")
    assert v.status_code == 200
    assert len(v.json()["vendors"]) == 6

    l = client.get("/v1/ledger")
    assert l.status_code == 200
    assert len(l.json()["pos"]) == 10
    assert len(l.json()["grns"]) == 8
    assert len(l.json()["bank_txns"]) == 30

    b = client.get("/v1/benchmarks")
    assert b.status_code == 200
    assert b.json()["summary"]["sample_cases_total"] == 12


def test_submit_s1_to_s5_and_approve_s1(client):
    expected = {
        "S1": "APPROVE_FOR_PAYMENT",
        "S2": "APPROVE_FOR_PAYMENT",
        "S3": "ASK",
        "S4": "HOLD",
        "S5": "PART_PAY",
    }
    case_ids = {}
    for sid, exp_outcome in expected.items():
        r = client.post("/v1/cases", json={"sample_id": sid})
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["decision"]["outcome"] == exp_outcome
        case_ids[sid] = data["case_id"]

    # Check SSE events replay for S1
    sse = client.get(f"/v1/cases/{case_ids['S1']}/events")
    assert sse.status_code == 200
    assert "event: done" in sse.text

    # Approve S1 -> payment instruction + guarded Marathi reply released
    app_res = client.post(
        f"/v1/cases/{case_ids['S1']}/approve",
        json={"approver_id": "clerk", "pin": "1234"},
    )
    assert app_res.status_code == 200, app_res.text
    body = app_res.json()
    assert body["fully_approved"] is True
    assert body["payment_instruction"] is not None
    assert Path(body["payment_instruction"]["file_path"]).exists()
    assert body["result"]["replies"][0]["status"] == "sent"
    assert body["result"]["replies"][0]["guard"]["verdict"] == "safe"


def test_two_approver_rule_s12(client):
    r = client.post("/v1/cases", json={"sample_id": "S12"})
    assert r.status_code == 200
    s12_id = r.json()["case_id"]
    assert r.json()["decision"]["outcome"] == "APPROVE_FOR_PAYMENT"
    assert r.json()["decision"]["approvers_needed"] == 2

    # Clerk cannot approve > Rs 50,000
    r_clerk = client.post(f"/v1/cases/{s12_id}/approve", json={"approver_id": "clerk", "pin": "1234"})
    assert r_clerk.status_code == 403
    assert r_clerk.headers["content-type"].startswith("application/problem+json")

    # Owner -> 1/2 approvals
    r1 = client.post(f"/v1/cases/{s12_id}/approve", json={"approver_id": "owner", "pin": "1234"})
    assert r1.status_code == 200
    assert r1.json()["fully_approved"] is False
    assert r1.json()["approvals_count"] == 1

    # Second approver -> 2/2 approvals
    r2 = client.post(f"/v1/cases/{s12_id}/approve", json={"approver_id": "second_approver", "pin": "5678"})
    assert r2.status_code == 200
    assert r2.json()["fully_approved"] is True
    assert r2.json()["payment_instruction"] is not None


def test_lab_perturb_bank_edit_flips_approve_to_hold(client):
    r = client.post("/v1/lab/perturb", json={"sample_id": "S1", "perturbation": "bank_edit"})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["before"]["decision"]["outcome"] == "APPROVE_FOR_PAYMENT"
    assert data["after"]["decision"]["outcome"] == "HOLD"
    assert data["after"]["decision"]["floor_applied"] == "P-4"
