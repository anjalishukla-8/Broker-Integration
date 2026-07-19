import traceback
import copy
from rest_framework.response import Response
from rest_framework import status

from apps.broker_gateway.models import BulkOrderModel
from apps.users.models import ClientProfile

from apps.broker_gateway.services.order_placement_helper.initiate import initiate_orders


def place_orders(request):
    
    order_list = request.data["order_list"]

    to_place_orders = []

    order_response = []

    for order in order_list:

        try:
            bulk_order_entry = BulkOrderModel.objects.get(id = order["bulk_order_id"])

        except:

            order_response.append({
                "broker_client_code" : order["broker_client_code"],
                "exchange_trading_symbol" : order["exchange_trading_symbol"],
                "transaction_type" : order["transaction_type"],
                "order_type" : order["order_type"],
                "order_price" : order["order_price"],
                "broker_order_id": "1234567890",
                "status" : "Order Not Placed",
                "reason" : f"{order['bulk_order_id']} | {order['broker_client_code']} | {order['exchange_trading_symbol']} Bulk Order Entry Not Found",
            })

            continue

        try:
            client = ClientProfile.objects.get(broker_client_code = order["broker_client_code"], master = request.user.trader_profile.master)

        except:

            order_response.append({
                "broker_client_code" : order["broker_client_code"],
                "exchange_trading_symbol" : order["exchange_trading_symbol"],
                "transaction_type" : order["transaction_type"],
                "order_type" : order["order_type"],
                "order_price" : order["order_price"],
                "broker_order_id": "1234567890",
                "status" : "Order Not Placed",
                "reason" : f"Client Not under your Master",
            })

            continue

        initiate_order_payload = {
            "trader_requested_by" : request.user.username,
            "broker_client_code" : order["broker_client_code"],
            "exchange" : order["exchange"],
            "exchange_trading_symbol" : order["exchange_trading_symbol"],
            "transaction_type" : order["transaction_type"],
            "is_amo" : False,
            "order_type" : order["order_type"],
            "order_price" : order["order_price"],
            "trigger_price" : order["trigger_price"],
            "order_quantity" : order["order_quantity"],
            "disclosed_quantity" : order["disclosed_quantity"],
            "product_type" : order["product_type"],
            "lot_size" : order["lot_size"],
            "validity" : order["validity"].upper()
        }

        to_place_orders.append(initiate_order_payload)

    try:
        bulk_order_id_list = [order["bulk_order_id"] for order in order_list]

        BulkOrderModel.objects.filter(id__in=bulk_order_id_list).delete()

        placement_response = initiate_orders(to_place_orders)
        placement_response.extend(order_response)

        return Response({"status" : True, "placement_response" : placement_response}, status=status.HTTP_200_OK)

    except Exception as e:

        traceback.print_exc()

        return Response({"status" : False, "detail" : str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
