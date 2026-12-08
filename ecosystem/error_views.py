"""Render public errors without evaluating account or navigation context."""

from django.http import HttpResponseForbidden, HttpResponseNotFound
from django.template.loader import render_to_string
from django.views.decorators.cache import never_cache


@never_cache
def permission_denied(request, exception):
    return HttpResponseForbidden(render_to_string('403.html'))


@never_cache
def page_not_found(request, exception):
    return HttpResponseNotFound(render_to_string('404.html'))


@never_cache
def csrf_failure(request, reason=''):
    return HttpResponseForbidden(render_to_string('403_csrf.html'))
