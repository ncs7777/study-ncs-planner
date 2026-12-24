import json
from datetime import datetime, timezone
from types import SimpleNamespace

from app import auth_client, events, live, plan_client
from app.routes import MAX_ACTIVE_LINKS
from tests.conftest import headers

OWNER = headers(1, "Нікіта")
MAMA = headers(2, "Мама")
FRIEND = headers(3, "Друг")


def create_link(client, h=OWNER):
    r = client.post("/api/social/links", headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def event(kind="task.completed", **overrides):
    base = {"event": kind, "occurred_at": datetime.now(timezone.utc).isoformat(),
            "user_id": 1, "user_name": "Нікіта", "task_id": 10, "task_title": "Практична 1",
            "plan_id": 5, "plan_title": "Сесія"}
    return {**base, **overrides}


def test_health(client):
    data = client.get("/api/social/health").json()
    assert data["status"] == "ok"
    assert data["plan_service"] == "down"
    assert data["pod"]


def test_metrics_endpoint(client):
    client.get("/api/social/health")
    r = client.get("/metrics")
    assert r.status_code == 200 and "http_requests_total" in r.text


def test_links_require_token(client):
    assert client.post("/api/social/links").status_code == 401
    assert client.get("/api/social/links").status_code == 401


def test_create_list_and_revoke_link(client, fake_plan):
    link = create_link(client)
    assert link["url"] == f"share.html?t={link['token']}"
    assert len(link["token"]) >= 20
    assert [l["id"] for l in client.get("/api/social/links", headers=OWNER).json()] == [link["id"]]
    assert client.get("/api/social/links", headers=MAMA).json() == []

    assert client.delete(f"/api/social/links/{link['id']}", headers=OWNER).status_code == 204
    assert client.get("/api/social/links", headers=OWNER).json() == []
    r = client.get(f"/api/social/shared/{link['token']}")
    assert r.status_code == 404


def test_cannot_revoke_foreign_link(client):
    link = create_link(client)
    assert client.delete(f"/api/social/links/{link['id']}", headers=MAMA).status_code == 404


def test_links_limit(client):
    for _ in range(MAX_ACTIVE_LINKS):
        create_link(client)
    assert client.post("/api/social/links", headers=OWNER).status_code == 400


def test_unknown_link(client):
    assert client.get("/api/social/shared/no-such-token").status_code == 404


def test_guest_sees_progress(client, fake_plan):
    link = create_link(client)
    data = client.get(f"/api/social/shared/{link['token']}").json()
    assert data["owner_name"] == "Нікіта"
    assert data["progress"]["percent"] == 25
    assert "user_id" not in data["progress"]
    assert data["can_comment"] is False and data["is_owner"] is False
    assert fake_plan == [1]


def test_page_works_when_plan_is_down(client, monkeypatch):
    def plan_down(user_id):
        raise plan_client.PlanServiceError("connection refused")
    monkeypatch.setattr(plan_client, "get_progress", plan_down)

    link = create_link(client)
    r = client.get(f"/api/social/shared/{link['token']}")
    assert r.status_code == 200
    data = r.json()
    assert data["progress"] is None
    assert data["progress_error"]
    assert data["owner_name"] == "Нікіта"


def test_guest_cannot_comment(client, fake_plan):
    link = create_link(client)
    r = client.post(f"/api/social/shared/{link['token']}/comments", json={"text": "Привіт"})
    assert r.status_code == 401


def test_comments_and_delete_rights(client, fake_plan):
    token = create_link(client)["token"]
    url = f"/api/social/shared/{token}/comments"
    mama = client.post(url, json={"text": "Молодець!"}, headers=MAMA).json()
    friend = client.post(url, json={"text": "Тримайся"}, headers=FRIEND).json()
    assert mama["author_name"] == "Мама"

    seen_by_mama = client.get(f"/api/social/shared/{token}", headers=MAMA).json()["comments"]
    assert [c["can_delete"] for c in seen_by_mama] == [True, False]
    seen_by_owner = client.get(f"/api/social/shared/{token}", headers=OWNER).json()
    assert seen_by_owner["is_owner"] is True
    assert all(c["can_delete"] for c in seen_by_owner["comments"])

    assert client.delete(f"/api/social/comments/{friend['id']}", headers=MAMA).status_code == 404
    assert client.delete(f"/api/social/comments/{friend['id']}", headers=OWNER).status_code == 204
    assert client.delete(f"/api/social/comments/{mama['id']}", headers=MAMA).status_code == 204
    assert client.get(f"/api/social/shared/{token}").json()["comments"] == []


def test_empty_comment(client, fake_plan):
    token = create_link(client)["token"]
    url = f"/api/social/shared/{token}/comments"
    assert client.post(url, json={"text": "   "}, headers=MAMA).status_code == 422
    assert client.post(url, json={"text": ""}, headers=MAMA).status_code == 422
    assert client.post(url, json={"text": "x" * 501}, headers=MAMA).status_code == 422


def test_save_event_and_duplicates(client, session_factory):
    assert events.save_event(event()) is True
    assert events.save_event(event()) is False
    assert events.save_event(event(task_id=11, task_title="Практична 2")) is True

    data = client.get("/api/social/achievements", headers=OWNER).json()
    assert data["tasks_done"] == 2
    assert [a["title"] for a in data["feed"]][0] in ("Практична 1", "Практична 2")
    badges = {b["code"]: b["earned"] for b in data["badges"]}
    assert badges["first_task"] is True and badges["first_plan"] is False


def test_plan_completed_badge(client, session_factory):
    events.save_event(event())
    events.save_event(event("plan.completed", tasks=1))
    badges = {b["code"]: b["earned"] for b in
              client.get("/api/social/achievements", headers=OWNER).json()["badges"]}
    assert badges["first_plan"] is True


def test_achievements_are_private(client, session_factory):
    events.save_event(event())
    assert client.get("/api/social/achievements", headers=MAMA).json()["tasks_done"] == 0
    assert client.get("/api/social/achievements").status_code == 401


def test_guest_sees_achievements_by_link(client, session_factory, fake_plan):
    events.save_event(event())
    token = create_link(client)["token"]
    data = client.get(f"/api/social/shared/{token}").json()
    assert data["achievements"]["tasks_done"] == 1


class FakeChannel:
    def __init__(self):
        self.acked, self.nacked = [], []

    def basic_ack(self, tag):
        self.acked.append(tag)

    def basic_nack(self, tag, requeue):
        self.nacked.append((tag, requeue))


def test_consumer_acks_good_message(session_factory):
    channel = FakeChannel()
    body = json.dumps(event(), ensure_ascii=False).encode()
    events.EventConsumer()._on_message(channel, SimpleNamespace(delivery_tag=7), None, body)
    assert channel.acked == [7] and channel.nacked == []


def test_consumer_rejects_broken_message(session_factory):
    channel = FakeChannel()
    consumer = events.EventConsumer()
    consumer._on_message(channel, SimpleNamespace(delivery_tag=1), None, b"not json")
    consumer._on_message(channel, SimpleNamespace(delivery_tag=2), None, b'{"event": "unknown"}')
    assert channel.nacked == [(1, False), (2, False)] and channel.acked == []


def test_consumer_requeues_when_db_fails(session_factory, monkeypatch):
    def db_down(_event):
        raise RuntimeError("database is down")
    monkeypatch.setattr(events, "handle", db_down)
    monkeypatch.setattr(events.time, "sleep", lambda s: None)
    channel = FakeChannel()
    body = json.dumps(event()).encode()
    events.EventConsumer()._on_message(channel, SimpleNamespace(delivery_tag=3), None, body)
    assert channel.nacked == [(3, True)]


def grant(client, email="mama@gmail.com", level="observer", h=OWNER, plan_id=5):
    return client.post(f"/api/social/plans/{plan_id}/access", json={"email": email, "level": level}, headers=h)


def test_grant_change_and_list_access(client, world):
    r = grant(client)
    assert r.status_code == 200 and r.json()["user_name"] == "Мама"
    assert world[-1] == ("access.granted", {"plan_id": 5, "user_id": 2, "level": "observer"})
    assert grant(client, level="commenter").status_code == 200
    people = client.get("/api/social/plans/5/access", headers=OWNER).json()
    assert [(p["user_email"], p["level"]) for p in people] == [("mama@gmail.com", "commenter")]
    mine = client.get("/api/social/shared-with-me", headers=MAMA).json()
    assert [(p["plan_title"], p["owner_name"], p["level"]) for p in mine] == [("Сесія", "Нікіта", "commenter")]


def test_grant_errors(client, world):
    assert grant(client, email="nobody@gmail.com").status_code == 404
    assert grant(client, email="me@gmail.com").status_code == 400
    assert grant(client, level="owner").status_code == 422
    assert grant(client, h=MAMA).status_code == 404
    assert grant(client, plan_id=999).status_code == 404
    assert world == []


def test_only_owner_manages_access(client, world):
    grant(client, level="editor")
    assert client.get("/api/social/plans/5/access", headers=MAMA).status_code == 404
    assert grant(client, email="friend@gmail.com", h=MAMA).status_code == 404


def test_revoke_and_leave(client, world):
    mama, friend = grant(client).json(), grant(client, "friend@gmail.com").json()
    assert client.delete(f"/api/social/access/{mama['id']}", headers=FRIEND).status_code == 404
    assert client.delete(f"/api/social/access/{mama['id']}", headers=OWNER).status_code == 204
    assert world[-1][0] == "access.revoked" and world[-1][1]["user_id"] == 2
    assert client.delete(f"/api/social/access/{friend['id']}", headers=FRIEND).status_code == 204
    assert client.get("/api/social/plans/5/access", headers=OWNER).json() == []


def test_access_not_changed_if_rabbitmq_down(client, world, monkeypatch):
    share = grant(client).json()
    monkeypatch.setattr(events, "publish", lambda key, data: False)
    assert grant(client, "friend@gmail.com").status_code == 503
    assert grant(client, level="editor").status_code == 503
    assert client.delete(f"/api/social/access/{share['id']}", headers=OWNER).status_code == 503
    people = client.get("/api/social/plans/5/access", headers=OWNER).json()
    assert [(p["user_name"], p["level"]) for p in people] == [("Мама", "observer")]


def test_neighbour_services_down(client, world, monkeypatch):
    def auth_down(email):
        raise auth_client.AuthServiceError("down")

    def plan_down(plan_id):
        raise plan_client.PlanServiceError("down")
    monkeypatch.setattr(auth_client, "find_user", auth_down)
    assert grant(client).status_code == 503
    monkeypatch.setattr(plan_client, "get_plan", plan_down)
    assert grant(client).status_code == 503


def say(client, text, h, plan_id=5):
    return client.post(f"/api/social/plans/{plan_id}/messages", json={"text": text}, headers=h)


def test_who_can_write(client, world):
    grant(client, "mama@gmail.com", "observer")
    grant(client, "friend@gmail.com", "commenter")
    assert say(client, "Привіт", OWNER).status_code == 201
    assert say(client, "Привіт", FRIEND).status_code == 201
    assert say(client, "Привіт", MAMA).status_code == 403
    assert say(client, "Привіт", headers(9, "Чужий")).status_code == 404
    assert say(client, "   ", OWNER).status_code == 422
    seen = client.get("/api/social/plans/5/messages", headers=MAMA).json()
    assert [m["author_name"] for m in seen] == ["Нікіта", "Друг"]


def test_delete_message_rights(client, world):
    grant(client, "mama@gmail.com", "commenter")
    grant(client, "friend@gmail.com", "commenter")
    mama, friend = say(client, "1", MAMA).json(), say(client, "2", FRIEND).json()
    assert client.delete(f"/api/social/messages/{friend['id']}", headers=MAMA).status_code == 403
    assert client.delete(f"/api/social/messages/{mama['id']}", headers=MAMA).status_code == 204
    assert client.delete(f"/api/social/messages/{friend['id']}", headers=OWNER).status_code == 204


def test_live_updates(client, world):
    share = grant(client, level="commenter").json()
    sent = set()
    assert live.poll(5, 2, False, sent) == {"level": "commenter", "messages": [], "deleted": []}
    message = say(client, "Як справи?", OWNER).json()
    update = live.poll(5, 2, False, sent)
    assert [m["text"] for m in update["messages"]] == ["Як справи?"]
    assert live.poll(5, 2, False, sent)["messages"] == []
    client.delete(f"/api/social/messages/{message['id']}", headers=OWNER)
    assert live.poll(5, 2, False, sent)["deleted"] == [message["id"]]
    grant(client, level="editor")
    assert live.poll(5, 2, False, sent)["level"] == "editor"
    client.delete(f"/api/social/access/{share['id']}", headers=OWNER)
    assert live.poll(5, 2, False, sent) is None


def test_stream_needs_access(client, world):
    assert client.get("/api/social/plans/5/stream").status_code == 401
    assert client.get("/api/social/plans/5/stream", headers=MAMA).status_code == 404


def change(event_id="e1", **overrides):
    return {"id": event_id, "event": "plan.changed", "plan_id": 5, "plan_title": "Сесія 2.0",
            "user_id": 3, "user_name": "Друг", "text": "додано «Лекція»", **overrides}


def test_plan_change_appears_in_discussion(client, world):
    assert events.handle(change()) is False
    grant(client, "friend@gmail.com", "editor")
    assert events.handle(change()) is True
    assert events.handle(change()) is False
    seen = client.get("/api/social/plans/5/messages", headers=OWNER).json()
    assert [(m["kind"], m["author_name"], m["text"]) for m in seen] == [("change", "Друг", "додано «Лекція»")]
    assert seen[0]["can_delete"] is False
    assert client.get("/api/social/shared-with-me", headers=FRIEND).json()[0]["plan_title"] == "Сесія 2.0"


def test_plan_deleted(client, world):
    grant(client)
    say(client, "Привіт", OWNER)
    events.handle({"event": "plan.deleted", "plan_id": 5})
    assert client.get("/api/social/shared-with-me", headers=MAMA).json() == []
    assert client.get("/api/social/plans/5/messages", headers=OWNER).json() == []


def test_user_renamed(client, world, fake_plan):
    link = create_link(client)
    grant(client)
    events.handle({"event": "user.updated", "user_id": 1, "name": "Микита"})
    assert client.get("/api/social/shared-with-me", headers=MAMA).json()[0]["owner_name"] == "Микита"
    assert client.get(f"/api/social/shared/{link['token']}").json()["owner_name"] == "Микита"


def test_user_deleted(client, world, fake_plan):
    link = create_link(client)
    client.post(f"/api/social/shared/{link['token']}/comments", json={"text": "Молодець!"}, headers=MAMA)
    grant(client, level="commenter")
    say(client, "Від мами", MAMA)
    events.handle({"event": "user.deleted", "user_id": 2})
    assert client.get("/api/social/plans/5/access", headers=OWNER).json() == []
    assert client.get("/api/social/plans/5/messages", headers=OWNER).json() == []
    assert client.get(f"/api/social/shared/{link['token']}").json()["comments"] == []
    events.handle({"event": "user.deleted", "user_id": 1})
    assert client.get(f"/api/social/shared/{link['token']}").status_code == 404
