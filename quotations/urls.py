from django.urls import path

from . import views

app_name = 'quotations'

urlpatterns = [
    path('', views.quotation_list, name='list'),
    path(
        'requests/<int:request_pk>/new/',
        views.quotation_create,
        name='create',
    ),
    path('attachments/<int:pk>/', views.attachment_download, name='attachment-download'),
    path('<int:pk>/', views.quotation_detail, name='detail'),
]
