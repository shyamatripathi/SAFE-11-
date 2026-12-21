
# Register your models here.
from django.contrib import admin
from .models import HealthProfile, HealthRecord

@admin.register(HealthProfile)
class HealthProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "age", "bmi", "severity")


@admin.register(HealthRecord)
class HealthRecordAdmin(admin.ModelAdmin):
    list_display = ("profile", "weight", "bmi", "severity", "recorded_at")