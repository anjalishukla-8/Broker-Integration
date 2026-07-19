from collections import defaultdict
import traceback

from apps.broker_gateway.services.order_placement.cancel import cancel_order

from apps.broker_gateway.models import BrokerOrderBookModel, InstrumentMasterModel
from apps.users.models import ClientProfile

def cancel_orders_helper(to_cancel_orders):
    # order_response_err = []
    if len(to_cancel_orders) == 0:
        # order_response_err.append({
        #     "broker_client_code": "broker_client_code",
        #     "exchange_trading_symbol": "ABCD",
        #     "transaction_type": "BUY/SELL",
        #     "order_type": "LIMIT",
        #     "order_price": "0",
        #     "broker_order_id": "123456789",
        #     "status": "Order Not Cancelled",
        #     "message": "CAN'T CANCEL EMPTY ORDERS",
        # })
        return []
    
    cancel_request = defaultdict(list)
    cancel_response = []

    for order in to_cancel_orders:

        client = ClientProfile.objects.get(user__username = order["client_username"])

        try:
            broker_order_book_entry = BrokerOrderBookModel.objects.get(
                broker_order_id = order["broker_order_id"],
                client = client
            )

        except:
            
            cancel_request[client.user.username].append({
                "broker_client_code" : order["broker_client_code"],
                "broker_name" : client.broker_name,

                "status" : "Order Not Cancelled",
                "message" : f"{order['broker_client_code']} | {client.user.username} | Broker Order Id ({order['broker_order_id']}) | Not found in database"

            })

            continue

        if broker_order_book_entry.status != "OPEN":
            continue

        try:

            instrument_master_entry = InstrumentMasterModel.objects.exclude(zerodha_instrument_token = '00000').get(
                exchange = broker_order_book_entry.exchange,
                exchange_trading_symbol = broker_order_book_entry.exchange_trading_symbol
            )

        except:
            
            cancel_request[client.user.username].append({
                "broker_client_code" : order["broker_client_code"],
                "broker_name" : client.broker_name,

                "exchange" : broker_order_book_entry.exchange,
                "exchange_trading_symbol" : broker_order_book_entry.exchange_trading_symbol,

                "status" : "Order Not Cancelled",
                "message" : f"{order['broker_client_code']} | Broker Order Id ({order['broker_order_id']}) | Exchange ({broker_order_book_entry.exchange}) | Exchange Trading Symbol ({broker_order_book_entry.exchange_trading_symbol}) | Not found in database"

            })

            continue

        try:
            
            cancel_request[client.user.username].append({

                "broker_order_id" : broker_order_book_entry.broker_order_id,

                "broker_client_code" : client.broker_client_code,
                "broker_name" : client.broker_name,
        
                "exchange" : broker_order_book_entry.exchange,
                "exchange_token" : broker_order_book_entry.exchange_token,
                "exchange_trading_symbol" : broker_order_book_entry.exchange_trading_symbol,

                "transaction_type" : broker_order_book_entry.transaction_type,

                "is_amo" : broker_order_book_entry.is_amo,

                "order_type" : broker_order_book_entry.order_type,
                "order_price" : broker_order_book_entry.order_price,
                "trigger_price" : broker_order_book_entry.trigger_price,

                "order_quantity" : broker_order_book_entry.order_quantity,
                "disclosed_quantity" : broker_order_book_entry.disclosed_quantity,

                "product_type" : broker_order_book_entry.product_type,
                "validity" : broker_order_book_entry.validity,
            })

        except Exception as e:

            print(f"Due to some issue order has not been cancelled for id {client.broker_client_code} | {client.broker_name} | {instrument_master_entry.exchange_trading_symbol} | {e}")

            traceback.print_exc()

            cancel_request[client.user.username].append({
                "broker_client_code" : order["broker_client_code"],
                "broker_name" : client.broker_name,

                "broker_order_id" : order['broker_order_id'],

                "exchange" : broker_order_book_entry.exchange,
                "exchange_trading_symbol" : broker_order_book_entry.exchange_trading_symbol,

                "order_type" : order["order_type"],
                "order_price" : order["order_price"],
                "trigger_price" : order["trigger_price"],

                "order_quantity" : order["order_quantity"],
                "disclosed_quantity" : order["disclosed_quantity"],

                "status" : "Order Not Cancelled",
                "message" : f"{order['broker_client_code']} | Broker Order Id ({order['broker_order_id']}) | Exchange ({broker_order_book_entry.exchange}) | Exchange Trading Symbol ({broker_order_book_entry.exchange_trading_symbol}) | Not found in database"

            })

    cancel_response = cancel_order(cancel_request)

    return cancel_response
