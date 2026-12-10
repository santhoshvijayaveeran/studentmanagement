"""Django forms for the Nexus ERP console.

Every create/update/action surface is validated server-side here.  The forms
replace the former DRF serializers; business workflows still live in
:mod:`erp.services`.
"""

from __future__ import annotations

from decimal import Decimal

from django import forms
from django.db import transaction

from students.models import (
    Course,
    Department,
    Enrollment,
    Faculty,
    Fee,
    Grade,
    Payment,
    Student,
    User,
)
from erp import services


DATE_INPUT = forms.DateInput(attrs={'type': 'date', 'class': 'erp-input'})
TEXTAREA = forms.Textarea(attrs={'rows': 3, 'class': 'erp-input'})
SELECT = forms.Select(attrs={'class': 'erp-select'})
INPUT = forms.TextInput(attrs={'class': 'erp-input'})


class StyledModelForm(forms.ModelForm):
    """Apply the console's CSS classes to every widget."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                continue
            if isinstance(widget, (forms.Select, forms.SelectMultiple)):
                widget.attrs.setdefault('class', 'erp-select')
            elif isinstance(widget, forms.Textarea):
                widget.attrs.setdefault('class', 'erp-input')
                widget.attrs.setdefault('rows', 3)
            else:
                widget.attrs.setdefault('class', 'erp-input')
            if isinstance(field, forms.DateField):
                widget.input_type = 'date'
            if isinstance(field, forms.DecimalField):
                widget.attrs.setdefault('step', '0.01')


class CaseInsensitiveChoiceField(forms.TypedChoiceField):
    """Accept registry codes such as ``CS`` and normalise them to ``cse``."""

    def to_python(self, value):
        value = super().to_python(value)
        if isinstance(value, str):
            value = services.legacy_department_code(value)
        return value


# ---------------------------------------------------------------------------
# Students
# ---------------------------------------------------------------------------
class StudentForm(StyledModelForm):
    department = CaseInsensitiveChoiceField(
        choices=Student.DEPARTMENT_CHOICES, widget=SELECT
    )

    class Meta:
        model = Student
        fields = (
            'name', 'roll_number', 'email', 'phone', 'department', 'date_of_birth',
            'program', 'degree', 'section', 'batch_year', 'enrollment_year',
            'current_year', 'current_term', 'status', 'advisor',
            'guardian_name', 'guardian_phone', 'guardian_relation', 'address',
            'admission_date',
        )
        widgets = {
            'date_of_birth': DATE_INPUT,
            'admission_date': DATE_INPUT,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['advisor'].queryset = Faculty.objects.filter(
            is_deleted=False
        ).select_related('user')
        self.fields['advisor'].required = False

    def clean_department(self):
        return services.legacy_department_code(self.cleaned_data['department'])


class StudentImportForm(forms.Form):
    file = forms.FileField(
        label='CSV file',
        widget=forms.ClearableFileInput(attrs={'class': 'erp-input', 'accept': '.csv'}),
    )


class BulkNotifyForm(forms.Form):
    title = forms.CharField(max_length=120, widget=INPUT)
    message = forms.CharField(widget=TEXTAREA)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['title'].widget.attrs['placeholder'] = 'Notification title'
        self.fields['message'].widget.attrs['placeholder'] = 'Message body'


class BulkAdvisorForm(forms.Form):
    advisor = forms.ModelChoiceField(
        queryset=Faculty.objects.none(), widget=SELECT, label='Assign advisor'
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['advisor'].queryset = Faculty.objects.filter(
            is_deleted=False
        ).select_related('user')


class BulkStatusForm(forms.Form):
    status = forms.ChoiceField(choices=Student.STATUS_CHOICES, widget=SELECT)


# ---------------------------------------------------------------------------
# Faculty
# ---------------------------------------------------------------------------
class FacultyForm(StyledModelForm):
    name = forms.CharField(max_length=150, widget=INPUT)
    email = forms.EmailField(widget=forms.EmailInput(attrs={'class': 'erp-input'}))
    department = CaseInsensitiveChoiceField(
        choices=Faculty.DEPARTMENT_CHOICES, widget=SELECT
    )

    class Meta:
        model = Faculty
        fields = (
            'employee_id', 'department', 'designation', 'employment_type',
            'specialization', 'qualification', 'experience_years',
            'office_location', 'office_hours', 'phone', 'publications',
            'research_grant', 'weekly_load_hours', 'max_load_hours', 'rating',
            'status',
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in (
            'experience_years', 'publications', 'weekly_load_hours',
            'max_load_hours', 'rating', 'status',
        ):
            if name in self.fields:
                self.fields[name].required = False
        if self.instance and self.instance.pk and self.instance.user_id:
            self.fields['name'].initial = self.instance.user.get_full_name()
            self.fields['email'].initial = self.instance.user.email

    def clean_department(self):
        return services.legacy_department_code(self.cleaned_data['department'])

    @transaction.atomic
    def save(self, commit=True):
        faculty = super().save(commit=False)
        name = (self.cleaned_data.get('name') or '').strip()
        email = (self.cleaned_data.get('email') or '').strip()
        first, _, last = name.partition(' ')
        if faculty.user_id:
            user = faculty.user
            user.first_name = first
            user.last_name = last
            user.email = email
            user.department = faculty.department
            user.save(update_fields=['first_name', 'last_name', 'email', 'department'])
        else:
            username = (faculty.employee_id or '').strip().lower().replace(' ', '')
            base = username or 'faculty'
            suffix = 1
            while User.objects.filter(username=username).exists():
                suffix += 1
                username = f'{base}{suffix}'
            user = User.objects.create(
                username=username,
                email=email,
                first_name=first,
                last_name=last,
                role='faculty',
                department=faculty.department,
                approval_status='approved',
                is_active=True,
            )
            user.set_unusable_password()
            user.save(update_fields=['password'])
            faculty.user = user
        if commit:
            faculty.save()
        return faculty


# ---------------------------------------------------------------------------
# Courses
# ---------------------------------------------------------------------------
class CourseForm(StyledModelForm):
    class Meta:
        model = Course
        fields = (
            'code', 'name', 'department', 'instructor', 'semester', 'credits',
            'capacity', 'room', 'schedule', 'course_type', 'status',
            'prerequisite', 'is_lab', 'lab_hours_per_week', 'academic_year',
            'delivery_mode', 'description', 'learning_outcomes',
        )
        widgets = {'description': TEXTAREA, 'learning_outcomes': TEXTAREA}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['department'].queryset = Department.objects.all()
        self.fields['instructor'].queryset = Faculty.objects.filter(
            is_deleted=False
        ).select_related('user')
        self.fields['instructor'].required = False


# ---------------------------------------------------------------------------
# Fees
# ---------------------------------------------------------------------------
class FeeForm(StyledModelForm):
    class Meta:
        model = Fee
        fields = (
            'student', 'fee_type', 'amount', 'discount_amount', 'due_date',
            'semester', 'year', 'description', 'remarks',
        )
        widgets = {'due_date': DATE_INPUT}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['student'].queryset = Student.objects.filter(
            is_deleted=False
        ).order_by('name')


class PaymentForm(forms.Form):
    amount = forms.DecimalField(
        max_digits=10, decimal_places=2, min_value=Decimal('0.01'),
        widget=forms.NumberInput(attrs={'class': 'erp-input', 'step': '0.01'}),
    )
    method = forms.ChoiceField(choices=Payment.METHOD_CHOICES, widget=SELECT)
    reference = forms.CharField(required=False, max_length=120, widget=INPUT)
    notes = forms.CharField(required=False, max_length=255, widget=TEXTAREA)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['reference'].widget.attrs['placeholder'] = 'Transaction / receipt reference'


class BatchInvoiceForm(forms.Form):
    semester = forms.ChoiceField(choices=Course.SEMESTER_CHOICES, widget=SELECT)
    year = forms.IntegerField(
        initial=2025, min_value=2000, max_value=2100,
        widget=forms.NumberInput(attrs={'class': 'erp-input'}),
    )
    fee_type = forms.ChoiceField(choices=Fee.FEE_TYPE_CHOICES, widget=SELECT)
    amount = forms.DecimalField(
        max_digits=10, decimal_places=2,
        widget=forms.NumberInput(attrs={'class': 'erp-input', 'step': '0.01'}),
    )
    due_date = forms.DateField(widget=DATE_INPUT)
    department = forms.ChoiceField(required=False, widget=SELECT, label='Department (optional)')
    description = forms.CharField(required=False, max_length=255, widget=INPUT)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['department'].choices = [('', 'All Departments')] + [
            (code, label) for code, label in Student.DEPARTMENT_CHOICES
        ]


class WaiverForm(forms.Form):
    reason = forms.CharField(
        required=False, max_length=200, widget=TEXTAREA,
        initial='Scholarship waiver approved.',
    )


# ---------------------------------------------------------------------------
# Grades
# ---------------------------------------------------------------------------
class GradeForm(StyledModelForm):
    class Meta:
        model = Grade
        fields = (
            'assignment_marks', 'midterm_marks', 'lab_marks', 'final_marks',
            'remarks',
        )

    def clean(self):
        cleaned = super().clean()
        maximums = {
            'assignment_marks': Decimal('20'),
            'midterm_marks': Decimal('30'),
            'lab_marks': Decimal('20'),
            'final_marks': Decimal('30'),
        }
        for field, maximum in maximums.items():
            value = cleaned.get(field)
            if value is not None and value > maximum:
                self.add_error(field, f'Maximum is {maximum}.')
        return cleaned

    def save(self, commit=True):
        grade = super().save(commit=False)
        grade.use_components = True
        if commit:
            grade.save()
        return grade


class GradeBatchEntryForm(forms.Form):
    """Dynamic component-mark form for every enrollment in a course."""

    def __init__(self, *args, enrollments=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.enrollments = list(enrollments or [])
        for enrollment in self.enrollments:
            prefix = f'e{enrollment.pk}'
            grade = getattr(enrollment, 'grade', None)
            self.fields[f'{prefix}_assignment'] = forms.DecimalField(
                max_digits=5, decimal_places=2, max_value=20, min_value=0,
                required=False, initial=getattr(grade, 'assignment_marks', 0),
                widget=forms.NumberInput(attrs={'class': 'erp-input w-20', 'step': '0.5'}),
            )
            self.fields[f'{prefix}_midterm'] = forms.DecimalField(
                max_digits=5, decimal_places=2, max_value=30, min_value=0,
                required=False, initial=getattr(grade, 'midterm_marks', 0),
                widget=forms.NumberInput(attrs={'class': 'erp-input w-20', 'step': '0.5'}),
            )
            self.fields[f'{prefix}_lab'] = forms.DecimalField(
                max_digits=5, decimal_places=2, max_value=20, min_value=0,
                required=False, initial=getattr(grade, 'lab_marks', 0),
                widget=forms.NumberInput(attrs={'class': 'erp-input w-20', 'step': '0.5'}),
            )
            self.fields[f'{prefix}_final'] = forms.DecimalField(
                max_digits=5, decimal_places=2, max_value=30, min_value=0,
                required=False, initial=getattr(grade, 'final_marks', 0),
                widget=forms.NumberInput(attrs={'class': 'erp-input w-20', 'step': '0.5'}),
            )

    @transaction.atomic
    def save(self, actor=None):
        created, updated = 0, 0
        for enrollment in self.enrollments:
            prefix = f'e{enrollment.pk}'
            grade, was_created = Grade.objects.get_or_create(enrollment=enrollment)
            grade.use_components = True
            grade.assignment_marks = self.cleaned_data.get(f'{prefix}_assignment') or 0
            grade.midterm_marks = self.cleaned_data.get(f'{prefix}_midterm') or 0
            grade.lab_marks = self.cleaned_data.get(f'{prefix}_lab') or 0
            grade.final_marks = self.cleaned_data.get(f'{prefix}_final') or 0
            grade.moderation_status = 'pending'
            if actor is not None:
                grade.moderated_by = None
            grade.save()
            created += int(was_created)
            updated += int(not was_created)
        return created, updated


class ModerationForm(forms.Form):
    ids = forms.MultipleChoiceField(widget=forms.MultipleHiddenInput)
    decision = forms.ChoiceField(choices=Grade.MODERATION_CHOICES, widget=SELECT)

    def __init__(self, *args, choices=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['ids'].choices = [(str(pk), str(pk)) for pk in (choices or [])]
