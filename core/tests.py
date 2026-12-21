from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import HealthProfile


class UpdateHealthAndDashboardTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="tester",
            email="tester@example.com",
            password="test-password-123",
        )
        with patch("core.models.predict_severity", return_value="Moderate"):
            self.profile = HealthProfile.objects.create(
                user=self.user,
                age=30,
                height=170,
                weight=65,
                symptoms="fever, cough,",
                heart_history=False,
            )
        self.client.force_login(self.user)

    def test_update_health_get_shows_updated_page_and_checks_existing_symptoms(self):
        response = self.client.get(reverse("update_health"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Update Your Profile")
        self.assertContains(response, 'href="/dashboard/"')
        self.assertNotContains(response, "SAFE Registration")
        self.assertNotContains(response, "Health Information(New)")
        self.assertNotContains(response, "Health Information(old)")

        content = response.content.decode()
        self.assertRegex(
            content,
            r'<input[^>]*name="symptoms"[^>]*value="fever"[^>]*checked',
        )
        self.assertRegex(
            content,
            r'<input[^>]*name="symptoms"[^>]*value="cough"[^>]*checked',
        )
        self.assertNotRegex(
            content,
            r'<input[^>]*name="symptoms"[^>]*value="headache"[^>]*checked',
        )

    @patch("core.models.predict_severity", return_value="High")
    def test_update_health_post_saves_symptoms_as_comma_separated_string(self, _mock):
        response = self.client.post(
            reverse("update_health"),
            {
                "age": 31,
                "height": 170,
                "weight": 68,
                "symptoms": ["fever", "dizziness"],
                "heart_history": "on",
            },
        )

        self.assertRedirects(response, reverse("dashboard"))
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.age, 31)
        self.assertEqual(self.profile.weight, 68)
        self.assertTrue(self.profile.heart_history)
        self.assertEqual(self.profile.symptoms, "fever, dizziness")

    def test_dashboard_places_update_link_outside_head_and_balances_script_tags(self):
        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        head = html.split("</head>", 1)[0]
        body = html.split("</head>", 1)[1]

        self.assertNotIn("/update-health/", head)
        self.assertIn("/update-health/", body)
        self.assertEqual(html.count("<script"), html.count("</script>"))
