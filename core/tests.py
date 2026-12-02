"""Tests for SCRUM-81: the shared base page, role menu, libraries and partials."""
from django import forms
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_not_required
from django.shortcuts import render
from django.template.loader import render_to_string
from django.test import RequestFactory, TestCase, override_settings
from django.urls import include, path, reverse

User = get_user_model()
PASSWORD = 'a-strong-pass-123'

BOOTSTRAP_CSS = 'bootstrap@5.3.8/dist/css/bootstrap.min.css'
BOOTSTRAP_JS = 'bootstrap@5.3.8/dist/js/bootstrap.bundle.min.js'
CHART_JS = 'chart.js@4.5.0/dist/chart.umd.min.js'
HTMX = 'htmx.org@1.9.12/dist/htmx.min.js'


# ---- A tiny view and URL list used only by these tests -------------------------

@login_not_required
def page_with_messages(request):
    messages.success(request, 'Attendance saved.')
    messages.error(request, 'Something went wrong.')
    return render(request, 'home.html')


urlpatterns = [
    path('test/messages/', page_with_messages),
    path('', include('config.urls')),
]


class SampleForm(forms.Form):
    name = forms.CharField(help_text='Your full name.')
    module = forms.ChoiceField(choices=[('SWE6202', 'SWE6202')])
    agree = forms.BooleanField(label='I agree')


class ChoiceListForm(forms.Form):
    students = forms.MultipleChoiceField(
        choices=[('1', 'Sara Ahmed'), ('2', '<b>Rahul</b>')], widget=forms.CheckboxSelectMultiple)
    status = forms.ChoiceField(choices=[('P', 'Present'), ('A', 'Absent')], widget=forms.RadioSelect)


# ---- Tests ---------------------------------------------------------------------

