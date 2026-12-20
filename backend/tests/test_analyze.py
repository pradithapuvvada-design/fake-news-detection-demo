from app.ml.ensemble import combine, to_verdict
from app.schemas.analysis import Verdict
from tests.conftest import ARTICLE, SENSATIONAL


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_analyze_text_roundtrip(client, analyze):
    job = analyze("text", ARTICLE)
    assert job["status"] == "done"
    res = job["result"]
    assert 0 <= res["score"] <= 100
    assert res["verdict"] in {"REAL", "FAKE", "UNCERTAIN"}
    assert res["components"]["roberta"] is not None and res["components"]["stylometric"] is not None
    assert res["shap_tokens"], "word-level explanation expected"
    assert all(-1 <= t["weight"] <= 1 for t in res["shap_tokens"])


def test_sensational_text_scores_lower_than_plain_reporting(analyze):
    real = analyze("text", ARTICLE)["result"]
    fake = analyze("text", SENSATIONAL)["result"]
    assert fake["score"] < real["score"]
    assert fake["indicators"]["sensationalism"] > real["indicators"]["sensationalism"]


def test_headline_has_clickbait_flag(analyze):
    res = analyze("headline", "You won't believe what this mayor did next!")["result"]
    assert res["indicators"]["clickbait"] is True
    res = analyze("headline", "City council approves the annual budget")["result"]
    assert res["indicators"]["clickbait"] is False


def test_identical_input_is_served_from_cache(analyze):
    first = analyze("text", ARTICLE)["result"]
    second = analyze("text", ARTICLE)["result"]
    assert first["cached"] is False and second["cached"] is True
    assert first["score"] == second["score"]


def test_validation_rejects_bad_input(client):
    post = lambda t, c: client.post("/analyze", json={"input_type": t, "content": c}).status_code  # noqa: E731
    assert post("text", "too short") == 422
    assert post("url", "ftp://x.com/a") == 422
    assert post("headline", "short") == 422
    assert post("text", "Это очень длинный русский текст, который не является английским. " * 3) == 422


def test_unknown_job_404(client):
    assert client.get("/analyze/does-not-exist").status_code == 404


def test_guest_rate_limit_is_five_per_hour(client):
    body = {"input_type": "text", "content": ARTICLE}
    assert [client.post("/analyze", json=body).status_code for _ in range(5)] == [202] * 5
    r = client.post("/analyze", json=body)
    assert r.status_code == 429 and "Retry-After" in r.headers


def test_registered_users_are_not_rate_limited(client, make_user):
    _, headers = make_user()
    body = {"input_type": "text", "content": ARTICLE}
    assert all(client.post("/analyze", json=body, headers=headers).status_code == 202 for _ in range(7))


def test_private_job_hidden_from_other_users(client, make_user, analyze):
    _, owner = make_user("owner@example.com")
    _, other = make_user("other@example.com")
    job = analyze("text", ARTICLE, owner)
    assert client.get(f"/analyze/{job['job_id']}", headers=owner).status_code == 200
    assert client.get(f"/analyze/{job['job_id']}", headers=other).status_code == 404
    assert client.get(f"/analyze/{job['job_id']}").status_code == 404


def test_websocket_pushes_final_state(client, make_user):
    _, headers = make_user()
    r = client.post("/analyze", json={"input_type": "text", "content": ARTICLE}, headers=headers)
    token = headers["Authorization"].split()[1]
    with client.websocket_connect(f"/ws/jobs/{r.json()['job_id']}?token={token}") as ws:
        assert ws.receive_json()["status"] == "done"


def test_ensemble_thresholds():
    assert to_verdict(61) == Verdict.REAL
    assert to_verdict(60) == Verdict.UNCERTAIN
    assert to_verdict(40) == Verdict.UNCERTAIN
    assert to_verdict(39.9) == Verdict.FAKE


def test_ensemble_renormalises_missing_domain():
    assert combine(1.0, 1.0, None) == 100.0
    assert combine(0.0, 0.0, None) == 0.0
    assert combine(1.0, 0.0, None) == round(100 * 0.6 / 0.85, 2)
