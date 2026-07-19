from rest_framework.response import Response
from rest_framework import status

from apps.broker_gateway.models import BrokerPositionBookModel, InstrumentMasterModel

def get_position_book(request):
    
    filtered_positions = BrokerPositionBookModel.objects.filter(client__master = request.user.trader_profile.master, client__is_active = True)

    book_rows = []

    print(filtered_positions)

    for position in filtered_positions:

        try:
            instrument_master_entry = InstrumentMasterModel.objects.exclude(zerodha_instrument_token = '00000').get(
                exchange = position.exchange,
                exchange_trading_symbol = position.exchange_trading_symbol
            )

        except:

            print("Excluding", position.exchange, position.exchange_trading_symbol)

            continue

        book_rows.append({

            "key" : f"{position.client.broker_client_code}_{position.exchange}_{position.exchange_token}_{position.product_type}",

            "broker_client_code" : position.client.broker_client_code,

            "exchange" : position.exchange,
            "exchange_trading_symbol" : position.exchange_trading_symbol,

            "product_type" : position.product_type,

            "buy_quantity" : position.buy_quantity,
            "buy_price" : position.buy_price,
            "buy_value" : position.buy_value,

            "sell_quantity" : position.sell_quantity,
            "sell_price" : position.sell_price,
            "sell_value" : position.sell_value,

            "net_quantity" : position.net_quantity,
            "net_value" : position.net_value,

            "last_price" : position.last_price,

            "pnl" : position.pnl,

            "lot_size" : instrument_master_entry.lot_size,

        })

    return Response({"book_rows" : book_rows}, status=status.HTTP_200_OK)
