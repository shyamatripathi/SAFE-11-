from django.shortcuts import render
from .email_engine import send_welcome_email, send_severity_email
from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.contrib.auth.models import User
from .forms import UserRegistrationForm, HealthProfileForm
from .models import HealthProfile
from .forms import HealthUpdateForm, UserUpdateForm
from django.contrib.auth.decorators import login_required
from .safe_chatbot import safe_chatbot
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.views.decorators.http import require_http_methods
from .throttling import allow_request
from hashlib import sha256
import json


@require_http_methods(["GET", "POST"])
def register(request):
    if request.method == "POST" and not allow_request(
        "register", request.META.get("REMOTE_ADDR", "unknown"), limit=10, period=3600
    ):
        return render(request, "register.html", status=429)

    if request.method == "POST":
        user_form = UserRegistrationForm(request.POST)
        profile_form = HealthProfileForm(request.POST)

        if user_form.is_valid() and profile_form.is_valid():
            user = user_form.save(commit=False)
            user.set_password(user.password)
            user.save()

            profile = profile_form.save(commit=False)
            profile.user = user
            # Join the list of selected symptoms into a comma-separated string
            symptoms_list = profile_form.cleaned_data.get('symptoms', [])
            profile.symptoms = ', '.join(symptoms_list)
            profile.save()
            send_welcome_email(user.email, user.username)
            send_severity_email(user.email, profile.severity)

            login(request, user)
            return redirect("dashboard")

    else:
        user_form = UserRegistrationForm()
        profile_form = HealthProfileForm()

    return render(request, "register.html", {
        "user_form": user_form,
        "profile_form": profile_form
    })




@login_required
def dashboard(request):

    profile = HealthProfile.objects.get(user=request.user)

    chatbot_response = None

    if request.method == "POST":

        message = request.POST.get("chat_message")

        if message and len(message) <= 4000 and allow_request(
            "chat", request.user.pk, limit=30, period=60
        ):
            chatbot_response = safe_chatbot(
                user_id=request.user.id,
                user_message=message,
                severity=profile.severity,
                symptoms=profile.symptoms,
                bmi=profile.bmi,
                age=profile.age
            )
        elif message:
            chatbot_response = "Message limit reached. Please wait or shorten your message."
    # symptoms list for UI
    symptom_list = []
    if profile.symptoms:
        symptom_list = [s.strip() for s in profile.symptoms.split(",")]

    return render(request, "dashboard.html", {
        "profile": profile,
        "chatbot_response": chatbot_response,
        "symptom_list": symptom_list
    })

def generate_chatbot_response(message):
    message = message.lower()

    # Empathy
    if "scared" in message or "worried" in message:
        empathy = "I understand this may feel worrying. Let's assess it calmly. "
    elif "pain" in message:
        empathy = "I'm sorry you're experiencing discomfort. "
    else:
        empathy = "Thank you for sharing. "

    # Doctor Suggestion
    if "chest pain" in message:
        doctor = "You should consult a Cardiologist immediately."
    elif "stomach" in message:
        doctor = "It would be helpful to see a Gastroenterologist."
    elif "anxiety" in message:
        doctor = "Consider speaking with a Psychiatrist or Clinical Psychologist."
    elif "headache" in message:
        doctor = "A Neurologist may help if symptoms persist."
    else:
        doctor = "If symptoms continue, consider visiting a General Physician."

    return empathy + doctor
@require_http_methods(["GET", "POST"])
def user_login(request):
    if request.method == "POST":
        remote_addr = request.META.get("REMOTE_ADDR", "unknown")
        username_key = sha256(
            request.POST.get("username", "").strip().casefold().encode("utf-8")
        ).hexdigest()
        if (
            not allow_request("login-ip", remote_addr, limit=60, period=300)
            or not allow_request(
                "login-user", f"{remote_addr}:{username_key}", limit=10, period=300
            )
        ):
            messages.error(request, "Too many login attempts. Please try again later.")
            return render(request, "login.html", status=429)

        username = request.POST.get("username")
        password = request.POST.get("password")

        user = authenticate(request, username=username, password=password)

        if user is not None:
            login(request, user)
            return redirect("dashboard")
        else:
            messages.error(request, "Invalid credentials")

    return render(request, "login.html")


@login_required
@require_POST
def user_logout(request):
    logout(request)
    return redirect("login")
@login_required
@require_http_methods(["GET", "POST"])
def update_health(request):

    user = request.user
    profile = HealthProfile.objects.get(user=user)

    if request.method == "POST":
        user_form = UserUpdateForm(request.POST, instance=user)
        profile_form = HealthUpdateForm(request.POST, instance=profile)

        if user_form.is_valid() and profile_form.is_valid():
            user_form.save()
            updated_profile = profile_form.save(commit=False)
            updated_profile.symptoms = ", ".join(
                profile_form.cleaned_data.get("symptoms", [])
            )
            updated_profile.save()
            return redirect("dashboard")

    else:
        user_form = UserUpdateForm(instance=user)
        profile_form = HealthUpdateForm(instance=profile)

    return render(request, "update_health.html", {
        "user_form": user_form,
        "profile_form": profile_form
    })

@login_required
@require_POST
def chat_api(request):
    if not allow_request("chat", request.user.pk, limit=30, period=60):
        return JsonResponse({"error": "Too many messages. Please wait before trying again."}, status=429)

    try:
        data = json.loads(request.body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({"error": "Request body must be valid JSON."}, status=400)

    if not isinstance(data, dict):
        return JsonResponse({"error": "Request body must be a JSON object."}, status=400)

    message = data.get("message")
    if not isinstance(message, str) or not message.strip():
        return JsonResponse({"error": "A non-empty message is required."}, status=400)
    if len(message) > 4000:
        return JsonResponse({"error": "Message must be 4000 characters or fewer."}, status=400)

    try:
        profile = HealthProfile.objects.get(user=request.user)
    except HealthProfile.DoesNotExist:
        return JsonResponse({"error": "Health profile not found."}, status=404)

    reply = safe_chatbot(
        user_id=request.user.id,
        user_message=message.strip(),
        severity=profile.severity,
        symptoms=profile.symptoms,
        bmi=profile.bmi,
        age=profile.age,
    )

    return JsonResponse({"response": reply})
