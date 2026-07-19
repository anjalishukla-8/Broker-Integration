from zoneinfo import ZoneInfo

from rest_framework.response import Response
from rest_framework import status

from apps.broker_gateway.models import BrokerTradeBookModel, InstrumentMasterModel

def get_trade_book(request):

    filtered_trades = BrokerTradeBookModel.objects.filter(client__master = request.user.trader_profile.master, client__is_active = True)

    book_rows = []

    print(filtered_trades)

    for trade in filtered_trades:

        try:

            instrument_master_entry = InstrumentMasterModel.objects.exclude(zerodha_instrument_token = '00000').get(
                exchange = trade.exchange,
                exchange_trading_symbol = trade.exchange_trading_symbol
            )

        except:

            print("Excluding", trade.exchange, trade.exchange_trading_symbol)

            continue

        trade_timestamp = trade.trade_timestamp.astimezone(ZoneInfo("Asia/Kolkata")).strftime("%Y-%m-%d %H:%M:%S")

        book_rows.append({
            
            "key" : f"{trade.broker_order_id}_{trade.broker_trade_id}_{trade.client.broker_client_code}_{trade_timestamp}",

            "broker_order_id" : trade.broker_order_id,
            "broker_trade_id" : trade.broker_trade_id,
            "broker_client_code" : trade.client.broker_client_code,

            "exchange" : trade.exchange,
            "exchange_trading_symbol" : trade.exchange_trading_symbol,

            "transaction_type" : trade.transaction_type,

            "traded_price" : trade.traded_price,
            "traded_quantity" : trade.traded_quantity,

            "product_type" : trade.product_type,

            "lot_size" : instrument_master_entry.lot_size,

            "trade_timestamp" : trade_timestamp

        })

    return Response({"book_rows" : book_rows}, status=status.HTTP_200_OK)    
