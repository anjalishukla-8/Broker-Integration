import json
import redis
from django.conf import settings

from apps.broker_gateway.models import InstrumentMasterModel

from .round_to_nearest import round_to_nearest

def calculate_bid_ask_price(transaction_type, trading_symbol, exchange, bid_ask_value, instrument_master_entry = None):

    price_data_redis = redis.Redis.from_url(settings.PRICE_DATA_REDIS_URL)

    print(f"Calculating Bid Ask Calculation - {transaction_type} | {trading_symbol} | {exchange} | {bid_ask_value}")

    if instrument_master_entry == None:

        try:
            instrument_master_entry = InstrumentMasterModel.objects.get(
                zerodha_trading_symbol = trading_symbol,
                exchange = exchange
            )

        except:
            return 0

    instrument_master_key = f"{instrument_master_entry.exchange_token}_{instrument_master_entry.exchange}"

    quote = json.loads(price_data_redis.get(instrument_master_key).decode("utf-8"))

    best_bid_price = quote["depth"]["buy"][0]["price"]
    best_ask_price = quote["depth"]["sell"][0]["price"]

    adjustment_price = (best_ask_price - best_bid_price) * float(bid_ask_value) / 100

    if transaction_type.upper() in ['B', 'BUY']:

        calculated_price = best_bid_price + adjustment_price

        calculated_price = round_to_nearest(calculated_price, 0.05, "DOWN")

    else:

        calculated_price = best_ask_price - adjustment_price

        calculated_price = round_to_nearest(calculated_price, 0.05, "UP")

    return calculated_price
