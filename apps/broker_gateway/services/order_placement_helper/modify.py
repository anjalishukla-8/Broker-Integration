from collections import defaultdict
import traceback

from apps.broker_gateway.services.order_placement.modify import modify_order

from apps.broker_gateway.services.order_placement_utilities.calculate_bid_ask_price import calculate_bid_ask_price

from apps.broker_gateway.models import BrokerOrderBookModel, InstrumentMasterModel
from apps.users.models import ClientProfile

def modify_orders_helper(to_modify_orders):

    if len(to_modify_orders) == 0:
        return []

    instrument_calculated_price = {}

    modify_request = defaultdict(list)

    for order in to_modify_orders:

        client = ClientProfile.objects.get(user__username = order["client_username"])

        try:
            broker_order_book_entry = BrokerOrderBookModel.objects.get(
                broker_order_id = order["broker_order_id"],
                client = client
            )

        except:
            
            modify_request[client.user.username].append({
                "broker_client_code" : order["broker_client_code"],
                "broker_name" : client.broker_name,

                "status" : "Order Not Modified",
                "message" : f"{order['broker_client_code']} | {client.user.username} | Broker Order Id ({order['broker_order_id']}) | Not found in database"

            })

            continue

        if broker_order_book_entry.status == "COMPLETED":
            continue

        try:

            instrument_master_entry = InstrumentMasterModel.objects.exclude(zerodha_instrument_token = '00000').get(
                exchange = broker_order_book_entry.exchange,
                exchange_trading_symbol = broker_order_book_entry.exchange_trading_symbol
            )

        except:
            
            modify_request[client.user.username].append({
                "broker_client_code" : order["broker_client_code"],
                "broker_name" : client.broker_name,

                "exchange" : broker_order_book_entry.exchange,
                "exchange_trading_symbol" : broker_order_book_entry.exchange_trading_symbol,

                "status" : "Order Not Modified",
                "message" : f"{order['broker_client_code']} | Broker Order Id ({order['broker_order_id']}) | Exchange ({broker_order_book_entry.exchange}) | Exchange Trading Symbol ({broker_order_book_entry.exchange_trading_symbol}) | Not found in database"

            })

            continue

        try:

            # To Work on this
            if order["order_type"] == "BID_ASK":

                order_type = "LIMIT"

                calculation_key = f"{instrument_master_entry.exchange_trading_symbol}_{instrument_master_entry.exchange}_{broker_order_book_entry.transaction_type}_{order['order_type']}"

                if calculation_key in instrument_calculated_price:
                    order_price = instrument_calculated_price[calculation_key]

                else:
                    order_price = calculate_bid_ask_price(order["transaction_type"], instrument_master_entry.exchange_trading_symbol, instrument_master_entry.exchange, float(order["order_price"]), instrument_master_entry)

                    instrument_calculated_price[calculation_key] = order_price

                trigger_price = 0

            elif order["order_type"] == "MARKET":

                order_type = "MARKET"
                order_price = 0
                trigger_price = 0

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

            modify_request[client.user.username].append({
                "broker_order_id" : broker_order_book_entry.broker_order_id,

                "broker_client_code" : client.broker_client_code,
                "broker_name" : client.broker_name,
        
                "exchange" : broker_order_book_entry.exchange,
                "exchange_token" : broker_order_book_entry.exchange_token,
                "exchange_trading_symbol" : broker_order_book_entry.exchange_trading_symbol,

                "transaction_type" : broker_order_book_entry.transaction_type,

                "is_amo" : broker_order_book_entry.is_amo,

                "order_type" : order_type,
                "order_price" : order_price,
                "trigger_price" : trigger_price,

                "order_quantity" : int(order["order_quantity"]),
                "disclosed_quantity" : disclosed_quantity,

                "product_type" : order["product_type"],
                "validity" : broker_order_book_entry.validity,
            })

        except Exception as e:

            print(f"Due to some issue order has not been modified for id {client.broker_client_code} | {client.broker_name} | {instrument_master_entry.exchange_trading_symbol} | {e}")

            traceback.print_exc()

            modify_request[client.user.username].append({
                "broker_client_code" : order["broker_client_code"],
                "broker_name" : client.broker_name,

                "exchange" : broker_order_book_entry.exchange,
                "exchange_trading_symbol" : broker_order_book_entry.exchange_trading_symbol,

                "order_type" : order["order_type"],
                "order_price" : order["order_price"],
                "trigger_price" : order["trigger_price"],

                "order_quantity" : order["order_quantity"],
                "disclosed_quantity" : order["disclosed_quantity"],

                "status" : "Order Not Modified",
                "message" : f"{order['broker_client_code']} | Broker Order Id ({order['broker_order_id']}) | Exchange ({broker_order_book_entry.exchange}) | Exchange Trading Symbol ({broker_order_book_entry.exchange_trading_symbol}) | Not found in database"

            })

    modify_response = modify_order(modify_request)

    print("finished modifying orders {}".format(modify_response))

    return modify_response
