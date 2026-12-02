from django.urls import path

from . import views

app_name = 'purchase_requests'

urlpatterns = [
    path('', views.request_list, name='list'),
    path('new/', views.request_create, name='create'),
    path('attachments/<int:pk>/', views.attachment_download, name='attachment-download'),
    path('<int:pk>/edit/', views.request_update, name='update'),
    path('<int:pk>/', views.request_detail, name='detail'),
]
