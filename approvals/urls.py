from django.urls import path

from . import views

app_name = 'approvals'

urlpatterns = [
    path('', views.approval_list, name='list'),
    path(
        'requests/<int:request_pk>/assign/',
        views.approval_assign,
        name='assign',
    ),
    path('<int:pk>/', views.approval_detail, name='detail'),
    path('<int:pk>/decide/', views.approval_decide, name='decide'),
]
