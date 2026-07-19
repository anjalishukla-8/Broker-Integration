from django.urls import path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from . import views

urlpatterns = [
    path("register/", views.register_user, name="register"),
    path('login/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('logout/', views.logout_view, name='logout'),

    # MASTER
    # path('master/', views.create_master, name='create_master'),
    path('user/', views.get_user_data, name='get_user_data'),


    # CRUD for Traders and Clients
    path('traders/', views.trader_list_create, name='trader_list_create'),
    path('traders/<int:trader_id>/', views.trader_update_delete, name='trader_update_delete'),
    path('trader/<int:trader_id>/change-password/', views.change_trader_password, name='change_trader_password'),
    path('clients/', views.client_list_create, name='client_list_create'),
    path('clients/<int:client_id>/', views.client_update_delete, name='client_update_delete'),
    path('client/<int:client_id>/change-password/', views.change_client_password, name='change_client_password'),


    # Getting Broker Requirements
    path('broker-requirements/', views.broker_requirements, name='broker_requirements'),


    # phone number otp
    path('verify-unique-username/', views.verify_unique_username, name='verify_unique_username'),

    path('upload-tokens/', views.upload_tokens, name='upload_tokens' ),

]
