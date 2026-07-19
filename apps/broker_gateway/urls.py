from django.urls import path

from . import views

urlpatterns = [
    path("clients/<int:client_id>/generate-token/", views.generate_token_for_client, name="generate_token_for_client"),

    path("broker-book/", views.broker_book_view, name="broker_book_view"),

    path("get-quote-data/", views.get_quote_data, name="get_quote_data"),

    path("get-order-initiation-scrip-info/", views.get_order_initiaion_scrip_info, name="get_order_initiaion_scrip_info"),

    path("order-initiate/", views.order_initiate, name="order_initiate"),

    path("bulk-order/", views.bulk_order_view, name="bulk_order_view"),

    path("order-modification/", views.order_modification_view, name="order_modification_view"),

    path("repeat-order/", views.repeat_order_view, name="repeat_order_view"),

    path("client-funds-data/", views.client_funds_data, name="client-funds-data"),

    path("client-health-data/", views.client_health_data, name="client-funds-data"),

    path("broker-redirect-url/<str:broker_name>/<str:broker_client_code>/", views.generate_broker_redirect_url, name="broker_redirect_url"),

    path("clients/<int:client_id>/get-verify-client/", views.verify_clients_broker_details, name="verify_clients_broker_details"),

    path("broker/callback/", views.broker_callback, name="broker_callback"),

    path("baskets/", views.baskets, name="baskets"),

    path("client-baskets/", views.add_clients_in_basket, name="add_client_basket"),

    path("get-basket-clients/", views.get_basket_clients, name="get_basket_clients"),

    path("remove-basket/<uuid:basket_id>/", views.delete_basket, name="delete_basket"),

    path("remove-basket-clients/", views.delete_clients_in_basket, name="delete_basket_clients"),

    path("get-clients-with-margin/", views.get_clients_with_margin, name="get_clients_with_margin"),

    path("square-off/", views.square_off, name="square_off"),

    path("add-more/", views.add_more_positions, name="add_more_positions"),

]
