"""API 契约与前后端联调测试（真实 FastAPI + TestClient）。"""

from __future__ import annotations

from conftest import uid


def test_health_contract(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    d = r.json()
    assert d["app_name"] == "拾光家"
    assert d["status"] == "ok" and d["mode"] == "scripted" and d["llm_ready"] is True
    assert d["database"]["connected"] is True
    assert d["database"]["vector_extension"] == "1.0.0"
    assert d["database"]["chunk_count"] == 80
    assert d["database"]["metadata_type"] == "jsonb"
    assert d["database"]["memory_count"] >= 10
    assert d["memory"]["checkpointer"] == "postgres"
    assert d["memory"]["long_term"] == "postgres"
    assert d["memory"]["short_term_ready"] is True and d["memory"]["long_term_ready"] is True
    assert d["rag"]["coarse_k"] == 20 and d["rag"]["top_n"] == 5
    assert "bge-base-zh-v1.5" in d["rag"]["embedding_model"]
    assert "bge-reranker-v2-m3" in d["rag"]["reranker_model"]
    assert d["awareness"]["callback_logging"] is True or d["mode"] == "scripted"


def test_cors_allows_nuxt_origin(client):
    r = client.get("/api/health", headers={"Origin": "http://localhost:3000"})
    assert r.status_code == 200
    assert r.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_members_and_home_contract(client):
    m = client.get("/api/members").json()
    assert m["family_name"] == "张先生一家"
    assert len(m["members"]) == 5
    assert [x["id"] for x in m["members"]] == ["dad", "mom", "child", "grandpa", "grandma"]
    assert all("thread_id" in x and "avatar" in x and "color" in x for x in m["members"])

    r = client.get("/api/home")
    assert r.status_code == 200
    h = r.json()
    assert h["greeting"].endswith("张先生") and "星期" in h["date_label"]
    assert h["stats"]["members"] == 5
    assert h["stats"]["chunks"] == 80
    assert h["stats"]["sections"] == 28
    assert h["stats"]["memories"] >= 10
    assert h["today_weather"]["city"] == "石家庄" and h["today_weather"]["icon"] in {"sunny", "cloudy", "rain", "snow"}
    assert len(h["members"]) == 5
    assert len(h["quick_prompts"]) == 6
    assert len(h["upcoming"]) >= 4
    assert len(h["today_schedule"]) >= 4
    assert all("time" in x and "title" in x and x["status"] in {"done", "todo"} for x in h["today_schedule"])
    slots = [(x["time"], x.get("member_id")) for x in h["today_schedule"]]
    assert len(slots) == len(set(slots)), "今日安排不应出现同一成员同一时间的重复事项"
    assert all("date" in x and "days_left" in x and "urgency" in x for x in h["upcoming"])
    assert len(h["recent_notes"]) >= 1
    assert all({"member_id", "role", "content", "updated_at"} <= set(x) for x in h["recent_notes"])


def test_tools_contract(client):
    d = client.get("/api/tools").json()
    names = [t["name"] for t in d["tools"]]
    assert len(names) == 9
    for required in (
        "get_today",
        "get_weather",
        "send_reminder_email",
        "get_family_member",
        "get_member_email",
        "search_family_handbook",
        "manage_memory",
        "search_memory",
    ):
        assert required in names
    assert all(t["label"] and t["description"] for t in d["tools"])


def test_memory_endpoint(client):
    r = client.get("/api/memory/dad")
    assert r.status_code == 200
    d = r.json()
    assert d["member"]["id"] == "dad"
    assert d["namespace"] == ["family_profiles", "dad"]
    assert d["count"] == len(d["profile"]) >= 2
    assert all("content" in x and x["content"] for x in d["profile"])
    assert client.get("/api/memory/unknown").status_code == 404


def test_chat_history_roundtrip(client):
    thread = uid("api-hello")
    r = client.post("/api/chat", json={"message": "你好", "member_id": "dad", "thread_id": thread})
    assert r.status_code == 200
    d = r.json()
    for key in ("thread_id", "member_id", "answer", "tool_calls", "sources", "latency_ms", "mode", "model"):
        assert key in d
    assert d["thread_id"] == thread and d["member_id"] == "dad"
    assert "拾光家" in d["answer"]
    assert d["tool_calls"] == [] and d["sources"] == []
    assert d["mode"] == "scripted" and d["injection_suspected"] is False

    h = client.get("/api/chat/history", params={"thread_id": thread, "member_id": "dad"})
    assert h.status_code == 200
    hd = h.json()
    assert hd["thread_id"] == thread and hd["member_id"] == "dad"
    assert [x["role"] for x in hd["messages"]] == ["user", "assistant"]
    assert hd["messages"][0]["content"] == "你好"
    assert "拾光家" in hd["messages"][1]["content"]


def test_chat_validation_and_errors(client):
    assert client.post("/api/chat", json={"message": "   ", "member_id": "dad"}).status_code == 422
    assert client.post("/api/chat", json={"message": "hi", "member_id": "nobody"}).status_code == 404
    assert client.post("/api/chat", json={"message": "hi", "member_id": "dad", "thread_id": "bad thread!"}).status_code == 422
    assert client.post("/api/chat", json={"message": "hi"}).status_code == 422
    assert client.post("/api/rag/ask", json={"question": "  "}).status_code == 422
    empty = client.get("/api/chat/history", params={"thread_id": uid("no-such-thread"), "member_id": "dad"})
    assert empty.status_code == 200 and empty.json()["messages"] == []
    assert client.get("/api/chat/history", params={"thread_id": "x", "member_id": "nobody"}).status_code == 404


def test_rag_ask_http_contract(client):
    r = client.post("/api/rag/ask", json={"question": "张爷爷的降压药怎么吃？"})
    assert r.status_code == 200
    d = r.json()
    assert d["fallback"] is False and d["grounded"] is True
    assert "苯磺酸氨氯地平" in d["answer"]
    assert len(d["coarse"]) == 20 and len(d["rerank"]) == 5 and len(d["sources"]) == 5
    assert d["mode"] == "scripted" and d["injection_suspected"] is False
    for key in ("embed", "coarse", "rerank", "generate", "total"):
        assert key in d["timings_ms"]

    r2 = client.post("/api/rag/ask", json={"question": "我家猫叫什么名字？"})
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["fallback"] is True and d2["answer"] == "家庭资料库中没有相关内容"
    assert d2["sources"] == [] and len(d2["coarse"]) == 20 and len(d2["rerank"]) == 5

    o = client.get("/api/rag/overview").json()
    assert o["chunk_count"] == 80 and o["chapter_count"] == 12 and o["section_count"] == 28


def test_chat_rag_http_sources(client):
    thread = uid("api-rag")
    r = client.post("/api/chat", json={"message": "奶奶的降糖药怎么吃？她有什么药物过敏？", "member_id": "grandma", "thread_id": thread})
    assert r.status_code == 200
    d = r.json()
    assert [c["name"] for c in d["tool_calls"]] == ["search_family_handbook"]
    assert d["tool_calls"][0]["status"] == "success"
    assert "二甲双胍" in d["answer"] and "青霉素" in d["answer"]
    assert len(d["sources"]) == 5
    assert d["sources"][0]["index"] == 1 and d["sources"][0]["rerank_score"] >= 0.5
