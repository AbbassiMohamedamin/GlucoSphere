"""Authentication and authorisation.

The ownership tests matter most: a patient must not be able to read another
patient's health data, and the failure mode must not leak whether a profile id
exists.
"""

from __future__ import annotations

import uuid

import pytest


def _register(client, role_email: str | None = None) -> dict:
    email = role_email or f"user-{uuid.uuid4().hex[:8]}@example.com"
    response = client.post("/api/v1/auth/register", json={
        "email": email, "password": "testpass123",
        "first_name": "A", "last_name": "B", "accepted_terms": True,
    })
    assert response.status_code == 201, response.text
    body = response.json()
    return {
        "email": email,
        "headers": {"Authorization": f"Bearer {body['access_token']}"},
        "refresh": body["refresh_token"],
    }


def test_register_login_and_me(client, questions_seeded):
    user = _register(client)
    me = client.get("/api/v1/auth/me", headers=user["headers"])
    assert me.status_code == 200
    assert me.json()["email"] == user["email"]
    assert me.json()["role"] == "patient"

    login = client.post("/api/v1/auth/login", json={
        "email": user["email"], "password": "testpass123",
    })
    assert login.status_code == 200


def test_duplicate_email_is_rejected(client, questions_seeded):
    user = _register(client)
    again = client.post("/api/v1/auth/register", json={
        "email": user["email"], "password": "testpass123",
        "first_name": "A", "last_name": "B", "accepted_terms": True,
    })
    assert again.status_code == 409


def test_wrong_password_hides_whether_the_account_exists(
    client, questions_seeded,
):
    user = _register(client)
    known = client.post("/api/v1/auth/login", json={
        "email": user["email"], "password": "wrongpassword",
    })
    unknown = client.post("/api/v1/auth/login", json={
        "email": "nobody@example.com", "password": "wrongpassword",
    })
    assert known.status_code == unknown.status_code == 401
    assert known.json()["detail"] == unknown.json()["detail"]


@pytest.mark.parametrize("payload,field", [
    ({"password": "short1"}, "password too short"),
    ({"password": "nodigitshere"}, "password has no digit"),
    ({"accepted_terms": False}, "terms not accepted"),
])
def test_registration_validation(client, payload, field):
    body = {
        "email": f"v-{uuid.uuid4().hex[:8]}@example.com",
        "password": "testpass123", "first_name": "A", "last_name": "B",
        "accepted_terms": True, **payload,
    }
    assert client.post("/api/v1/auth/register", json=body).status_code == 422, field


def test_refresh_rotates_and_burns_the_old_token(client, questions_seeded):
    user = _register(client)
    first = client.post("/api/v1/auth/refresh",
                        json={"refresh_token": user["refresh"]})
    assert first.status_code == 200

    # Replaying the same refresh token must fail, or a stolen token would stay
    # valid for its whole lifetime.
    replay = client.post("/api/v1/auth/refresh",
                         json={"refresh_token": user["refresh"]})
    assert replay.status_code == 401


def test_access_token_is_not_accepted_as_a_refresh_token(client, questions_seeded):
    user = _register(client)
    access = user["headers"]["Authorization"].split()[1]
    assert client.post(
        "/api/v1/auth/refresh", json={"refresh_token": access}
    ).status_code == 401


def test_unauthenticated_requests_are_rejected(client):
    for path in ("/api/v1/auth/me", "/api/v1/dashboard",
                 "/api/v1/questions/next", "/api/v1/assessments/current"):
        assert client.get(path).status_code == 401, path


def test_patient_cannot_read_another_patients_timeline(client, questions_seeded):
    first = _register(client)
    second = _register(client)

    profile_id = client.get(
        "/api/v1/profile", headers=second["headers"]
    ).json()["profile"]["id"]

    response = client.get(
        f"/api/v1/assessments/of/{profile_id}/timeline", headers=first["headers"]
    )
    # 404 rather than 403, so the endpoint cannot be used to test whether a
    # given profile id exists.
    assert response.status_code == 404


def test_patient_cannot_reach_admin_routes(client, questions_seeded):
    user = _register(client)
    for path in ("/api/v1/admin/questions", "/api/v1/admin/users",
                 "/api/v1/admin/patients"):
        assert client.get(path, headers=user["headers"]).status_code == 403, path


def test_logout_revokes_refresh_tokens(client, questions_seeded):
    user = _register(client)
    assert client.post(
        "/api/v1/auth/logout", headers=user["headers"]
    ).status_code == 204
    assert client.post(
        "/api/v1/auth/refresh", json={"refresh_token": user["refresh"]}
    ).status_code == 401
