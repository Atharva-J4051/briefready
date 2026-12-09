from sqlalchemy import func, select

from db import SessionLocal
from models import Source

CHAT = (
    "12/03/2026, 10:15 - Rohan: Need a website for my shop\n"
    "12/03/2026, 10:16 - Me: Sure, what pages do you need?\n"
    "12/03/2026, 10:17 - Rohan: Home and contact, quickly please\n"
)

PREVIEW_KEYS = {"participants", "message_count", "skipped_count", "preview_text", "replacements"}
SOURCE_KEYS = {"id", "project_id", "kind", "redacted_text", "canonical_text", "created_at"}


def create_project(client, headers: dict) -> int:
    """Helper: create a project and return its id."""
    response = client.post(
        "/projects",
        json={"name": "Test site", "work_type": "website", "language": "en"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def chat_file(content: str = CHAT, name: str = "chat.txt") -> dict:
    return {"file": (name, content.encode("utf-8"), "text/plain")}


def first_participant(client, headers: dict) -> str:
    """Ask the preview route who is in the chat, so the tests work with any parser."""
    response = client.post("/inputs/whatsapp/preview", files=chat_file(), headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["participants"][0]


def count_sources() -> int:
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(Source))


# ---------- Preview ----------
def test_preview_returns_the_right_keys(client, admin_headers):
    response = client.post("/inputs/whatsapp/preview", files=chat_file(), headers=admin_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body.keys()) == PREVIEW_KEYS
    assert body["message_count"] >= 1
    assert isinstance(body["participants"], list) and body["participants"]
    assert isinstance(body["replacements"], list)
    assert isinstance(body["preview_text"], str)


def test_preview_with_client_sender_uses_client_and_freelancer_labels(client, admin_headers):
    sender = first_participant(client, admin_headers)
    response = client.post(
        "/inputs/whatsapp/preview",
        files=chat_file(),
        data={"client_sender": sender},
        headers=admin_headers,
    )
    assert response.status_code == 200, response.text
    assert "Client:" in response.json()["preview_text"]


def test_preview_stores_nothing(client, admin_headers):
    before = count_sources()
    response = client.post("/inputs/whatsapp/preview", files=chat_file(), headers=admin_headers)
    assert response.status_code == 200
    assert count_sources() == before


def test_preview_needs_login(client):
    response = client.post("/inputs/whatsapp/preview", files=chat_file())
    assert response.status_code == 401


def test_preview_wrong_client_sender_returns_400(client, admin_headers):
    response = client.post(
        "/inputs/whatsapp/preview",
        files=chat_file(),
        data={"client_sender": "Nobody At All"},
        headers=admin_headers,
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "bad_request"


def test_preview_rejects_bad_extra_hide(client, admin_headers):
    not_json = client.post(
        "/inputs/whatsapp/preview", files=chat_file(), data={"extra_hide": "not json"}, headers=admin_headers
    )
    assert not_json.status_code == 400
    not_a_list = client.post(
        "/inputs/whatsapp/preview", files=chat_file(), data={"extra_hide": '{"a": 1}'}, headers=admin_headers
    )
    assert not_a_list.status_code == 400
    list_of_numbers = client.post(
        "/inputs/whatsapp/preview", files=chat_file(), data={"extra_hide": "[1, 2]"}, headers=admin_headers
    )
    assert list_of_numbers.status_code == 400


# ---------- Text sources ----------
def test_text_source_has_no_carriage_returns(client, admin_headers):
    project_id = create_project(client, admin_headers)
    response = client.post(
        "/projects/" + str(project_id) + "/sources/text",
        json={"raw_text": "Build a website\r\nwith 5 pages\r\n"},
        headers=admin_headers,
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert set(body.keys()) == SOURCE_KEYS
    assert body["kind"] == "text"
    assert body["project_id"] == project_id
    assert "\r" not in body["canonical_text"]
    assert "Build a website\nwith 5 pages" in body["canonical_text"]


def test_text_source_exactly_at_the_limit_is_accepted(client, admin_headers):
    project_id = create_project(client, admin_headers)
    response = client.post(
        "/projects/" + str(project_id) + "/sources/text",
        json={"raw_text": "a" * 50000},
        headers=admin_headers,
    )
    assert response.status_code == 201, response.text


def test_text_source_too_large_returns_413(client, admin_headers):
    project_id = create_project(client, admin_headers)
    response = client.post(
        "/projects/" + str(project_id) + "/sources/text",
        json={"raw_text": "a" * 50001},
        headers=admin_headers,
    )
    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "too_large"


def test_empty_text_returns_400(client, admin_headers):
    project_id = create_project(client, admin_headers)
    response = client.post(
        "/projects/" + str(project_id) + "/sources/text", json={"raw_text": "   "}, headers=admin_headers
    )
    assert response.status_code == 400


def test_stored_source_keeps_a_redaction_map_list(client, admin_headers):
    project_id = create_project(client, admin_headers)
    response = client.post(
        "/projects/" + str(project_id) + "/sources/text", json={"raw_text": "Hello there"}, headers=admin_headers
    )
    assert response.status_code == 201
    with SessionLocal() as db:
        source = db.get(Source, response.json()["id"])
        assert isinstance(source.redaction_map, list)
        assert source.raw_text == "Hello there"


# ---------- WhatsApp sources ----------
def test_whatsapp_source_is_created(client, admin_headers):
    project_id = create_project(client, admin_headers)
    sender = first_participant(client, admin_headers)
    response = client.post(
        "/projects/" + str(project_id) + "/sources/whatsapp",
        files=chat_file(),
        data={"client_sender": sender},
        headers=admin_headers,
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert set(body.keys()) == SOURCE_KEYS
    assert body["kind"] == "whatsapp"
    assert "Client:" in body["canonical_text"]
    assert "\r" not in body["canonical_text"]


def test_whatsapp_wrong_client_sender_returns_400(client, admin_headers):
    project_id = create_project(client, admin_headers)
    response = client.post(
        "/projects/" + str(project_id) + "/sources/whatsapp",
        files=chat_file(),
        data={"client_sender": "Nobody At All"},
        headers=admin_headers,
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "bad_request"


def test_whatsapp_file_too_large_returns_413(client, admin_headers):
    project_id = create_project(client, admin_headers)
    big_content = "a" * (2 * 1024 * 1024 + 1)
    response = client.post(
        "/projects/" + str(project_id) + "/sources/whatsapp",
        files=chat_file(big_content),
        data={"client_sender": "Rohan"},
        headers=admin_headers,
    )
    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "too_large"


def test_non_txt_file_is_refused(client, admin_headers):
    project_id = create_project(client, admin_headers)
    response = client.post(
        "/projects/" + str(project_id) + "/sources/whatsapp",
        files=chat_file(name="chat.zip"),
        data={"client_sender": "Rohan"},
        headers=admin_headers,
    )
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "bad_request"


# ---------- Safety ----------
def test_other_users_project_returns_404(client, admin_headers, other_headers):
    project_id = create_project(client, admin_headers)
    text_response = client.post(
        "/projects/" + str(project_id) + "/sources/text", json={"raw_text": "Hello"}, headers=other_headers
    )
    assert text_response.status_code == 404
    whatsapp_response = client.post(
        "/projects/" + str(project_id) + "/sources/whatsapp",
        files=chat_file(),
        data={"client_sender": "Rohan"},
        headers=other_headers,
    )
    assert whatsapp_response.status_code == 404


def test_source_routes_need_login(client, admin_headers):
    project_id = create_project(client, admin_headers)
    assert client.post("/projects/" + str(project_id) + "/sources/text", json={"raw_text": "Hi"}).status_code == 401
    assert (
        client.post(
            "/projects/" + str(project_id) + "/sources/whatsapp", files=chat_file(), data={"client_sender": "x"}
        ).status_code
        == 401
    )


def test_no_response_contains_raw_text_or_redaction_map(client, admin_headers):
    project_id = create_project(client, admin_headers)
    sender = first_participant(client, admin_headers)

    preview = client.post("/inputs/whatsapp/preview", files=chat_file(), headers=admin_headers)
    text_source = client.post(
        "/projects/" + str(project_id) + "/sources/text", json={"raw_text": "Hello"}, headers=admin_headers
    )
    chat_source = client.post(
        "/projects/" + str(project_id) + "/sources/whatsapp",
        files=chat_file(),
        data={"client_sender": sender},
        headers=admin_headers,
    )
    detail = client.get("/projects/" + str(project_id), headers=admin_headers)

    for response in (preview, text_source, chat_source, detail):
        assert response.status_code in (200, 201), response.text
        assert "raw_text" not in response.text
        assert "redaction_map" not in response.text