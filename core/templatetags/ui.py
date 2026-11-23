"""Template helpers for the shared look. Use them with {% load ui %}.

Django draws form fields as plain <input>/<select> tags with no CSS classes.
Bootstrap needs classes such as "form-control" to style them, so these
filters add the right class to each field. partials/form.html uses them.
"""
from django import forms, template

register = template.Library()

# Widgets that Bootstrap styles as tick boxes or radio buttons.
CHECK_WIDGETS = (forms.CheckboxInput, forms.RadioSelect, forms.CheckboxSelectMultiple)


@register.filter
def bootstrap(field):
    """Render a form field with the matching Bootstrap class.

    Example: {{ form.email|bootstrap }}
    """
    widget = field.field.widget
    if isinstance(widget, CHECK_WIDGETS):
        css = 'form-check-input'
    elif isinstance(widget, forms.Select):  # also covers SelectMultiple
        css = 'form-select'
    else:
        css = 'form-control'
    if field.errors:
        css += ' is-invalid'  # red border
    existing = widget.attrs.get('class', '')
    return field.as_widget(attrs={'class': f'{existing} {css}'.strip()})


@register.filter
def is_checkbox(field):
    """True for a single tick box, which Bootstrap lays out with its label on the right."""
    return isinstance(field.field.widget, forms.CheckboxInput)
