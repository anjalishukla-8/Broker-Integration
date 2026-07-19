from collections import defaultdict
import traceback

from apps.broker_gateway.services.order_placement.place import place_order

from apps.broker_gateway.services.order_placement_utilities.calculate_bid_ask_price import calculate_bid_ask_price

from apps.broker_gateway.models import InstrumentMasterModel, BulkOrderModel
from apps.users.models import ClientProfile, TraderProfile


def initiate_orders(to_place_orders: list) -> list:

    try:
        # abcd
        if len(to_place_orders) == 0:

            return []

        instrument_master_dict = {}

        instrument_calculated_price = {}

        trader_requested_dict = {}

        order_request = defaultdict(list)

        for order in to_place_orders:

            if order["trader_requested_by"] not in trader_requested_dict:

                trader = TraderProfile.objects.get(user__username = order["trader_requested_by"])

                trader_requested_dict[order["trader_requested_by"]] = trader

            else:
                trader = trader_requested_dict[order["trader_requested_by"]]

            client = ClientProfile.objects.get(broker_client_code = order["broker_client_code"], master = trader.master)

            instrument_master_key = f"{order['exchange']}_{order['exchange_trading_symbol']}"

            if instrument_master_key in instrument_master_dict:

                instrument_master_entry = instrument_master_dict[instrument_master_key]

            else:

                try:
                    instrument_master_entry = InstrumentMasterModel.objects.exclude(zerodha_instrument_token="00000").get(exchange = order["exchange"], exchange_trading_symbol = order["exchange_trading_symbol"])

                    instrument_master_dict[instrument_master_key] = instrument_master_entry

                except Exception as e:

                    print("here i m ")

                    order_request[client.user.username].append({
                        "broker_client_code" : client.broker_client_code,
                        "broker_name" : client.broker_name,
                        "exchange" : order["exchange"],
                        "exchange_trading_symbol" : order['exchange_trading_symbol'],
                        "transaction_type" : order["transaction_type"],
                        "is_amo" : order["is_amo"],
                        "order_type" : order["order_type"],
                        "order_price" : order["order_price"],
                        "trigger_price" : order["trigger_price"],
                        "requested_order_type" : order["order_type"],
                        "requested_order_price" : order["order_price"],
                        "requested_trigger_price" : order["trigger_price"],
                        "order_quantity" : order["order_quantity"],
                        "disclosed_quantity" : order["disclosed_quantity"],
                        "product_type" : order["product_type"],
                        "lot_size" : order["lot_size"],
                        "validity" : order["validity"],
                        "status" : "Order Not Placed",
                        "message" : f"{order['broker_client_code']} | Exchange ({order['exchange']}) | Trading Symbol ({order['exchange_trading_symbol']}) | Not found in database"
                    })

                    continue

            try:

                # To Work on this
                if order["order_type"] == "BID_ASK":
                    order_type = "LIMIT"
                    calculation_key = f"{instrument_master_entry.exchange_trading_symbol}_{instrument_master_entry.exchange}_{order['transaction_type']}_{order['order_type']}"
                    if calculation_key in instrument_calculated_price:
                        order_price = instrument_calculated_price[calculation_key]

                    else:
                        order_price = calculate_bid_ask_price(order["transaction_type"], instrument_master_entry.exchange_trading_symbol, instrument_master_entry.exchange, float(order["order_price"]), instrument_master_entry)
                        instrument_calculated_price[calculation_key] = order_price

                    trigger_price = 0

                # elif order["order_type"] == "MARKET":
                #     order_type = "MARKET"
                #     order_price = 0
                #     trigger_price = 0

                elif order["order_type"] == "LIMIT":
                    order_type = "LIMIT"
                    order_price = float(order["order_price"])
                    trigger_price = 0

                elif order["order_type"] == "STOPLOSS_MARKET":
                    order_type = "STOPLOSS_MARKET"
                    order_price = 0
                    trigger_price = float(order["trigger_price"])

                elif order["order_type"] == "STOPLOSS_LIMIT":
                    order_type = "STOPLOSS_LIMIT"
                    order_price = float(order["order_price"])
                    trigger_price = float(order["trigger_price"])

                else:
                    order_type = "LIMIT"
                    order_price = float(order["order_price"])
                    trigger_price = 0

                disclosed_quantity = int(order["disclosed_quantity"])

                if instrument_master_entry.exchange not in ["NSE", "BSE"] or instrument_master_entry.lot_size != 1:
                    disclosed_quantity = 0


                place_order_payload = {
                    "broker_client_code" : client.broker_client_code,
                    "broker_name" : client.broker_name,
                    "exchange" : instrument_master_entry.exchange,
                    "exchange_token" : instrument_master_entry.exchange_token,
                    "exchange_trading_symbol" : instrument_master_entry.exchange_trading_symbol,
                    "transaction_type" : order["transaction_type"],
                    "is_amo" : order["is_amo"],
                    "order_type" : order_type,
                    "order_price" : order_price,
                    "trigger_price" : trigger_price,
                    "requested_order_type" : order["order_type"],
                    "requested_order_price" : order["order_price"],
                    "requested_trigger_price" : order["trigger_price"],
                    "order_quantity" : int(order["order_quantity"]),
                    "disclosed_quantity" : disclosed_quantity,
                    "product_type" : order["product_type"],
                    "validity" : order["validity"],
                    "lot_size" : instrument_master_entry.lot_size,
                    "nfo_freeze_quantity" : instrument_master_entry.nfo_freeze_quantity,
                    "request_user" : trader.user.username,
                }

                order_request[client.user.username].append(place_order_payload)

            except Exception as e:

                print(f"Due to some issue order has not been placed for id {client.broker_client_code} | {client.broker_name} | {instrument_master_entry.exchange_trading_symbol} | {e}")

                traceback.print_exc()

                place_order_payload = {
                    "broker_client_code" : client.broker_client_code,
                    "broker_name" : client.broker_name,
                    "exchange" : order["exchange"],
                    "exchange_trading_symbol" : order['exchange_trading_symbol'],
                    "transaction_type" : order["transaction_type"],
                    "is_amo" : order["is_amo"],
                    "order_type" : order["order_type"],
                    "order_price" : order["order_price"],
                    "trigger_price" : order["trigger_price"],
                    "requested_order_type" : order["order_type"],
                    "requested_order_price" : order["order_price"],
                    "requested_trigger_price" : order["trigger_price"],
                    "order_quantity" : order["order_quantity"],
                    "disclosed_quantity" : order["disclosed_quantity"],
                    "product_type" : order["product_type"],
                    "lot_size" : order["lot_size"],
                    "validity" : order["validity"],
                    "status" : "Order Not Placed",
                    "message" : f"{order['broker_client_code']} | Exchange ({order['exchange']}) | Trading Symbol ({order['exchange_trading_symbol']}) | Error ({e})"
                }

                order_request[client.user.username].append(place_order_payload)

        order_response = place_order(order_request)

        return order_response
    except Exception as e:

        order_response = []

        trader_requested_dict = {}

        for order in to_place_orders:

            if order["trader_requested_by"] not in trader_requested_dict:

                trader = TraderProfile.objects.get(user__username = order["trader_requested_by"])

                trader_requested_dict[order["trader_requested_by"]] = trader

            else:
                trader = trader_requested_dict[order["trader_requested_by"]]

            client = ClientProfile.objects.get(broker_client_code = order["broker_client_code"], master = trader.master)

            bulk_order_model_entry = BulkOrderModel.objects.create(
                client=client,
                exchange=order["exchange"],
                exchange_trading_symbol=order["exchange_trading_symbol"],
                transaction_type=order["transaction_type"],
                order_type=order["order_type"],
                order_price=order["order_price"],
                trigger_price=order["trigger_price"],
                order_lot=int(order["order_quantity"]) / order["lot_size"],
                order_quantity=order["order_quantity"],
                disclosed_quantity=order["disclosed_quantity"],
                product_type=order["product_type"]
            )

            bulk_order_model_entry.save()

            order_response.append({
                "broker_client_code": order["broker_client_code"],
                "exchange_trading_symbol": order['exchange_trading_symbol'],
                "transaction_type": order['transaction_type'],
                "order_type": order['order_type'],
                "order_price": order['order_price'],
                "broker_order_id": "1234567890",
                "status": "Order Not Placed",
                "message": f"{str(e)}",
            })

        return order_response
