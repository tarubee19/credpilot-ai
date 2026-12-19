"""HTTP contract: authentication, roles, tenant isolation, upload and approval."""
from tests.conftest import PASSWORD

POLICY = (b"Test Collateral Policy\n1. Liquidity\nThe quick ratio must be at least 0.95.\n")


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"
    ready = client.get("/health/ready").json()
    assert (ready["llm_provider"], ready["llm_model"]) == ("mock", "none")


def test_authentication(client):
    assert client.get("/api/companies").status_code == 401
    assert client.get("/api/companies", headers={"Authorization": "Bearer junk"}).status_code == 401
    bad = client.post("/api/auth/login", json={"email": "admin@demo.local", "password": "nope"})
    assert bad.status_code == 401
    ok = client.post("/api/auth/login", json={"email": "admin@demo.local", "password": PASSWORD})
    assert ok.json()["role"] == "admin"


def test_organisation_isolation(client, tokens, seeded):
    mine = {c["name"] for c in client.get("/api/companies", headers=tokens["other"]).json()}
    assert mine == {"Orchid Pharma", "Pinnacle Freight"}
    abc = seeded["companies"]["ABC Ltd"]
    assert client.get(f"/api/companies/{abc}/financials", headers=tokens["other"]).status_code == 404
    r = client.post("/api/query", headers=tokens["other"], json={"question": "Analyse it", "company_id": abc})
    assert r.json()["status"] == "abstained"
    theirs = client.post("/api/query", headers=tokens["analyst"],
                         json={"question": "What is the revenue of ABC Ltd in 2024?"}).json()
    assert client.get(f"/api/workflows/{theirs['workflow_id']}", headers=tokens["other"]).status_code == 404
    chunk = client.get("/api/documents", headers=tokens["analyst"]).json()[0]["versions"][0]["id"]
    assert client.get(f"/api/document-versions/{chunk}/chunks", headers=tokens["other"]).status_code == 404


def test_company_dashboard(client, tokens, seeded):
    r = client.get(f"/api/companies/{seeded['companies']['ABC Ltd']}/financials", headers=tokens["viewer"])
    body = r.json()
    assert len(body["statements"]) == 5 and body["loans"] and "2025" in body["ratios"]


def test_upload_approve_and_roles(client, tokens):
    files = {"file": ("policy.txt", POLICY, "text/plain")}
    data = {"title": "Test Collateral Policy", "doc_type": "risk_guideline",
            "effective_from": "2026-01-01"}
    assert client.post("/api/documents", headers=tokens["viewer"], files=files, data=data).status_code == 403
    created = client.post("/api/documents", headers=tokens["analyst"], files=files, data=data)
    assert created.status_code == 201
    version = created.json()
    assert version["status"] == "draft" and version["created"] is True
    again = client.post("/api/documents", headers=tokens["analyst"], files=files, data=data)
    assert again.json()["created"] is False and again.json()["id"] == version["id"]

    def guidance():
        return [g["threshold"] for g in client.get("/api/policy?as_of=2026-12-19",
                                                   headers=tokens["viewer"]).json()["guidance"]]

    assert "0.95" not in guidance()  # drafts have no effect
    url = f"/api/document-versions/{version['id']}"
    assert client.patch(url, headers=tokens["analyst"], json={"status": "approved"}).status_code == 403
    assert client.patch(url, headers=tokens["admin"], json={"status": "approved"}).status_code == 200
    assert "0.95" in guidance()
    client.patch(url, headers=tokens["admin"], json={"status": "rejected"})
    assert "0.95" not in guidance()


def test_upload_rejects_unsupported_files(client, tokens):
    r = client.post("/api/documents", headers=tokens["analyst"], data={"title": "Bad file"},
                    files={"file": ("x.exe", b"MZ", "application/octet-stream")})
    assert r.status_code == 422


def test_review_cannot_be_replayed(client, tokens):
    r = client.post("/api/query", headers=tokens["viewer"], json={
        "question": "Does ABC Ltd comply with our lending policy?", "human_review": True}).json()
    url = f"/api/workflows/{r['workflow_id']}/review"
    assert client.post(url, headers=tokens["viewer"], json={"action": "accept"}).status_code == 403
    assert client.post(url, headers=tokens["analyst"], json={"action": "accept"}).status_code == 200
    assert client.post(url, headers=tokens["analyst"], json={"action": "accept"}).status_code == 409


def test_audit_is_admin_only(client, tokens):
    assert client.get("/api/audit", headers=tokens["analyst"]).status_code == 403
    actions = {a["action"] for a in client.get("/api/audit", headers=tokens["admin"]).json()}
    assert "auth.login" in actions


def test_input_limits(client, tokens):
    r = client.post("/api/query", headers=tokens["viewer"], json={"question": "x" * 2001})
    assert r.status_code == 422
