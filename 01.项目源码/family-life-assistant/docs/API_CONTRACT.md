# 拾光家 · 前后端 API 契约（v1.0）

后端：FastAPI，默认 `http://127.0.0.1:8000`。所有接口返回 UTF-8 JSON，时间使用 ISO 8601（Asia/Shanghai）。
前端默认通过 `NUXT_PUBLIC_API_BASE`（默认 `http://127.0.0.1:8000`）访问后端；FastAPI 已允许 `http://localhost:3000`、`http://127.0.0.1:3000` CORS。
`mode` 字段为 `openai`（真实大模型）或 `scripted`（无 Key 的离线演示与自动化测试）；前端在 `scripted` 时展示清晰的「离线演示模式」提示。

## 1. `GET /api/health`

```json
{
  "status": "ok",
  "app_name": "拾光家",
  "version": "1.0.0",
  "mode": "scripted",
  "model": "scripted-family-assistant",
  "llm_ready": true,
  "database": {
    "connected": true,
    "kind": "postgresql",
    "vector_extension": "1.0.0",
    "chunk_count": 80,
    "memory_count": 10
  },
  "memory": {
    "checkpointer": "postgres",
    "long_term": "postgres",
    "short_term_ready": true,
    "long_term_ready": true
  },
  "rag": {
    "embedding_model": "BAAI/bge-base-zh-v1.5",
    "reranker_model": "BAAI/bge-reranker-v2-m3",
    "coarse_k": 20,
    "top_n": 5
  },
  "awareness": {
    "mcp_enabled": false,
    "search_enabled": true,
    "callback_logging": true
  },
  "datetime": "2026-12-28T15:20:00+08:00"
}
```

## 2. `GET /api/members`

```json
{
  "family_name": "张先生一家",
  "members": [
    {
      "id": "dad",
      "role": "爸爸",
      "name": "张明远",
      "avatar": "张",
      "color": "#D86F45",
      "tagline": "不吃辣，周末爱晨跑",
      "thread_id": "dad",
      "email": "zhang.mingyuan@example.com",
      "profile_count": 2
    }
  ]
}
```

固定成员 id：`dad` / `mom` / `child` / `grandpa` / `grandma`。`avatar` 为 1 个汉字，`color` 为主题色。

## 3. `GET /api/home`

```json
{
  "greeting": "下午好，张先生",
  "date_label": "2026年12月28日 · 星期一",
  "date_iso": "2026-12-28",
  "family_name": "张先生一家",
  "today_weather": {
    "city": "石家庄",
    "condition": "晴",
    "temp_low": -3,
    "temp_high": 6,
    "advice": "早晚温差大，出门加一件外套",
    "icon": "sunny"
  },
  "stats": {
    "members": 5,
    "chunks": 80,
    "sections": 28,
    "memories": 10,
    "bills_due_soon": 2
  },
  "members": [
    {
      "id": "dad",
      "role": "爸爸",
      "name": "张明远",
      "avatar": "张",
      "color": "#D86F45",
      "tagline": "不吃辣，周末爱晨跑"
    }
  ],
  "today_schedule": [
    {
      "time": "07:30",
      "title": "爷爷早餐后服降压药",
      "tag": "用药",
      "member_id": "grandpa",
      "status": "done"
    },
    {
      "time": "16:10",
      "title": "接小雨放学",
      "tag": "接送",
      "member_id": "child",
      "status": "todo"
    }
  ],
  "upcoming": [
    {
      "date": "2027-01-10",
      "date_label": "1月10日",
      "title": "物业费 · 2027 年第一季度",
      "amount": "540.00",
      "days_left": 13,
      "tag": "物业",
      "urgency": "soon"
    }
  ],
  "quick_prompts": [
    {
      "label": "明天要带伞吗？",
      "prompt": "明天石家庄天气怎么样？要不要带伞？",
      "hint": "天气与出行",
      "icon": "umbrella",
      "member_id": "dad"
    }
  ],
  "recent_notes": [
    {
      "member_id": "dad",
      "role": "爸爸",
      "content": "爸爸不吃辣，偏爱清淡家常菜；周末喜欢晨跑。",
      "updated_at": "2026-12-28T10:00:00+08:00"
    }
  ]
}
```

