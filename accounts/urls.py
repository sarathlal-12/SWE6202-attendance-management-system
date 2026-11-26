from django.urls import path

from . import views

app_name = 'accounts'
urlpatterns = [
    path('', views.user_list, name='user-list'),
    path('add/', views.user_add, name='user-add'),
    path('<int:pk>/edit/', views.user_edit, name='user-edit'),
]
