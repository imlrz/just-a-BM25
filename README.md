# just-a-BM25

`just-a-BM25` 是一个刻意保持简单、可复现的 Agent Memory 学术基线：

- Add：把每条 message 的 `content` 原文同步写入 SQLite，不摘要、不改写。
- Search：只在完全相同的 `user_id` 范围内执行 BM25，按相关性降序返回。
- 持久化：默认数据库为 `/data/memories.db`，容器重启后可继续使用。
- API：实现 [Agent Memory Leaderboard Add/Search API Guide](https://agentmemories.ai/api-guide) 的同步契约。

候选提交版本为 `v0.2.0`。正式申请时应填写不可变的 `v0.2.0` Git tag 或对应完整 commit SHA，不要只引用持续变化的 `main` 分支。

## 方法和模型限制

英文文本按 Unicode 单词分词；中文文本使用单字和相邻双字分词。每条输入 message 对应一条独立记忆。Search 仅返回至少命中一个查询词的记忆；没有相关结果时返回 `{"data": []}`。

Add 和 Search **不调用任何 LLM、embedding 模型、reranker、外部分词服务或生成式模型**。所有结果均由本地、确定性的 BM25 和 SQLite 产生。因此，学术榜关于“Add/Search 中使用的模型必须为 `gpt-4o-mini`”的限制在本系统中没有模型调用对象；本系统不会使用其他模型绕过该限制。

## 学术榜代码提交方式

本仓库面向“学术榜 → 提交 GitHub 代码，由平台部署”路径。平台可以直接构建本仓库的 Dockerfile，并从容器内部调用以下接口：

- Add：`POST http://<host>:8000/v1/memories/add`
- Search：`POST http://<host>:8000/v1/memories/search`
- Health：`GET http://<host>:8000/health`
- OpenAPI：`GET http://<host>:8000/docs`

容器内部的 Add/Search API 不实现鉴权，这是为了供评测平台在受控网络内构建和封装。若改为自行部署公网 API 参加正式评测，应在容器前增加平台支持的 Token、Bearer 或 X-Api-Key 鉴权；不要把本容器的无鉴权端口直接暴露为正式公网接口。

## Docker 构建和启动

在仓库根目录执行：

```bash
docker build --pull -t just-a-bm25:0.2.0 .
docker run --rm \
  --name just-a-bm25 \
  -p 8000:8000 \
  --mount source=bm25-data,target=/data \
  just-a-bm25:0.2.0
```

服务监听 `0.0.0.0:8000`。启动后可检查：

```bash
curl --fail http://localhost:8000/health
```

可以通过 `MEMORY_DB_PATH` 修改数据库文件位置；该路径的父目录必须可写。Docker 默认设置为 `/data/memories.db`。

## Add

Add 必须在所有 messages 已持久化并能立即被 Search 检索后才返回 HTTP 200。相同 `request_id` 和 message 位置的重试不会重复写入。

```bash
curl --fail -X POST http://localhost:8000/v1/memories/add \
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

`query`、`user_id` 和 `top_k` 均为必填字段。`options` 可选并会被正常接收，但该 BM25 基线只使用原始 `query` 检索。正式评测传入 `top_k: 100` 时，系统仍只返回相关性最高的 30 条记忆；对于更小的 `top_k`，返回数量不会超过请求值。也就是说，实际返回上限为 `min(top_k, 30)`。

```bash
curl --fail -X POST http://localhost:8000/v1/memories/search \
  -H 'Content-Type: application/json' \
  -d '{
    "query": "What is my favorite fruit?",
    "options": ["A. Apple", "B. Dragon fruit"],
    "user_id": "eval:run-1:locomo:conv-0",
    "top_k": 100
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

需要 Python 3.11 或更高版本：

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
pytest
uvicorn app.main:app --reload
```

`requirements.lock` 固定 Docker 中使用的完整运行时依赖，Docker 基础镜像也固定为明确的 Python 补丁版本。修改依赖后，应重新生成并验证 lock 文件，再提交新的系统版本。

## 数据隔离、保留和清理

- 写入和检索严格以 `user_id` 隔离，`session_id` 只记录来源会话。
- 服务不记录请求正文到应用日志，也不把评测数据发送给第三方。
- 命名卷会在容器退出后继续保存数据。评测完成后应尽快删除，且最迟不得超过官方要求的 30 天。

确认容器已停止并且数据不再需要后，执行下面的命令会**不可恢复地删除**本次示例使用的数据库卷：

```bash
docker volume rm bm25-data
```

平台部署时可以使用等价的临时卷，并在评测任务结束后销毁该卷。

## 方法来源、原创性和改动披露

本项目实现的是经典 Okapi BM25 方法，不主张 BM25 算法本身为本项目原创。方法参考：

> Stephen E. Robertson and Hugo Zaragoza. “The Probabilistic Relevance Framework: BM25 and Beyond.” Foundations and Trends in Information Retrieval, 3(4), 333–389, 2009. https://doi.org/10.1561/1500000019

本仓库没有封装或随附其他 Agent Memory 仓库的源代码。项目代码围绕本次基线独立组织，第三方 FastAPI、Uvicorn 和 Pydantic 等依赖通过 Python 包管理器安装，并受各自许可证约束。

相对通用 BM25 检索，本项目明确采用以下工程选择：

- 每条 message 原文作为一个 BM25 文档，不跨消息摘要或合并；
- 英文使用单词 token，中文同时使用单字和相邻双字 token；
- 参数固定为 `k1=1.5`、`b=0.75`；
- 文档集合严格限定为当前 `user_id`；
- 只返回 BM25 分数大于零的结果；
- 使用 SQLite 保存原文、来源时间、稳定记忆 ID 和幂等键。

如果后续版本复用任何论文代码、第三方仓库或新增模型，提交者必须在本节补充原作者、技术报告、许可证和相对改动。

## 实现边界

这是一个词法检索基线，没有 embedding、LLM、摘要、重排、跨消息整合或语义同义词扩展。它可以满足评测接口和复现要求，但预期检索效果低于更完整的记忆系统。

## License

本仓库采用 [MIT License](LICENSE)。
