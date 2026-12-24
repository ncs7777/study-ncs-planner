import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app import events
from tests.conftest import headers

ME = headers(1, "Нікіта")
OTHER = headers(2, "Артем")


def day(days=0, hour=10, minute=0) -> datetime:
    base = datetime.now() + timedelta(days=days)
    return base.replace(hour=hour, minute=minute, second=0, microsecond=0)


def create_plan(client, title="Сесія зима 2026", h=ME):
    r = client.post("/api/plans/", json={"title": title}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def add_task(client, plan_id, title="Лекція 1", kind="lecture", at=None, h=ME, **extra):
    body = {"title": title, "kind": kind, "starts_at": (at or day(1)).isoformat(), **extra}
    r = client.post(f"/api/plans/{plan_id}/tasks", json=body, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def patch_task(client, task_id, h=ME, **body):
    return client.patch(f"/api/plans/tasks/{task_id}", json=body, headers=h)


def set_done(client, task_id, done=True, h=ME):
    return patch_task(client, task_id, h, is_done=done)


def access_event(plan_id, level="observer", user_id=2, at=None, kind="access.granted"):
    at = at or datetime.now(timezone.utc)
    return {"id": "x", "event": kind, "occurred_at": at.isoformat(),
            "plan_id": plan_id, "user_id": user_id, "level": level}


def share(plan_id, level, user_id=2):
    assert events.handle(access_event(plan_id, level, user_id)) is True


def keys(published):
    return [k for k, _ in published]


def test_health_when_rabbitmq_down(client, monkeypatch):
    monkeypatch.setattr("app.main.rabbitmq_is_alive", lambda: False)
    data = client.get("/api/plans/health").json()
    assert data["status"] == "ok"
    assert data["rabbitmq"] == "down"
    assert data["pod"]


def test_metrics_endpoint(client, published):
    plan = create_plan(client)
    set_done(client, add_task(client, plan["id"])["id"])
    text = client.get("/metrics").text
    assert "http_requests_total" in text
    assert "planner_tasks_completed_total" in text


def test_requires_token(client):
    assert client.get("/api/plans/").status_code == 401
    assert client.post("/api/plans/", json={"title": "x"}).status_code == 401
    assert client.get("/api/plans/", headers={"Authorization": "Bearer fake"}).status_code == 401


def test_create_and_list_plans(client):
    create_plan(client, "План 1")
    create_plan(client, "План 2")
    create_plan(client, "Чужий план", h=OTHER)
    plans = client.get("/api/plans/", headers=ME).json()
    assert [p["title"] for p in plans] == ["План 1", "План 2"]
    assert plans[0]["percent"] == 0 and plans[0]["tasks"] == []
    assert plans[0]["access"] == "owner" and plans[0]["owner_name"] == "Нікіта"


def test_plan_validation(client):
    assert client.post("/api/plans/", json={"title": "  "}, headers=ME).status_code == 422
    assert client.post("/api/plans/", json={"title": "x" * 151}, headers=ME).status_code == 422


def test_update_plan(client, published):
    plan = create_plan(client)
    r = client.patch(f"/api/plans/{plan['id']}", json={"title": "Нова назва", "description": "опис"}, headers=ME)
    assert r.status_code == 200
    assert r.json()["title"] == "Нова назва" and r.json()["description"] == "опис"
    assert keys(published) == ["plan.changed"]


def test_foreign_plan_is_hidden(client):
    plan = create_plan(client)
    url = f"/api/plans/{plan['id']}"
    assert client.get(url, headers=OTHER).status_code == 404
    assert client.patch(url, json={"title": "x"}, headers=OTHER).status_code == 404
    assert client.delete(url, headers=OTHER).status_code == 404
    task = {"title": "x", "kind": "exam", "starts_at": day(1).isoformat()}
    assert client.post(f"{url}/tasks", json=task, headers=OTHER).status_code == 404


def test_delete_plan_removes_tasks(client, published):
    plan = create_plan(client)
    add_task(client, plan["id"])
    published.clear()
    assert client.delete(f"/api/plans/{plan['id']}", headers=ME).status_code == 204
    assert client.get(f"/api/plans/{plan['id']}", headers=ME).status_code == 404
    assert client.get("/api/plans/progress", headers=ME).json()["total_tasks"] == 0
    assert published == [("plan.deleted", {"plan_id": plan["id"]})]


def test_sessions_have_duration_and_events_do_not(client, published):
    plan = create_plan(client)
    for kind in ("lecture", "practice", "reading", "exam_prep", "self_study"):
        task = add_task(client, plan["id"], kind=kind, at=day(1, 10))
        assert task["duration_min"] and task["ends_at"]
    for kind in ("deadline", "exam", "test"):
        task = add_task(client, plan["id"], kind=kind, duration_min=60)
        assert task["duration_min"] is None and task["ends_at"] is None


def test_task_validation(client):
    plan = create_plan(client)
    url = f"/api/plans/{plan['id']}/tasks"
    good = {"title": "x", "kind": "lecture", "starts_at": day(1).isoformat()}
    for bad in ({"kind": "party"}, {"title": " "}, {"starts_at": None}, {"duration_min": 4}, {"duration_min": 481}):
        assert client.post(url, json={**good, **bad}, headers=ME).status_code == 422, bad


def test_edit_task(client, published):
    plan = create_plan(client)
    task = add_task(client, plan["id"], at=day(1, 10), notes="ауд. 285")
    r = patch_task(client, task["id"], starts_at=day(2, 12).isoformat(), duration_min=45)
    assert r.json()["starts_at"] == day(2, 12).isoformat()
    assert r.json()["ends_at"] == day(2, 12, 45).isoformat()
    assert r.json()["notes"] == "ауд. 285"
    r = patch_task(client, task["id"], kind="exam", notes=None)
    assert r.json()["duration_min"] is None and r.json()["notes"] is None
    r = patch_task(client, task["id"], kind="lecture")
    assert r.json()["duration_min"] == 90


def test_foreign_task_is_hidden(client, published):
    plan = create_plan(client)
    task = add_task(client, plan["id"])
    published.clear()
    assert set_done(client, task["id"], h=OTHER).status_code == 404
    assert client.delete(f"/api/plans/tasks/{task['id']}", headers=OTHER).status_code == 404
    assert published == []


def get_schedule(client, d_from, d_to, h=ME, shared=False):
    params = {"from": d_from.date().isoformat(), "to": d_to.date().isoformat(), "shared": shared}
    return client.get("/api/plans/schedule", params=params, headers=h)


def test_schedule_for_period(client, published):
    a, b = create_plan(client, "А"), create_plan(client, "Б")
    add_task(client, a["id"], "Пізня", at=day(1, 18))
    add_task(client, b["id"], "Рання", at=day(1, 8))
    add_task(client, a["id"], "Останній день", at=day(3, 23, 59))
    add_task(client, a["id"], "Поза періодом", at=day(4, 0))
    items = get_schedule(client, day(1), day(3)).json()
    assert [(i["title"], i["plan_title"]) for i in items] == [("Рання", "Б"), ("Пізня", "А"), ("Останній день", "А")]


def test_schedule_period_limits(client):
    assert get_schedule(client, day(3), day(1)).status_code == 400
    assert get_schedule(client, day(0), day(100)).status_code == 400
    assert client.get("/api/plans/schedule", headers=ME).status_code == 422


def test_time_settings(client, published):
    default = {s["kind"]: s for s in client.get("/api/plans/settings", headers=ME).json()}
    assert len(default) == 5 and default["lecture"]["duration_min"] == 90

    mine = [{"kind": "lecture", "duration_min": 80, "break_min": 20}]
    for _ in range(2):
        saved = {s["kind"]: s for s in client.put("/api/plans/settings", json=mine, headers=ME).json()}
    assert saved["lecture"]["duration_min"] == 80 and saved["reading"]["duration_min"] == 45

    plan = create_plan(client)
    assert add_task(client, plan["id"], kind="lecture")["duration_min"] == 80
    assert add_task(client, plan["id"], kind="lecture", duration_min=30)["duration_min"] == 30
    theirs = client.get("/api/plans/settings", headers=OTHER).json()
    assert theirs[0]["duration_min"] == 90

    bad = [{"kind": "lecture", "duration_min": 0, "break_min": 0}]
    assert client.put("/api/plans/settings", json=bad, headers=ME).status_code == 422


def test_conflicts_warn_but_do_not_block(client, published):
    plan = create_plan(client)
    first = add_task(client, plan["id"], "Лекція А", at=day(1, 10))
    assert first["conflicts"] == []
    assert "Лекція А" in add_task(client, plan["id"], "Накладка", at=day(1, 11))["conflicts"][0]
    other = create_plan(client, "Інший")
    add_task(client, other["id"], "Лекція Б", at=day(1, 10))
    assert len(add_task(client, other["id"], at=day(1, 11, 35))["conflicts"]) == 1
    assert add_task(client, other["id"], at=day(2, 11, 40))["conflicts"] == []
    assert add_task(client, other["id"], kind="exam", at=day(1, 10))["conflicts"] == []


def test_observer_can_only_read(client, published):
    plan = create_plan(client)
    task = add_task(client, plan["id"], notes="особисте")
    share(plan["id"], "observer")
    data = client.get(f"/api/plans/{plan['id']}", headers=OTHER).json()
    assert data["access"] == "observer" and data["owner_name"] == "Нікіта"
    assert data["tasks"][0]["notes"] is None
    assert set_done(client, task["id"], h=OTHER).status_code == 403
    assert client.delete(f"/api/plans/tasks/{task['id']}", headers=OTHER).status_code == 403
    assert client.delete(f"/api/plans/{plan['id']}", headers=OTHER).status_code == 403


def test_commenter_cannot_edit(client, published):
    plan = create_plan(client)
    task = add_task(client, plan["id"])
    share(plan["id"], "commenter")
    assert client.get(f"/api/plans/{plan['id']}", headers=OTHER).status_code == 200
    assert patch_task(client, task["id"], OTHER, title="x").status_code == 403


def test_editor_edits_tasks_but_not_plan(client, published):
    plan = create_plan(client)
    share(plan["id"], "editor")
    task = add_task(client, plan["id"], "Від Артема", h=OTHER, notes="разом")
    assert task["updated_by"] == "Артем"
    published.clear()
    assert set_done(client, task["id"], h=OTHER).status_code == 200
    done = dict(published)["task.completed"]
    assert done["user_id"] == 1 and done["user_name"] == "Нікіта"
    assert dict(published)["plan.changed"]["user_name"] == "Артем"
    assert client.patch(f"/api/plans/{plan['id']}", json={"title": "x"}, headers=OTHER).status_code == 403
    assert client.delete(f"/api/plans/{plan['id']}", headers=OTHER).status_code == 403


def test_shared_plans_list_and_schedule(client, published):
    plan = create_plan(client)
    add_task(client, plan["id"], at=day(1))
    share(plan["id"], "editor")
    assert client.get("/api/plans/", headers=OTHER).json() == []
    shared = client.get("/api/plans/shared", headers=OTHER).json()
    assert [(p["title"], p["access"]) for p in shared] == [("Сесія зима 2026", "editor")]
    assert get_schedule(client, day(0), day(2), OTHER).json() == []
    assert len(get_schedule(client, day(0), day(2), OTHER, shared=True).json()) == 1


def test_revoked_access(client, published):
    plan = create_plan(client)
    share(plan["id"], "editor")
    assert events.handle(access_event(plan["id"], kind="access.revoked")) is True
    assert client.get(f"/api/plans/{plan['id']}", headers=OTHER).status_code == 404
    assert client.get("/api/plans/shared", headers=OTHER).json() == []
    share(plan["id"], "observer")
    assert client.get(f"/api/plans/{plan['id']}", headers=OTHER).status_code == 200


def test_old_access_event_is_ignored(client):
    plan = create_plan(client)
    now = datetime.now(timezone.utc)
    assert events.handle(access_event(plan["id"], at=now, kind="access.revoked")) is True
    assert events.handle(access_event(plan["id"], "editor", at=now - timedelta(seconds=5))) is False
    assert client.get(f"/api/plans/{plan['id']}", headers=OTHER).status_code == 404


def test_user_renamed(client):
    plan = create_plan(client)
    events.handle({"event": "user.updated", "user_id": 1, "name": "Микита"})
    assert client.get(f"/api/plans/{plan['id']}", headers=ME).json()["owner_name"] == "Микита"


def test_user_deleted(client, published):
    mine, theirs = create_plan(client), create_plan(client, "Артема", h=OTHER)
    add_task(client, mine["id"])
    share(theirs["id"], "editor", user_id=1)
    published.clear()
    events.handle({"event": "user.deleted", "user_id": 1})
    assert client.get("/api/plans/", headers=ME).json() == []
    assert client.get("/api/plans/shared", headers=ME).json() == []
    assert len(client.get("/api/plans/", headers=OTHER).json()) == 1
    assert published == [("plan.deleted", {"plan_id": mine["id"]})]


def completed(published):
    return [(k, d) for k, d in published if k.endswith(".completed")]


def test_task_completed_event(client, published):
    plan = create_plan(client)
    task = add_task(client, plan["id"], "Практична 1", kind="deadline")
    add_task(client, plan["id"], "Іспит", kind="exam")
    set_done(client, task["id"])
    assert len(completed(published)) == 1
    key, data = completed(published)[0]
    assert key == "task.completed"
    assert data["user_id"] == 1 and data["user_name"] == "Нікіта"
    assert data["task_title"] == "Практична 1" and data["plan_title"] == "Сесія зима 2026"


def test_no_event_on_repeat_or_uncheck(client, published):
    plan = create_plan(client)
    task = add_task(client, plan["id"])
    add_task(client, plan["id"], "Друга")
    set_done(client, task["id"])
    set_done(client, task["id"])
    set_done(client, task["id"], False)
    assert keys(completed(published)) == ["task.completed"]


def test_plan_completed_event(client, published):
    plan = create_plan(client)
    t1 = add_task(client, plan["id"], "Перша")
    t2 = add_task(client, plan["id"], "Друга")
    set_done(client, t1["id"])
    set_done(client, t2["id"])
    done = completed(published)
    assert keys(done) == ["task.completed", "task.completed", "plan.completed"]
    assert done[-1][1]["tasks"] == 2


def test_task_saved_even_if_rabbitmq_down(client):
    assert events.publish("task.completed", {"user_id": 1}) is False
    plan = create_plan(client)
    task = add_task(client, plan["id"])
    r = set_done(client, task["id"])
    assert r.status_code == 200 and r.json()["is_done"] is True


class FakeChannel:
    def __init__(self):
        self.acked, self.nacked = [], []

    def basic_ack(self, tag):
        self.acked.append(tag)

    def basic_nack(self, tag, requeue):
        self.nacked.append((tag, requeue))


def test_consumer_ack_and_reject(client):
    channel, consumer = FakeChannel(), events.EventConsumer()
    good = json.dumps(access_event(1, "editor")).encode()
    consumer._on_message(channel, SimpleNamespace(delivery_tag=1), None, good)
    consumer._on_message(channel, SimpleNamespace(delivery_tag=2), None, b"not json")
    consumer._on_message(channel, SimpleNamespace(delivery_tag=3), None, b'{"event": "unknown"}')
    assert channel.acked == [1] and channel.nacked == [(2, False), (3, False)]


def test_progress(client, published):
    p1 = create_plan(client, "План А")
    done_task = add_task(client, p1["id"], "Виконана", kind="deadline", at=day(1))
    add_task(client, p1["id"], "Прострочена", kind="deadline", at=day(-5))
    add_task(client, p1["id"], "Наступна", kind="exam", at=day(7))
    p2 = create_plan(client, "План Б")
    add_task(client, p2["id"], "Лекція", at=day(2))
    set_done(client, done_task["id"])

    data = client.get("/api/plans/progress", headers=ME).json()
    assert (data["plans"], data["total_tasks"], data["done_tasks"], data["percent"]) == (2, 4, 1, 25)
    assert data["next_deadline"] == day(7).date().isoformat()
    assert [(p["title"], p["percent"]) for p in data["by_plan"]] == [("План А", 33), ("План Б", 0)]


def test_internal_addresses_for_social(client):
    plan = create_plan(client)
    data = client.get("/internal/progress/1").json()
    assert data["user_id"] == 1 and data["plans"] == 1
    assert client.get("/internal/progress/999").json()["plans"] == 0
    info = client.get(f"/internal/plans/{plan['id']}").json()
    assert info == {"id": plan["id"], "title": "Сесія зима 2026", "owner_id": 1, "owner_name": "Нікіта"}
    assert client.get("/internal/plans/999").status_code == 404
