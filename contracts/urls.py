from django.urls import path

from . import views

app_name = 'contracts'

urlpatterns = [
    path('', views.contract_list, name='list'),
    path(
        'requests/<int:request_pk>/new/',
        views.contract_create,
        name='create',
    ),
    path('attachments/<int:pk>/', views.attachment_download, name='attachment-download'),
    path('<int:pk>/', views.contract_detail, name='detail'),
    path('<int:pk>/close/', views.contract_close, name='close'),
]
