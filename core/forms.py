from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from .models import HealthProfile

SYMPTOM_CHOICES = [
    ('chest pain', 'Chest Pain'),
    ('shortness of breath', 'Shortness of Breath'),
    ('fever', 'Fever'),
    ('cough', 'Cough'),
    ('cold', 'Cold'),
    ('headache', 'Headache'),
    ('nausea', 'Nausea'),
    ('dizziness', 'Dizziness'),
    ('fatigue', 'Fatigue'),
    ('vomiting', 'Vomiting'),
]


class UserRegistrationForm(forms.ModelForm):
    password = forms.CharField(widget=forms.PasswordInput)

    class Meta:
        model = User
        fields = ['username', 'email', 'password']

    def clean_password(self):
        password = self.cleaned_data['password']
        user = User(
            username=self.cleaned_data.get('username', ''),
            email=self.cleaned_data.get('email', ''),
        )
        try:
            validate_password(password, user=user)
        except ValidationError as error:
            self.add_error('password', error)
        return password


class HealthProfileForm(forms.ModelForm):
    symptoms = forms.MultipleChoiceField(
        choices=SYMPTOM_CHOICES,
        widget=forms.CheckboxSelectMultiple,
        required=False,#changed from True to False to allow users to submit the form without selecting any symptoms
        help_text='Select all symptoms that apply',
    )

    class Meta:
        model = HealthProfile
        fields = ['age', 'height', 'weight', 'symptoms', 'heart_history']

class UserUpdateForm(forms.ModelForm):

    class Meta:
        model = User
        fields = ['username', 'email']


class HealthUpdateForm(forms.ModelForm):

    symptoms = forms.MultipleChoiceField(
        choices=SYMPTOM_CHOICES,
        widget=forms.CheckboxSelectMultiple,
        required=False
    )

    class Meta:
        model = HealthProfile
        fields = ['age', 'height', 'weight', 'symptoms', 'heart_history']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and not self.is_bound:
            self.initial['symptoms'] = [
                symptom.strip()
                for symptom in (self.instance.symptoms or '').split(',')
                if symptom.strip()
            ]
