from django.urls import path

from . import views

urlpatterns = [
    path('table-schema/<str:table_name>/', views.table_schemas, name="table_schema"),

    path('download-excel/<str:export_type>/', views.download_excel, name="download_excel"),

]