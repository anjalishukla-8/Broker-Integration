from functools import reduce
import json
from math import gcd
import requests

def calculate_strategy_builder(scrip_list, underlying_instrument_token):
    
    strategy_builder_scrip_list = []

    scrip_lot_list = []

    for scrip in scrip_list:

        strategy_builder_scrip_list.append({
            "instrument_token" : int(scrip["zerodha_instrument_token"]),
            "entry_price" : round(float(scrip["order_price"]), 2),
            "trade_action" : scrip["transaction_type"].title(),
            "quantity" : int(scrip["input_quantity"])
        })

        scrip_lot_list.append(int(scrip["input_quantity"]))

    base_quantity = reduce(gcd, scrip_lot_list) * int(scrip_list[0]["lot_size"])

    payload = {
        "underlying_token": underlying_instrument_token,
        "trades": strategy_builder_scrip_list,
        "manual_pnl": 0,
        "flags": {
            "enable_payoff_chart": False,
            "enable_payoff_table": False,
            "enable_trade_details": False,
            "enable_factor_booked_pnl": False,
            "greeks_multiply_by_lot_size": False,
            "greeks_multiply_by_number_of_lots": False,
            "per_trade_greeks_multiply_by_lot_size": False,
            "per_trade_greeks_multiply_by_number_of_lots": False,
            "per_trade_details_multiply_by_lot_size": False,
            "per_trade_details_multiply_by_number_of_lots": False
        }
    }

    headers = {
        'Content-Type': 'application/json'
    }

    print(payload)

    response = requests.request("POST", "https://oxide.sensibull.com/v1/compute/1/builder_v3", headers=headers, data=json.dumps(payload))

    print(response.text)

    builder_summary = response.json()["payload"]["summary"]

    breakeven_list = builder_summary["breakevens_at_expiry"]

    max_loss = round(builder_summary['max_loss'])
    max_profit = round(builder_summary['max_profit'])

    total_premium = round(builder_summary['total_premium'])
    premium_per_lot = round(total_premium / base_quantity, 2)

    underlying_price = builder_summary['underlying_price']

    return {
        'underlying_price' : underlying_price,
        'breakeven_list' : breakeven_list,
        'max_loss' : max_loss,
        'max_profit' : max_profit,
        'total_premium' : total_premium,
        'premium_per_lot' : premium_per_lot
    }