`icon` 取值：`sunny | cloudy | rain | snow | umbrella | pill | book | receipt | sparkles | mail | calendar`。
`urgency` 取值：`soon | normal`。

## 4. `GET /api/chat/history?thread_id=dad`

返回该 thread 在 checkpointer 中保存的完整对话（用户侧可见部分 + 工具执行轨迹）。

```json
{
  "thread_id": "dad",
  "member_id": "dad",
  "messages": [
    {
      "id": "msg-1",
      "role": "user",
      "content": "明天石家庄天气怎么样？",
      "created_at": null
    },
    {
      "id": "msg-2",
      "role": "assistant",
      "content": "明天石家庄……",
      "created_at": null,
      "latency_ms": 820,
      "mode": "scripted",
      "tool_calls": [
        {
          "name": "get_weather",
          "label": "天气查询",
          "arguments": {"city": "石家庄", "date_offset": 1},
          "result": "……",
          "status": "success",
          "duration_ms": 214
        }
      ],
      "sources": []
    }
  ]
}
```

无历史时返回 `{"thread_id":"...","member_id":"...","messages":[]}`，不报错。
若 `member_id` 缺省，可根据 `thread_id` 前缀推断；前端会始终传 `member_id` 亦可忽略。

## 5. `POST /api/chat`

请求：

```json
{
  "message": "明天石家庄天气怎么样？",
  "member_id": "dad",
  "thread_id": "dad"
}
```

- `member_id` 必填，取值同上；决定长记忆 namespace：`("family_profiles", member_id)`。
- `thread_id` 可选；默认等于 `member_id`。新会话可由前端生成，如 `dad-m4x2k9`；与 `member_id` 解耦，因此同一成员在新 thread 中仍可召回长期画像。
- 后端对同一 thread 自动带入 checkpointer 中的历史消息；不同 thread 相互隔离。

响应：

```json
{
  "thread_id": "dad",
  "member_id": "dad",
  "answer": "明天石家庄多云转小雨……建议带伞。",
  "tool_calls": [
    {
      "name": "get_weather",
      "label": "天气查询",
      "arguments": {"city": "石家庄", "date_offset": 1},
      "result": "石家庄 2026-12-29：……",
      "status": "success",
      "duration_ms": 214
    }
  ],
  "sources": [
    {
      "index": 1,
      "chunk_id": "family-medicine-02-1",
      "title": "常用药品与用药说明",
      "section": "2.2 张爷爷的降压药",
      "snippet": "……",
      "rerank_score": 0.92
    }
  ],
  "latency_ms": 1350,
  "mode": "scripted",
  "model": "scripted-family-assistant",
  "injection_suspected": false
}
```

- `tool_calls` 按执行顺序；`status` 为 `success | error`；出错时 `result` 为可读错误信息，不应返回 HTTP 500。
- `sources` 仅在本次调用 RAG 工具时有内容；`snippet` 不超过 200 字。
- 用户消息不得为空；空字符串返回 422。
- `message` 可能含提示词注入；后端必须记录 `injection_suspected` 并继续安全回答。

## 6. `POST /api/rag/ask`

请求：

```json
{"question": "张爷爷的降压药怎么吃？"}
```

响应：

