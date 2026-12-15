# SANZA UNIVERSITY — Django Email Template Integration Guide

All five production email templates (`django_01_admission_offer.html` through `django_05_administration_circular.html`) are built with **table-based layout**, **100% inline CSS**, **Outlook MSO conditional wrappers**, and **mobile responsive media queries** (`@media only screen and (max-width: 620px)`).

## 1. Email Client Compatibility

- **Desktop Width:** Fixed `600px` outer table with `<!--[if mso]>` width enforcement for Microsoft Outlook.
- **Mobile Width:** Fluid `100%` width on viewports `<= 620px` with responsive cell padding.
- **Typography:** `'Playfair Display', Georgia, 'Times New Roman', serif` for headings and `'Inter', Arial, Helvetica, sans-serif` for body copy (graceful fallback to Georgia and Arial in Outlook/Gmail).
- **Zero External JS / CSS Frameworks:** No Tailwind CDN or `<script>` tags; all styles are inlined for Gmail, Outlook, Yahoo Mail, and Apple Mail.
- **Assets:** Replace `../images/sanza_university_emblem.jpg` with your production `https://` CDN or `{{ STATIC_URL }}` absolute URL before sending.

## 2. Sending Emails in Django (`EmailMultiAlternatives`)

```python
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.html import strip_tags

def send_sanza_email(subject: str, to_email: str, template_name: str, context: dict):
    html_content = render_to_string(template_name, context)
    text_content = strip_tags(html_content)

    msg = EmailMultiAlternatives(
        subject=subject,
        body=text_content,
        from_email="SANZA UNIVERSITY <noreply@example-university.ac.in>",
        to=[to_email],
    )
    msg.attach_alternative(html_content, "text/html")
    msg.send()
```

## 3. Context Variables by Template

### Template 01 — Admission Offer (`django_01_admission_offer.html`)
- `student_name`, `application_id`, `programme_name`, `department`, `academic_year`, `admission_status`, `admission_deadline`, `admission_confirmation_url`

### Template 02 — Student Official Notification (`django_02_student_notification.html`)
- `student_name`, `notification_id`, `notification_date`, `department`, `notification_category`, `subject`, `important_deadline`, `notification_message_body`, `notification_portal_url`

### Template 03 — Examination & Results (`django_03_examination_results.html`)
- `student_name`, `register_number`, `programme`, `semester`, `examination_name`, `examination_date`, `academic_year`, `result_status`, `examination_portal_url`

### Template 04 — Faculty Official Communication (`django_04_faculty_communication.html`)
- `reference_number`, `faculty_name`, `employee_id`, `department`, `designation`, `issuing_authority`, `issue_date`, `subject`, `official_document_url`

### Template 05 — Administrative Circular (`django_05_administration_circular.html`)
- `recipient_group`, `circular_number`, `reference_id`, `issuing_department`, `issuing_authority`, `issue_date`, `effective_date`, `subject`, `response_deadline`, `circular_body_content`, `circular_document_url`, `signatory_name`, `signatory_role`
