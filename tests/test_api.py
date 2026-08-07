from fastapi.testclient import TestClient

from app.main import create_app


def test_search_requires_top_k(tmp_path):
    client = TestClient(create_app(tmp_path / "memories.db"))
    response = client.post(
        "/v1/memories/search",
        json={"query": "favorite fruit", "user_id": "alice"},
    )
    assert response.status_code == 422


def test_add_rejects_empty_content(tmp_path):
    client = TestClient(create_app(tmp_path / "memories.db"))
    response = client.post(
        "/v1/memories/add",
        json={
            "request_id": "empty-content",
            "messages": [{"role": "user", "content": ""}],
            "user_id": "alice",
            "session_id": "session-1",
        },
    )
    assert response.status_code == 422


def test_add_accepts_arbitrary_non_empty_role(tmp_path):
    client = TestClient(create_app(tmp_path / "memories.db"))
    response = client.post(
        "/v1/memories/add",
        json={
            "request_id": "system-message",
            "messages": [{"role": "system", "content": "Persistent instructions."}],
            "user_id": "alice",
            "session_id": "session-1",
        },
    )
    assert response.status_code == 200


def test_add_rejects_empty_role(tmp_path):
    client = TestClient(create_app(tmp_path / "memories.db"))
    response = client.post(
        "/v1/memories/add",
        json={
            "request_id": "empty-role",
            "messages": [{"role": "", "content": "Memory text."}],
            "user_id": "alice",
            "session_id": "session-1",
        },
    )
    assert response.status_code == 422


def test_add_search_and_user_isolation(tmp_path):
    client = TestClient(create_app(tmp_path / "memories.db"))

    first_add = {
        "request_id": "request-1",
        "messages": [
            {
                "role": "user",
                "timestamp": 1704067200000,
                "content": "My favorite fruit is dragon fruit.",
            },
            {
                "role": "assistant",
                "content": "I will remember that you like dragon fruit.",
            },
        ],
        "user_id": "alice",
        "session_id": "session-1",
    }
    response = client.post("/v1/memories/add", json=first_add)
    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "request_id": "request-1",
        "user_id": "alice",
        "session_id": "session-1",
    }

    client.post(
        "/v1/memories/add",
        json={
            "request_id": "request-2",
            "messages": [{"role": "user", "content": "I like apples."}],
            "user_id": "bob",
            "session_id": "session-2",
        },
    )

    search = client.post(
        "/v1/memories/search",
        json={"query": "favorite dragon fruit", "user_id": "alice", "top_k": 100},
    )
    assert search.status_code == 200
    results = search.json()["data"]
    assert len(results) == 2
    assert results[0]["content"] == "My favorite fruit is dragon fruit."
    assert all("apples" not in result["content"] for result in results)
    assert results[0]["score"] >= results[1]["score"] > 0
    assert results[0]["created_at"] == "2024-01-01T00:00:00Z"


def test_add_is_idempotent_by_request_id_and_message_index(tmp_path):
    client = TestClient(create_app(tmp_path / "memories.db"))
    payload = {
        "request_id": "same-request",
        "messages": [{"role": "user", "content": "Only store this once."}],
        "user_id": "user-1",
        "session_id": "session-1",
    }

    assert client.post("/v1/memories/add", json=payload).status_code == 200
    assert client.post("/v1/memories/add", json=payload).status_code == 200
    assert client.get("/health").json()["memories"] == 1


def test_search_returns_empty_when_nothing_matches(tmp_path):
    client = TestClient(create_app(tmp_path / "memories.db"))
    response = client.post(
        "/v1/memories/search",
        json={"query": "missing", "user_id": "unknown", "top_k": 10},
    )
    assert response.status_code == 200
    assert response.json() == {"data": []}


def test_search_caps_results_at_30(tmp_path):
    client = TestClient(create_app(tmp_path / "memories.db"))
    add_response = client.post(
        "/v1/memories/add",
        json={
            "request_id": "many-memories",
            "messages": [
                {
                    "role": "user",
                    "content": f"Shared search term in memory {index}.",
                }
                for index in range(40)
            ],
            "user_id": "alice",
            "session_id": "session-1",
        },
    )
    assert add_response.status_code == 200

    search_response = client.post(
        "/v1/memories/search",
        json={"query": "shared search term", "user_id": "alice", "top_k": 100},
    )
    assert search_response.status_code == 200
    assert len(search_response.json()["data"]) == 30

    smaller_search_response = client.post(
        "/v1/memories/search",
        json={"query": "shared search term", "user_id": "alice", "top_k": 5},
    )
    assert smaller_search_response.status_code == 200
    assert len(smaller_search_response.json()["data"]) == 5
