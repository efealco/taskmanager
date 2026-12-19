import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from tests.factories import UserFactory


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def auth_client(api_client):
    user = UserFactory()
    response = api_client.post(
        reverse("token_obtain_pair"),
        {"email": user.email, "password": "password123"},
    )
    token = response.data["access"]
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    api_client._user = user
    return api_client


@pytest.mark.django_db
class TestRegistration:
    def test_register_creates_user(self, api_client):
        url = reverse("register")
        payload = {
            "email": "newuser@example.com",
            "username": "newuser",
            "password": "securepass123",
            "password_confirm": "securepass123",
        }
        response = api_client.post(url, payload)
        assert response.status_code == status.HTTP_201_CREATED
        assert "email" in response.data

    def test_register_mismatched_passwords_returns_400(self, api_client):
        url = reverse("register")
        payload = {
            "email": "newuser@example.com",
            "username": "newuser",
            "password": "securepass123",
            "password_confirm": "wrongpass",
        }
        response = api_client.post(url, payload)
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_register_duplicate_email_returns_400(self, api_client):
        existing = UserFactory()
        url = reverse("register")
        payload = {
            "email": existing.email,
            "username": "otherusername",
            "password": "securepass123",
            "password_confirm": "securepass123",
        }
        response = api_client.post(url, payload)
        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestUserProfile:
    def test_signal_creates_profile_on_user_creation(self):
        user = UserFactory()
        assert hasattr(user, "profile")
        assert user.profile is not None

    def test_me_endpoint_returns_user_data(self, auth_client):
        response = auth_client.get(reverse("me"))
        assert response.status_code == status.HTTP_200_OK
        assert response.data["email"] == auth_client._user.email
        assert "profile" in response.data

    def test_me_endpoint_requires_auth(self, api_client):
        response = api_client.get(reverse("me"))
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestJWTAuth:
    def test_obtain_token_with_valid_credentials(self, api_client):
        user = UserFactory()
        response = api_client.post(
            reverse("token_obtain_pair"),
            {"email": user.email, "password": "password123"},
        )
        assert response.status_code == status.HTTP_200_OK
        assert "access" in response.data
        assert "refresh" in response.data

    def test_obtain_token_with_invalid_credentials(self, api_client):
        response = api_client.post(
            reverse("token_obtain_pair"),
            {"email": "nobody@example.com", "password": "wrongpass"},
        )
        assert response.status_code == status.HTTP_401_UNAUTHORIZED
