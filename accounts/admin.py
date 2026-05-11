from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import UserCreationForm, UserChangeForm
from unfold.admin import ModelAdmin


from .models import CustomUser
from academics.models import BRANCH_CHOICES, FacultyProfile, StudentProfile, format_student_enrollment
from django.utils.timezone import now



class CustomUserCreationForm(UserCreationForm):
    branch = forms.ChoiceField(choices=BRANCH_CHOICES, required=False, label="Branch")

    class Meta(UserCreationForm.Meta):
        model = CustomUser
        fields = ('username', 'email', 'role', 'phone_number', 'branch')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Show all roles including Admin
        self.fields['role'].choices = [
            ('ADMIN', 'Admin'),
            ('FACULTY', 'Faculty'),
            ('COUNSELOR', 'Counselor'),
            ('STUDENT', 'Student'),
        ]
        self.fields['branch'].widget = forms.Select(choices=BRANCH_CHOICES)

    class Media:
        js = ('admin/js/branch_field.js',)

    def clean(self):
        cleaned_data = super().clean()
        role = cleaned_data.get('role')
        branch = cleaned_data.get('branch')
        if role in ['FACULTY', 'STUDENT', 'COUNSELOR'] and not branch:
            self.add_error('branch', 'This field is required for Faculty, Counselor, and Student.')
        return cleaned_data


class CustomUserChangeForm(UserChangeForm):
    branch = forms.ChoiceField(choices=BRANCH_CHOICES, required=False, label="Branch")

    class Meta(UserChangeForm.Meta):
        model = CustomUser
        fields = ('username', 'email', 'role', 'phone_number', 'branch')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['branch'].widget = forms.Select(choices=BRANCH_CHOICES)



@admin.register(CustomUser)
class CustomUserAdmin(BaseUserAdmin, ModelAdmin):
    form = CustomUserChangeForm
    add_form = CustomUserCreationForm
    list_display = ('username', 'email', 'role', 'branch', 'is_staff', 'is_active')
    list_filter = ('role', 'branch', 'is_staff', 'is_active')
    search_fields = ('username', 'email')
    ordering = ('username',)
    filter_horizontal = ('groups', 'user_permissions')

    fieldsets = (
        (None, {'fields': ('username', 'password')}),
        ('Personal info', {'fields': ('first_name', 'last_name', 'email', 'phone_number')}),
        ('Permissions', {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Role', {'fields': ('role', 'branch')}),
        ('Important dates', {'fields': ('last_login', 'date_joined')}),
    )

    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('username', 'email', 'role', 'phone_number', 'branch', 'password1', 'password2'),
        }),
    )

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        branch = form.cleaned_data.get('branch')
        if obj.role == 'FACULTY':
            FacultyProfile.objects.update_or_create(user=obj, defaults={'branch': branch})
        elif obj.role == 'STUDENT':
            StudentProfile.objects.update_or_create(
                user=obj,
                defaults={
                    'branch': branch,
                    # Create in requested format: DepartmentName_semnumber_00
                    # Semester defaults to 1 on initial enrollment.
                    'enrollment_number': format_student_enrollment(branch, 1, obj.id),
                    'batch_year': now().year,
                    'gender': None,
                }
            )
        elif obj.role == 'COUNSELOR':
            # Store branch directly on the user model for branch-specific counselors
            obj.branch = branch
            obj.save(update_fields=['branch'])
