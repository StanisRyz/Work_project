from django.urls import path

from . import guide_views

app_name = 'guide'
urlpatterns = [
    path('', guide_views.guide_index, name='index'),
    path('basics/', guide_views.guide_basics, name='basics'),
    path('<slug:slug>/', guide_views.guide_scenario, name='scenario'),
]
