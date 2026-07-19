from rest_framework.response import Response
from rest_framework import status

from apps.broker_gateway.models import BulkOrderModel, InstrumentMasterModel

def get_orders(request):
    
    filtered_orders = BulkOrderModel.objects.filter(client__master = request.user.trader_profile.master, client__is_active = True)

    bulk_orders = []

    for order in filtered_orders:

        try:

            instrument_master_entry = InstrumentMasterModel.objects.exclude(zerodha_instrument_token = '00000').get(
                exchange = order.exchange,
                exchange_trading_symbol = order.exchange_trading_symbol
            )

        except:

            print("Excluding", order.exchange, order.exchange_trading_symbol)

            continue

        bulk_orders.append({
            "bulk_order_id" : order.id,

            "broker_client_code" : order.client.broker_client_code,

            "exchange" : order.exchange,
            "exchange_trading_symbol" : order.exchange_trading_symbol,

            "transaction_type" : order.transaction_type,

            "order_type" : order.order_type,
            "order_price" : order.order_price,
            "trigger_price" : order.trigger_price,
            "order_lot" : order.order_lot,
            "order_quantity" : order.order_quantity,
            "disclosed_quantity" : order.disclosed_quantity,

            "product_type" : order.product_type,

            "lot_size" : instrument_master_entry.lot_size,
            "validity" : order.validity

        })

    return Response({"bulk_orders" : bulk_orders}, status=status.HTTP_200_OK)
