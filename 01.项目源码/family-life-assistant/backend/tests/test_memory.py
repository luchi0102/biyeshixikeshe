"""记忆测试：短记忆 / thread 隔离 / PostgresSaver 持久化 / 长期画像 namespace。"""

from __future__ import annotations

from conftest import uid

from app.agent.runtime import AppState
from app.persistence import profile_namespace
from langgraph.checkpoint.memory import InMemorySaver


def _cleanup_memories(state, member_id: str, keyword: str) -> None:
    store = state.persistence.store
    ns = profile_namespace(member_id)
    for item in store.search(ns, limit=100):
        value = item.value if isinstance(item.value, dict) else {}
        if keyword in str(value.get("content", "")):
            store.delete(ns, item.key)


def test_weather_followup_uses_short_term_memory(state):
    thread = uid("short-weather")
    r1 = state.chat("明天石家庄天气怎么样？要不要带伞？", "dad", thread)
    assert r1["tool_calls"][0]["name"] == "get_weather"
    assert r1["tool_calls"][0]["arguments"]["date_offset"] == 1
    assert "建议带伞" in r1["answer"]  # mock 的明天是雨天
    r2 = state.chat("那后天呢？", "dad", thread)
    assert r2["tool_calls"] and r2["tool_calls"][0]["name"] == "get_weather"
    args = r2["tool_calls"][0]["arguments"]
    assert args["city"] == "石家庄", "追问未出现城市，应从上一轮短记忆继承"
    assert args["date_offset"] == 2
    assert "后天" in r2["answer"] and "中雨" in r2["answer"]
    # 历史里 2 轮完整对话 + 工具结果
    h = state.history(thread, "dad")
    assert [m["role"] for m in h["messages"]] == ["user", "assistant", "user", "assistant"]
    assert h["messages"][1]["tool_calls"][0]["name"] == "get_weather"
    assert h["messages"][1]["tool_calls"][0]["result"]
    assert h["messages"][1]["tool_calls"][0]["status"] == "success"


def test_short_term_memory_is_isolated_by_thread_id(state):
    thread_a = uid("thread-a")
    thread_b = uid("thread-b")
    r1 = state.chat("记一下，我今天下午四点要去接小雨。", "dad", thread_a)
    assert "这次对话" in r1["answer"]
    r2 = state.chat("我几点要去接小雨？", "dad", thread_a)
    assert "下午四点" in r2["answer"]
    # 同一成员的新 thread：短记忆不共享
    r3 = state.chat("我几点要去接小雨？", "dad", thread_b)
    assert "下午四点" not in r3["answer"]
    assert "还没听你提过" in r3["answer"]
    assert state.history(thread_b, "dad")["messages"][-1]["content"] == r3["answer"]


def test_long_memory_new_thread_and_namespace_isolation(state):
    marker = "酸面包"
    thread_add = uid("profile-add")
    thread_new = uid("profile-new")
    thread_mom = uid("profile-mom")
    try:
        r1 = state.chat("记住：爸爸最近在学做酸面包，喜欢天然酵母。", "dad", thread_add)
        assert r1["tool_calls"][0]["name"] == "manage_memory"
        assert r1["tool_calls"][0]["status"] == "success"
        assert "长期画像" in r1["answer"]
        # 同一成员的新 thread（短记忆为空）仍能检索出长期画像
        r2 = state.chat("我最近在学什么？", "dad", thread_new)
        assert r2["tool_calls"][0]["name"] == "search_memory"
        assert marker in r2["answer"]
        # 不同成员 namespace 隔离：妈妈看不到爸爸的画像
        r3 = state.chat("我最近在学什么？", "mom", thread_mom)
        assert r3["tool_calls"][0]["name"] == "search_memory"
        assert marker not in r3["answer"]
        # 画像特征追问：不能因为问法是“喝咖啡吗”就落到资料库固定拒答
        r_add2 = state.chat("记住：爸爸不喝咖啡。", "dad", thread_add)
        assert r_add2["tool_calls"][0]["name"] == "manage_memory"
        r_coffee = state.chat("我喝咖啡吗？", "dad", thread_new)
        assert r_coffee["tool_calls"][0]["name"] == "search_memory"
        assert "不喝咖啡" in r_coffee["answer"]
        # 画像总览要包含第 4 条之后的新画像，不能只截前 3 条
        r_profile = state.chat("我的长期画像里有什么？", "dad", thread_new)
        assert "不喝咖啡" in r_profile["answer"] and marker in r_profile["answer"]
        # 其他成员不能直接读取爸爸画像：应提示切换，而不是误走资料库拒答
        r_cross = state.chat("爸爸喝咖啡吗？", "mom", thread_mom)
        assert "按成员" in r_cross["answer"] and "不喝咖啡" not in r_cross["answer"]
        dad = state.memory_profile("dad")
        mom = state.memory_profile("mom")
        assert dad["namespace"] == ["family_profiles", "dad"]
        assert mom["namespace"] == ["family_profiles", "mom"]
        assert any(marker in x["content"] for x in dad["profile"])
        assert not any(marker in x["content"] for x in mom["profile"])
    finally:
        _cleanup_memories(state, "dad", marker)
        _cleanup_memories(state, "dad", "不喝咖啡")


def test_seeded_long_term_profiles_exist(state):
    for member_id in ("dad", "mom", "child", "grandpa", "grandma"):
        p = state.memory_profile(member_id)
        assert p["count"] >= 2, f"{member_id} 初始画像不足 2 条"
        assert p["namespace"] == ["family_profiles", member_id]


def test_postgres_saver_persists_across_restart(settings):
    """关闭并重建整个 AppState（等价重启后端），同一 thread 仍记得上轮对话。"""
    s = settings.model_copy(update={"weather_mode": "mock", "callback_logging": False})
    thread = uid("persist")
    first = AppState(s)
    first.initialize()
    try:
        assert first.persistence.checkpointer_kind == "postgres"
        r = first.chat("记一下，我今天下午四点要去接小雨。", "dad", thread)
        assert "这次对话" in r["answer"]
    finally:
        first.close()

    second = AppState(s)
    second.initialize()
    try:
        h = second.history(thread, "dad")
        assert len(h["messages"]) == 2
        r2 = second.chat("我几点要去接小雨？", "dad", thread)
        assert "下午四点" in r2["answer"], "重启后应从 PostgresSaver 恢复历史"
        assert r2["tool_calls"] == []
    finally:
        second.close()


def test_inmemory_saver_short_term_mode(settings):
    """CHECKPOINTER_BACKEND=memory 时使用 InMemorySaver；进程内 short-term 仍按 thread 隔离。"""
    s = settings.model_copy(
        update={
            "checkpointer_backend": "memory",
            "long_term_backend": "memory",
            "weather_mode": "mock",
            "callback_logging": False,
        }
    )
    mem = AppState(s)
    mem.initialize()
    try:
        assert isinstance(mem.persistence.checkpointer, InMemorySaver)
        assert mem.persistence.checkpointer_kind == "memory"
        t1, t2 = uid("mem-a"), uid("mem-b")
        mem.chat("记一下，我今天下午四点要去接小雨。", "dad", t1)
        a = mem.chat("我几点要去接小雨？", "dad", t1)
        assert "下午四点" in a["answer"]
        b = mem.chat("我几点要去接小雨？", "dad", t2)
        assert "下午四点" not in b["answer"]
        # 进程内短记忆不会写入 Postgres 的 thread；因此数据库查询为空
        assert mem.history(t1, "dad")["messages"][0]["content"].startswith("记一下")
    finally:
        mem.close()
