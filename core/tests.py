import json
import re
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import HealthProfile, HealthRecord


class HealthTrendHistoryTests(TestCase):
    @patch("core.views.send_severity_email")
    @patch("core.views.send_welcome_email")
    @patch("core.models.predict_severity", return_value="Mild")
    def test_register_creates_initial_health_record(self, _predict, _welcome, _severity):
        response = self.client.post(
            reverse("register"),
            {
                "username": "trenduser",
                "email": "trenduser@example.com",
                "password": "test-password-123",
                "age": 28,
                "height": 175,
                "weight": 70,
                "symptoms": ["fever"],
            },
        )

        self.assertRedirects(response, reverse("dashboard"))
        profile = HealthProfile.objects.get(user__username="trenduser")
        records = list(profile.records.all())
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].weight, 70)
        self.assertAlmostEqual(records[0].bmi, profile.bmi)
        self.assertEqual(records[0].severity, "Mild")
        self.assertEqual(records[0].symptoms, "fever")

    def test_update_health_appends_record_without_overwriting_history(self):
        user = User.objects.create_user(
            username="updater",
            email="updater@example.com",
            password="test-password-123",
        )
        with patch("core.models.predict_severity", return_value="Mild"):
            profile = HealthProfile.objects.create(
                user=user,
                age=30,
                height=170,
                weight=65,
                symptoms="cough",
                heart_history=False,
            )
            HealthRecord.objects.create(
                profile=profile,
                weight=profile.weight,
                bmi=profile.bmi,
                severity=profile.severity,
                symptoms=profile.symptoms,
            )

        self.client.force_login(user)
        with patch("core.models.predict_severity", return_value="Moderate"):
            response = self.client.post(
                reverse("update_health"),
                {
                    "age": 30,
                    "height": 170,
                    "weight": 72,
                    "symptoms": ["fever", "headache"],
                },
            )

        self.assertRedirects(response, reverse("dashboard"))
        records = list(profile.records.all())
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0].weight, 65)
        self.assertEqual(records[0].severity, "Mild")
        self.assertEqual(records[1].weight, 72)
        self.assertEqual(records[1].severity, "Moderate")

    def test_direct_profile_save_does_not_create_record(self):
        user = User.objects.create_user(
            username="celeryuser",
            email="celeryuser@example.com",
            password="test-password-123",
        )
        with patch("core.models.predict_severity", return_value="Mild"):
            profile = HealthProfile.objects.create(
                user=user,
                age=40,
                height=180,
                weight=80,
                symptoms="",
                heart_history=False,
            )
            profile.last_email_sent = timezone.now()
            profile.save()

        self.assertEqual(profile.records.count(), 0)

    def test_dashboard_renders_trend_data_in_order_and_handles_empty_history(self):
        user = User.objects.create_user(
            username="viewer",
            email="viewer@example.com",
            password="test-password-123",
        )
        with patch("core.models.predict_severity", return_value="Mild"):
            profile = HealthProfile.objects.create(
                user=user,
                age=25,
                height=160,
                weight=55,
                symptoms="",
                heart_history=False,
            )

        self.client.force_login(user)

        empty_response = self.client.get(reverse("dashboard"))
        self.assertEqual(empty_response.status_code, 200)
        self.assertContains(empty_response, "No history recorded yet.")
        self.assertEqual(self._extract_trend_data(empty_response), [])

        HealthRecord.objects.create(
            profile=profile,
            weight=55,
            bmi=21.484,
            severity="Mild",
            symptoms="",
        )
        HealthRecord.objects.create(
            profile=profile,
            weight=60,
            bmi=23.437,
            severity="Moderate",
            symptoms="fever",
        )

        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="trendChart"')
        data = self._extract_trend_data(response)
        self.assertEqual(len(data), 2)
        self.assertEqual([item["weight"] for item in data], [55, 60])
        self.assertEqual([item["bmi"] for item in data], [21.48, 23.44])
        self.assertEqual([item["severity"] for item in data], ["Mild", "Moderate"])

    def _extract_trend_data(self, response):
        match = re.search(
            r'<script id="trend-data" type="application/json">(.*?)</script>',
            response.content.decode(),
        )
        self.assertIsNotNone(match)
        return json.loads(match.group(1))
