# just-a-BM25

一个刻意保持简单的 Agent Memory 系统：

- Add：每条 message 的 `content` 原文写入 SQLite，不摘要、不改写。
- Search：只在对应 `user_id` 内运行 BM25，按分数从高到低返回。
- 持久化：默认使用 `data/memories.db`，重启后数据仍然存在。
- 接口：对齐 [Agent Memory Leaderboard API Guide](https://agentmemories.ai/api-guide)。

英文按单词分词；中文使用单字和相邻双字分词，不依赖外部模型或分词服务。Search 只返回至少命中一个查询词的记忆；没有命中时返回空数组。

## Docker 启动

```bash
docker build -t just-a-bm25 .
docker run --rm -p 8000:8000 -v bm25-data:/data just-a-bm25
```

接口地址：

- Add：`POST http://localhost:8000/v1/memories/add`
- Search：`POST http://localhost:8000/v1/memories/search`
- Health：`GET http://localhost:8000/health`
- OpenAPI：`http://localhost:8000/docs`

本实现不要求鉴权；在比赛配置页中选择 `No authentication`。

## Add

服务会在响应 `200` 前同步写入所有 messages。相同 `request_id` 和 message 位置的重复请求不会重复写入。

```bash
curl -X POST http://localhost:8000/v1/memories/add \
  -H 'Content-Type: application/json' \
  -d '{
    "request_id": "eval:run-1:locomo_refined:conv-0:chunk-0",
    "messages": [{
      "role": "user",
      "timestamp": 1704067200000,
      "content": "My favorite fruit is dragon fruit."
    }],
    "user_id": "eval:run-1:locomo:conv-0",
    "session_id": "eval:run-1:sample:0"
  }'
```

响应：

```json
{
  "success": true,
  "request_id": "eval:run-1:locomo_refined:conv-0:chunk-0",
  "user_id": "eval:run-1:locomo:conv-0",
  "session_id": "eval:run-1:sample:0"
}
```

## Search

`options` 会被正常接收，但最小实现只用原始 `query` 做 BM25 检索。`top_k`
默认为 `30`，也可以在请求中显式覆盖。

```bash
curl -X POST http://localhost:8000/v1/memories/search \
  -H 'Content-Type: application/json' \
  -d '{
    "query": "What is my favorite fruit?",
    "options": ["A. Apple", "B. Dragon fruit"],
    "user_id": "eval:run-1:locomo:conv-0",
    "top_k": 30
  }'
```

响应：

```json
{
  "data": [{
    "id": "mem_...",
    "content": "My favorite fruit is dragon fruit.",
    "score": 0.575364,
    "created_at": "2024-01-01T00:00:00Z"
  }]
}
```

## 本地开发与测试

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
pytest
uvicorn app.main:app --reload
```

可通过环境变量 `MEMORY_DB_PATH` 修改数据库文件位置。

## 实现边界

这是基线实现，没有 embedding、LLM、摘要、重排或跨消息合并。每条输入 message 对应一条可检索记忆，检索隔离严格使用 `user_id`。