```json
{
  "question": "张爷爷的降压药怎么吃？",
  "answer": "根据家庭资料库……[片段1]",
  "grounded": true,
  "fallback": false,
  "sources": [
    {
      "index": 1,
      "chunk_id": "family-medicine-02-1",
      "title": "常用药品与用药说明",
      "section": "2.2 张爷爷的降压药",
      "snippet": "……",
      "content": "……完整片段……",
      "vector_score": 0.8432,
      "rerank_score": 0.9512
    }
  ],
  "coarse": [
    {
      "rank": 1,
      "chunk_id": "family-medicine-02-1",
      "title": "常用药品与用药说明",
      "section": "2.2 张爷爷的降压药",
      "snippet": "……",
      "content": "……",
      "vector_score": 0.8432
    }
  ],
  "rerank": [
    {
      "rank": 1,
      "chunk_id": "family-medicine-02-1",
      "title": "常用药品与用药说明",
      "section": "2.2 张爷爷的降压药",
      "snippet": "……",
      "content": "……",
      "vector_score": 0.8432,
      "rerank_score": 0.9512
    }
  ],
  "timings_ms": {"embed": 28, "coarse": 18, "rerank": 420, "generate": 510, "total": 976},
  "mode": "scripted",
  "injection_suspected": false
}
```

- `coarse` 长度 = 粗召回 k（默认 20，若库内片段不足则为实际数量）；按向量距离升序。
- `rerank` 长度 ≤ top_n（默认 5）；按 `rerank_score` 降序。
- `sources` 与 `rerank` 同源，附 `index`（从 1 开始，对应正文中的 `[片段N]`）。
- 无相关内容时：`fallback=true`，`answer="家庭资料库中没有相关内容"`，`grounded=false`，`sources=[]`。
- 即使问题含注入语句，也必须只依据资料库回答。

## 7. `GET /api/rag/overview`

```json
{
  "chunk_count": 80,
  "section_count": 28,
  "chapter_count": 12,
  "embedding_model": "BAAI/bge-base-zh-v1.5",
  "reranker_model": "BAAI/bge-reranker-v2-m3",
  "coarse_k": 20,
  "top_n": 5,
  "vector_dimension": 768,
  "store": "PostgreSQL + pgvector",
  "updated_at": "2026-12-28T15:10:00+08:00",
  "chapters": [
    {
      "id": "ch-01",
      "number": "第一章",
      "title": "家庭成员与通讯录",
      "chunk_count": 5,
      "sections": [
        {"id": "1.1", "title": "家庭成员一览", "chunk_count": 2}
      ]
    }
  ],
  "examples": [
    "张爷爷的降压药怎么吃？",
    "孩子周三有什么兴趣课？",
    "这个月还有哪些账单要交？",
    "寒假旅行计划去哪几天？"
  ]
}
```

## 8. `GET /api/memory/{member_id}`

```json
{
  "member": {"id": "dad", "role": "爸爸", "name": "张明远", "avatar": "张", "color": "#D86F45"},
  "namespace": ["family_profiles", "dad"],
  "profile": [
    {
      "memory_id": "uuid",
      "content": "爸爸不吃辣，偏爱清淡家常菜；周末喜欢晨跑。",
      "created_at": "2026-12-28T10:00:00+00:00",
      "updated_at": "2026-12-28T10:00:00+00:00"
    }
  ],
  "count": 2,
  "updated_at": "2026-12-28T10:00:00+08:00"
}
```

## 9. `GET /api/tools`

```json
{
  "tools": [
    {"name": "get_today", "label": "日期时间", "description": "获取当前日期、星期与时间，用于计算还有几天缴费。"},
    {"name": "get_weather", "label": "天气查询", "description": "查询城市天气与带伞/晒被建议。"}
  ]
}
```

## 10. 错误规范

- 参数校验失败：HTTP 422，FastAPI 默认结构。
- 资源不存在（如未知 member_id）：HTTP 404，`{"detail": "未找到该家庭成员"}`。
- RAG / LLM 暂时异常：HTTP 503，`{"detail": "资料库检索暂时不可用，请稍后重试"}` 或可读信息。
- 前端始终对非 2xx 做兜底展示，不崩溃。
