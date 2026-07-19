from zoneinfo import ZoneInfo

from rest_framework.response import Response
from rest_framework import status

from apps.broker_gateway.models import BrokerOrderBookModel, InstrumentMasterModel
from apps.broker_gateway.utilities.trading_holidays import check_prev_trading_day
from datetime import datetime, time
from django.utils import timezone

def get_order_book(request):
    
    required_order_status = request.GET["status"].upper()

    filtered_orders = BrokerOrderBookModel.objects.filter(client__master = request.user.trader_profile.master, client__is_active = True)

    if required_order_status != "ALL":

        if required_order_status == "OPEN":
            prev_date = check_prev_trading_day()
            prev_datetime = datetime.combine(prev_date, time(16,0,0))
            filtered_orders = filtered_orders.filter(status="OPEN", order_timestamp__gte=timezone.make_aware(prev_datetime)).order_by(
                "order_timestamp")
        else:
            filtered_orders = filtered_orders.filter(status = required_order_status, order_timestamp__date = timezone.localdate()).order_by(
                "order_timestamp")

    book_rows = []

    # print(filtered_orders)

    for order in filtered_orders:

        try:

            instrument_master_entry = InstrumentMasterModel.objects.exclude(zerodha_instrument_token = '00000').get(
                exchange = order.exchange,
                exchange_trading_symbol = order.exchange_trading_symbol
            )

        except:

            print("Excluding", order.exchange, order.exchange_trading_symbol)

            continue

        book_rows.append({
            
            "key" : f"{order.broker_order_id}_{order.client.broker_client_code}",

            "broker_order_id" : order.broker_order_id,
            "broker_client_code" : order.client.broker_client_code,

            "exchange" : order.exchange,
            "exchange_trading_symbol" : order.exchange_trading_symbol,

            "transaction_type" : order.transaction_type,

            "order_type" : order.order_type,
            "order_price" : order.order_price,
            "trigger_price" : order.trigger_price,

            "order_lot" : order.order_quantity // instrument_master_entry.lot_size,
            "order_quantity" : order.order_quantity,
            "disclosed_quantity" : order.disclosed_quantity,

            "average_traded_price" : order.average_traded_price,
            "traded_quantity" : order.traded_quantity,

            "product_type" : order.product_type,

            "lot_size" : instrument_master_entry.lot_size,

            "order_timestamp" : order.order_timestamp.astimezone(ZoneInfo("Asia/Kolkata")).strftime("%Y-%m-%d %H:%M:%S"),

            "status" : order.status,
            "remarks" : order.remarks

        })

    return Response({"book_rows" : book_rows}, status=status.HTTP_200_OK)    
