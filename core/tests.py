from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.contrib.auth.models import User

from .email_engine import send_welcome_email
from .forms import UserRegistrationForm
from .models import HealthProfile
from .throttling import allow_request


@override_settings(CACHES={
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "safe-security-tests",
    }
})
class SecurityRegressionTests(TestCase):
    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_registration_rejects_weak_password(self):
        form = UserRegistrationForm(data={
            "username": "safe-test-user",
            "email": "safe-test@example.com",
            "password": "123",
        })

        self.assertFalse(form.is_valid())
        self.assertIn("password", form.errors)

    @patch("core.email_engine.send_mail")
    def test_welcome_email_escapes_username_in_html(self, send_mail):
        send_welcome_email("safe-test@example.com", "<script>alert(1)</script>")

        html_message = send_mail.call_args.kwargs["html_message"]
        self.assertNotIn("<script>", html_message)
        self.assertIn("&lt;script&gt;", html_message)

    def test_throttle_blocks_after_limit(self):
        self.assertTrue(allow_request("test", "client-1", limit=2, period=60))
        self.assertTrue(allow_request("test", "client-1", limit=2, period=60))
        self.assertFalse(allow_request("test", "client-1", limit=2, period=60))


@override_settings(CACHES={
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "safe-chat-security-tests",
    }
})
class ChatAuthenticationTests(TestCase):
    def test_chat_api_requires_login(self):
        response = self.client.post(
            reverse("chat_api"),
            data='{"message":"hello"}',
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 302)

    @patch("core.views.safe_chatbot", return_value="reply")
    @patch("core.models.predict_severity", return_value="Mild")
    def test_chat_uses_profile_data_instead_of_client_supplied_values(
        self, _predict_severity, safe_chatbot
    ):
        user = User.objects.create_user(username="safe-chat-user", password="test-password")
        profile = HealthProfile(
            user=user,
            age=35,
            height=170,
            weight=70,
            symptoms="fever",
            heart_history=False,
        )
        profile.save()
        self.client.force_login(user)

        response = self.client.post(
            reverse("chat_api"),
            data=(
                '{"message":"hello","severity":"High",'
                '"symptoms":"chest pain","age":99,"bmi":99}'
            ),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        safe_chatbot.assert_called_once_with(
            user_id=user.pk,
            user_message="hello",
            severity="Mild",
            symptoms="fever",
            bmi=profile.bmi,
            age=35,
        )