class BasePageTests(TestCase):
    # Logged out, the only open page is the login page (SCRUM-12). It uses base.html.
    def test_base_page_loads_with_university_name_and_footer(self):
        response = self.client.get(reverse('login'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'base.html')
        self.assertContains(response, 'University of Greater Manchester – Academic Centre RAK')
        self.assertContains(response, 'UoGM RAK')  # short name shown on phones
        self.assertContains(response, '&copy; 2026 SWE6202 Group 4')

    def test_page_title_block(self):
        response = self.client.get(reverse('login'))
        self.assertContains(response, '<title>Log in · UoGM RAK</title>', html=False)

    def test_theme_css_is_loaded(self):
        response = self.client.get(reverse('login'))
        self.assertContains(response, '/static/css/theme.css', count=1)

    def test_mobile_layout_pieces_are_present(self):
        response = self.client.get(reverse('login'))
        self.assertContains(response, 'name="viewport" content="width=device-width, initial-scale=1"')
        self.assertContains(response, 'navbar-expand-lg')   # menu collapses below laptop width
        self.assertContains(response, 'navbar-toggler')     # the "hamburger" button on phones

    def test_each_library_is_included_exactly_once(self):
        response = self.client.get(reverse('login'))
        for library in (BOOTSTRAP_CSS, BOOTSTRAP_JS, CHART_JS, HTMX):
            with self.subTest(library=library):
                self.assertContains(response, library, count=1)


class RoleMenuTests(TestCase):
    def menu_for(self, **user_fields):
        user = User.objects.create_user(username='u1', password=PASSWORD, **user_fields)
        self.client.force_login(user)
        return self.client.get(reverse('home'))

    def test_logged_out_menu(self):
        response = self.client.get(reverse('login'))
        self.assertContains(response, '>Home</a>')
        self.assertContains(response, '>Login</a>')
        self.assertNotContains(response, '>Dashboard</a>')

    def test_admin_menu(self):
        response = self.menu_for(role=User.Role.ADMIN)
        for item in ('Dashboard', 'Timetable', 'Users', 'Reports'):
            self.assertContains(response, f'>{item}</a>')
        self.assertNotContains(response, '>Check In</a>')
        self.assertNotContains(response, '>Take Attendance</a>')
        self.assertNotContains(response, '>Login</a>')

    def test_staff_menu(self):
        response = self.menu_for(role=User.Role.STAFF, staff_level=User.StaffLevel.LECTURER)
        for item in ('Dashboard', 'My Classes', 'Take Attendance'):
            self.assertContains(response, f'>{item}</a>')
        self.assertNotContains(response, '>Users</a>')
        self.assertNotContains(response, '>Check In</a>')

    def test_student_menu(self):
        response = self.menu_for(role=User.Role.STUDENT)
        for item in ('Dashboard', 'My Attendance', 'Check In'):
            self.assertContains(response, f'>{item}</a>')
        self.assertNotContains(response, '>Users</a>')
        self.assertNotContains(response, '>Take Attendance</a>')

    def test_signed_in_user_and_role_are_shown(self):
        response = self.menu_for(role=User.Role.STUDENT, first_name='Aisha', last_name='Khan')
        self.assertContains(response, 'Aisha Khan (Student)')


@override_settings(ROOT_URLCONF='core.tests')
class MessagesTests(TestCase):
    def test_messages_show_as_bootstrap_alerts(self):
        response = self.client.get('/test/messages/')
        self.assertContains(response, 'Attendance saved.')
        self.assertContains(response, 'alert alert-success')
        self.assertContains(response, 'Something went wrong.')
        self.assertContains(response, 'alert alert-danger')  # "error" is shown red

    def test_no_message_box_when_there_are_no_messages(self):
        response = self.client.get(reverse('login'))
        self.assertNotContains(response, 'uni-messages')


class PartialTests(TestCase):
    def test_table_shows_headers_and_rows_inside_a_scroll_box(self):
        html = render_to_string('partials/table.html', {
            'headers': ['Student', 'Status'],
            'rows': [['Aisha', 'Present'], ['Omar', 'Absent']],
        })
        self.assertIn('table-responsive', html)  # scrolls inside the box, not the page
        self.assertInHTML('<th scope="col">Student</th>', html)
        self.assertInHTML('<td>Omar</td>', html)

    def test_table_shows_empty_text(self):
        html = render_to_string('partials/table.html', {'headers': ['A', 'B'], 'rows': [], 'empty_text': 'No classes today.'})
        self.assertIn('No classes today.', html)
        self.assertIn('colspan="2"', html)

    def test_button_as_link_and_as_button(self):
        link = render_to_string('partials/button.html', {'text': 'View', 'href': '/x/', 'style': 'accent'})
        self.assertInHTML('<a href="/x/" class="btn btn-accent">View</a>', link)
        button = render_to_string('partials/button.html', {'text': 'Save'})
        self.assertInHTML('<button type="submit" class="btn btn-primary">Save</button>', button)

    def test_form_gets_bootstrap_classes_and_csrf(self):
        request = RequestFactory().get('/')
        html = render_to_string('partials/form.html', {'form': SampleForm(), 'submit_text': 'Send'}, request=request)
        self.assertIn('csrfmiddlewaretoken', html)
        self.assertIn('class="form-control"', html)
        self.assertIn('class="form-select"', html)
        self.assertIn('class="form-check-input"', html)
        self.assertIn('Your full name.', html)
        self.assertIn('>Send</button>', html)

    def test_choice_lists_are_not_squashed(self):
        # SCRUM-102: the class belongs on each choice, not on the box around the list.
        html = render_to_string('partials/form.html', {'form': ChoiceListForm(initial={'students': ['1']})},
                                request=RequestFactory().get('/'))
        self.assertInHTML(
            '<div class="form-check"><input type="checkbox" name="students" value="1" checked'
            ' class="form-check-input" id="id_students_0">'
            '<label class="form-check-label" for="id_students_0">Sara Ahmed</label></div>', html)
        self.assertIn('<div id="id_students">', html)
        self.assertIn('<div id="id_status">', html)
        self.assertEqual(html.count('class="form-check-input"'), 4)
        self.assertIn('&lt;b&gt;Rahul', html)  # names are still escaped
        self.assertNotIn('<b>Rahul', html)

    def test_choice_lists_show_errors(self):
        html = render_to_string('partials/form.html', {'form': ChoiceListForm(data={})},
                                request=RequestFactory().get('/'))
        self.assertEqual(html.count('class="form-check-input is-invalid"'), 4)
        self.assertIn('This field is required.', html)

    def test_form_shows_errors(self):
        request = RequestFactory().get('/')
        form = SampleForm(data={})
        html = render_to_string('partials/form.html', {'form': form}, request=request)
        self.assertIn('is-invalid', html)
        self.assertIn('This field is required.', html)

    def test_get_form_has_no_csrf_token(self):
        request = RequestFactory().get('/')
        html = render_to_string('partials/form.html', {'form': SampleForm(), 'method': 'get'}, request=request)
        self.assertNotIn('csrfmiddlewaretoken', html)
