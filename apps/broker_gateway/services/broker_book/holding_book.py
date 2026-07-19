from rest_framework.response import Response
from rest_framework import status

from apps.broker_gateway.models import BrokerHoldingBookModel, InstrumentMasterModel

def get_holding_book(request):

    filtered_holdings = BrokerHoldingBookModel.objects.filter(client__master = request.user.trader_profile.master, client__is_active = True)

    book_rows = []

    for holding in filtered_holdings:

        try:

            instrument_master_entry = InstrumentMasterModel.objects.exclude(zerodha_instrument_token = '00000').get(
                exchange = holding.exchange,
                eq_isin = holding.eq_isin
            )

        except:

            print("Excluding", holding.exchange, holding.eq_isin)

            continue

        book_rows.append({
            
            "key" : f"{holding.client.broker_client_code}_{holding.exchange}_{holding.eq_isin}",

            "broker_client_code" : holding.client.broker_client_code,

            "exchange" : holding.exchange,
            "exchange_trading_symbol" : holding.exchange_trading_symbol,

            "eq_isin" : holding.eq_isin,
            "haircut" : holding.haircut,

            "total_quantity" : holding.total_quantity,
            "t1_quantity" : holding.t1_quantity,
            "collateral_quantity" : holding.collateral_quantity,

            "buy_price" : holding.buy_price,
            "buy_value" : holding.buy_value,

            "last_price" : holding.last_price,

            "current_value" : holding.current_value,
            "pnl" : holding.pnl,
            "pnl_pct" : holding.pnl_pct,

        })

    return Response({"book_rows" : book_rows}, status=status.HTTP_200_OK)    
