# just-a-BM25

一个刻意保持简单的 Agent Memory 系统：

- Add：每条 message 的 `content` 原文写入 SQLite，不摘要、不改写。
- Search：只在对应 `user_id` 内运行 BM25，按分数从高到低返回。
- 持久化：默认使用 `data/memories.db`，重启后数据仍然存在。
- 接口：对齐 [Agent Memory Leaderboard API Guide](https://agentmemories.ai/api-guide)。

英文按单词分词；中文使用单字和相邻双字分词，不依赖外部模型或分词服务。Search 只返回至少命中一个查询词的记忆；没有命中时返回空数组。

## 参评版本

- 系统版本：`v0.1.0`
- 参评时必须固定到 `v0.1.0` Git tag 对应的完整 commit SHA，不使用持续变化的 `main` 分支作为版本标识。
- 运行环境：Python 3.12；运行依赖记录在 `requirements.lock`，开发与测试依赖记录在 `requirements-dev.lock`。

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

本系统完全不调用 LLM。Add 和 Search 均为本地、确定性的 SQLite/BM25 操作。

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
pip install -r requirements-dev.lock
pip install --no-deps -e .
pytest
uvicorn app.main:app --reload
```

可通过环境变量 `MEMORY_DB_PATH` 修改数据库文件位置。

## 数据处理与删除

- 服务仅把 Add 收到的原始消息及接口所需标识写入 SQLite，不将评测数据用于训练、分析或对外共享。
- 应用代码不记录请求正文。部署方应限制数据库文件和 Docker volume 的访问权限，并避免采集包含请求正文的代理日志或调试日志。
- 评测结束后应尽快停止容器并删除 `bm25-data` volume；最迟不得超过评测任务结束后 30 天：

```bash
docker volume rm bm25-data
```

- 本地运行时，应同时删除 `data/memories.db`、`data/memories.db-shm` 和 `data/memories.db-wal`。如另有备份或快照，也必须在相同期限内删除。

## 方法来源、原创性与改动披露

BM25 方法参考：Stephen Robertson and Hugo Zaragoza, “The Probabilistic Relevance Framework: BM25 and Beyond,” *Foundations and Trends in Information Retrieval*, 2009, DOI: [10.1561/1500000019](https://doi.org/10.1561/1500000019)。

本仓库没有复制或内嵌第三方检索仓库的实现。API 封装、SQLite 存储层、分词器和 BM25 计算代码均作为本项目自身实现维护；第三方运行依赖仅为 `pyproject.toml` 和 lock 文件中披露的 PyPI 软件包。

相对于通用 BM25，本参评实现明确采用以下项目级设计：

- 每条输入 message 作为一篇独立文档，保留原始 `content`，不摘要或合并。
- 仅在完全相同的 `user_id` 范围内计算文档频率和相关性。
- 英文使用小写单词 token；中文同时使用单字和相邻双字 token。
- BM25 参数固定为 `k1=1.5`、`b=0.75`；只返回分数大于 0 的结果。
- `options` 只用于兼容官方请求格式，不参与检索；系统不使用 embedding、LLM 或重排器。

## 实现边界

这是基线实现，没有 embedding、LLM、摘要、重排或跨消息合并。每条输入 message 对应一条可检索记忆，检索隔离严格使用 `user_id`。

## License

本项目以 [MIT License](LICENSE) 完全开源。
