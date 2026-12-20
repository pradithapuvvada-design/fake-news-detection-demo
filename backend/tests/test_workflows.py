from tests.conftest import ARTICLE, SENSATIONAL


def test_history_list_filter_search_and_delete(client, make_user, analyze):
    _, h = make_user()
    analyze("text", ARTICLE, h)
    analyze("text", SENSATIONAL, h)
    page = client.get("/history", headers=h).json()
    assert page["total"] == 2 and len(page["items"]) == 2
    verdict = page["items"][0]["verdict"]
    only = client.get("/history", params={"verdict": verdict}, headers=h).json()
    assert 1 <= only["total"] <= 2 and all(i["verdict"] == verdict for i in only["items"])
    assert client.get("/history", params={"q": "poisoning"}, headers=h).json()["total"] == 1
    assert client.get("/history", params={"page_size": 1}, headers=h).json()["items"].__len__() == 1

    first_id = page["items"][0]["id"]
    assert client.delete(f"/history/{first_id}", headers=h).status_code == 204
    assert client.get("/history", headers=h).json()["total"] == 1
    assert client.delete("/history", headers=h).status_code == 204
    assert client.get("/history", headers=h).json()["total"] == 0


def test_history_is_private_per_user(client, make_user, analyze):
    _, a = make_user("a@example.com")
    _, b = make_user("b@example.com")
    job = analyze("text", ARTICLE, a)
    assert client.get("/history", headers=b).json()["total"] == 0
    assert client.delete(f"/history/{job['job_id']}", headers=b).status_code == 404
    assert client.get(f"/reports/{job['job_id']}/pdf", headers=b).status_code == 404


def test_pdf_report(client, make_user, analyze):
    _, h = make_user()
    job = analyze("text", SENSATIONAL, h)
    r = client.get(f"/reports/{job['job_id']}/pdf", headers=h)
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF") and len(r.content) > 1500


def test_feedback_is_one_vote_per_user_and_editable(client, make_user, analyze):
    _, h = make_user()
    aid = analyze("text", ARTICLE, h)["job_id"]
    assert client.post("/feedback", json={"analysis_id": aid, "vote": "incorrect", "comment": "wrong"}, headers=h).status_code == 200
    assert client.post("/feedback", json={"analysis_id": aid, "vote": "correct"}, headers=h).status_code == 200
    mine = client.get(f"/feedback/{aid}", headers=h).json()
    assert mine["vote"] == "correct"
    from app.db.session import SessionLocal
    from app.models import UserFeedback

    with SessionLocal() as db:
        assert db.query(UserFeedback).count() == 1
    assert client.post("/feedback", json={"analysis_id": "nope", "vote": "correct"}, headers=h).status_code == 404
    assert client.post("/feedback", json={"analysis_id": aid, "vote": "maybe"}, headers=h).status_code == 422
    assert client.post("/feedback", json={"analysis_id": aid, "vote": "correct"}).status_code == 401


def test_moderation_queue_override_audit_and_export(client, make_user, analyze):
    _, user = make_user("u@example.com")
    _, fc = make_user("fc@example.com", "factchecker")
    aid = analyze("text", ARTICLE, user)["job_id"]
    client.post("/feedback", json={"analysis_id": aid, "vote": "incorrect", "comment": "this is satire"}, headers=user)

    queue = client.get("/moderation/queue", headers=fc).json()
    item = next(i for i in queue if i["id"] == aid)
    assert "feedback" in item["reasons"] and item["incorrect_votes"] == 1
    assert client.get("/moderation/queue", params={"reason": "low_confidence"}, headers=fc).status_code == 200

    detail = client.get(f"/moderation/{aid}", headers=fc).json()
    assert detail["feedback"][0]["comment"] == "this is satire"

    assert client.post("/moderation/override", json={"analysis_id": aid, "new_verdict": "FAKE", "reason": "ok"}, headers=fc).status_code == 422
    r = client.post("/moderation/override", json={"analysis_id": aid, "new_verdict": "FAKE", "reason": "Satire site, not news"}, headers=fc)
    assert r.status_code == 200 and r.json()["verdict"] == "FAKE"

    res = client.get(f"/analyze/{aid}", headers=user).json()["result"]
    assert res["verdict"] == "FAKE" and res["verified_by_fact_checker"] is True and res["original_verdict"] in {"REAL", "UNCERTAIN", "FAKE"}
    assert all(i["id"] != aid for i in client.get("/moderation/queue", headers=fc).json())

    audit = client.get(f"/moderation/{aid}", headers=fc).json()["actions"]
    assert audit[0]["new_verdict"] == "FAKE" and audit[0]["moderator"] == "fc@example.com"

    csv_text = client.get("/moderation/export", headers=fc).text
    assert csv_text.splitlines()[0].startswith("text,model_verdict,final_label") and "FAKE" in csv_text
    assert "u@example.com" not in csv_text  # no user identity in exports
    rows = client.get("/moderation/export", params={"format": "json"}, headers=fc).json()
    assert len(rows) == 1 and rows[0]["final_label"] == "FAKE"


def test_domain_lists_crud_and_effect_on_trust(client, make_user, monkeypatch, analyze):
    from app.services import scraper
    from app.services.scraper import ScrapedArticle

    _, fc = make_user("fc@example.com", "factchecker")
    assert client.put("/domains/not a domain", json={"list_type": "flagged"}, headers=fc).status_code == 422
    r = client.put("/domains/www.hoax-daily.com", json={"list_type": "flagged"}, headers=fc)
    assert r.status_code == 200 and r.json()["domain"] == "hoax-daily.com"
    assert [d["domain"] for d in client.get("/domains", headers=fc).json()] == ["hoax-daily.com"]

    body = ARTICLE * 3
    monkeypatch.setattr(scraper, "fetch_article", lambda u: ScrapedArticle(u, "Title", None, None, body))
    flagged = analyze("url", "https://news.hoax-daily.com/a")["result"]["domain"]
    assert flagged["list_type"] == "flagged" and flagged["trust_score"] == 0.1

    client.put("/domains/hoax-daily.com", json={"list_type": "trusted"}, headers=fc)  # applies to the next analysis
    trusted = analyze("url", "https://news.hoax-daily.com/b")["result"]["domain"]
    assert trusted["trust_score"] == 0.9
    assert client.delete("/domains/hoax-daily.com", headers=fc).status_code == 204
    assert client.delete("/domains/hoax-daily.com", headers=fc).status_code == 404


def test_guest_data_cleanup(client, analyze):
    from datetime import UTC, datetime, timedelta

    from app.db.session import SessionLocal
    from app.models import AnalysisRequest
    from app.services.jobs import cleanup_guest_data

    job = analyze("text", ARTICLE)
    with SessionLocal() as db:
        assert cleanup_guest_data(db) == 0  # still inside the retention window
        db.get(AnalysisRequest, job["job_id"]).created_at = datetime.now(UTC) - timedelta(hours=25)
        db.commit()
        assert cleanup_guest_data(db) == 1
        assert db.query(AnalysisRequest).count() == 0
