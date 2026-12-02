"""Template helpers for the shared look. Use them with {% load ui %}.

Django draws form fields as plain <input>/<select> tags with no CSS classes.
Bootstrap needs classes such as "form-control" to style them, so these
filters add the right class to each field. partials/form.html uses them.
"""
from django import forms, template
from django.utils.html import format_html, format_html_join

register = template.Library()


def choice_list(field, css):
    """Render a list of tick boxes or radio buttons, one Bootstrap row per choice.

    Django would put the class on the box around the list too, and Bootstrap
    would shrink the whole list to the size of one tick box (SCRUM-102).
    """
    rows = []
    for choice in field.subwidgets:
        attrs = choice.data['attrs']
        attrs['class'] = f"{attrs.get('class', '')} {css}".strip()
        rows.append((choice.tag(), choice.id_for_label, choice.choice_label))
    return format_html('<div id="{}">{}</div>', field.auto_id, format_html_join(
        '', '<div class="form-check">{}<label class="form-check-label" for="{}">{}</label></div>', rows,
    ))


@register.filter
def bootstrap(field):
    """Render a form field with the matching Bootstrap class.

    Example: {{ form.email|bootstrap }}
    """
    widget = field.field.widget
    is_list = isinstance(widget, (forms.RadioSelect, forms.CheckboxSelectMultiple))
    if is_list or isinstance(widget, forms.CheckboxInput):
        css = 'form-check-input'
    elif isinstance(widget, forms.Select):  # also covers SelectMultiple
        css = 'form-select'
    else:
        css = 'form-control'
    if field.errors:
        css += ' is-invalid'  # red border
    if is_list:
        return choice_list(field, css)
    existing = widget.attrs.get('class', '')
    return field.as_widget(attrs={'class': f'{existing} {css}'.strip()})


@register.filter
def is_checkbox(field):
    """True for a single tick box, which Bootstrap lays out with its label on the right."""
    return isinstance(field.field.widget, forms.CheckboxInput)
