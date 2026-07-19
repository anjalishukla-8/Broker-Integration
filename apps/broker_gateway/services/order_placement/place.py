from collections import defaultdict
import traceback
import copy
from apps.broker_gateway.models import InstrumentMasterModel, BrokerOrderBookModel, BulkOrderModel
from apps.users.models import ClientProfile
from .helper import handle_order_placement_request_wrapper
from django.utils import timezone


def split_order(order_request:defaultdict):
    
    try:
        
        updated_order_request = defaultdict(list)

        for broker_client_code, client_order_list in order_request.items():

            for client_order in client_order_list:

                if "message" in client_order or client_order["exchange"] != "NFO":

                    updated_order_request[broker_client_code].append({**client_order})

                    continue

                to_trade_quantity = client_order["order_quantity"]

                quantity_multiplier = to_trade_quantity // client_order["nfo_freeze_quantity"]
                quantity_remainder = to_trade_quantity % client_order["nfo_freeze_quantity"]

                for _ in range(quantity_multiplier):

                    updated_order_request[broker_client_code].append({**client_order})

                    updated_order_request[broker_client_code][-1]["order_quantity"] = client_order["nfo_freeze_quantity"]

                if quantity_remainder == 0:
                    continue

                updated_order_request[broker_client_code].append({**client_order})

                updated_order_request[broker_client_code][-1]["order_quantity"] = quantity_remainder

        return updated_order_request

    except:

        print(f"Error in Order Splitting")

        traceback.print_exc()

        return order_request

def place_order(order_request:defaultdict):
    
    if len(list(order_request.keys())) == 0:
        return []
    
    order_request = split_order(order_request)

    order_response = handle_order_placement_request_wrapper(order_request, "NEW")

    request_list = []
    response_list = []

    instrument_master_dict = {}

    for username in order_request.keys():

        username_order_request_list = order_request[username]
        username_order_response_list = order_response[username]

        for username_order_request, username_order_response in zip(username_order_request_list, username_order_response_list):

            print("username_order_request")
            print(username_order_request)
            print("username_order_response")
            print(username_order_response)
            print("###############################################")

            create_bulk_order_entry = False

            client = ClientProfile.objects.get(user__username=username)

            if username_order_response["status"] == False:
                
                response_list.append({
                    "broker_client_code" : username_order_request["broker_client_code"],
                    "exchange_trading_symbol" : username_order_request["exchange_trading_symbol"],
                    "transaction_type" : username_order_request["transaction_type"],
                    "order_type": username_order_request["order_type"],
                    "order_price": username_order_request["order_price"],
                    "status" : "Order Not Placed",
                    "reason" : username_order_response["message"],
                    "message" : username_order_response["message"]
                })

                create_bulk_order_entry = True

            else:
                
                username_order_response = username_order_response["details"]

                instrument_master_key = f"{username_order_request['exchange']}_{username_order_request['exchange_trading_symbol']}"

                if instrument_master_key in instrument_master_dict:

                    instrument_master_entry = instrument_master_dict[instrument_master_key]

                else:

                    instrument_master_entry = InstrumentMasterModel.objects.exclude(zerodha_instrument_token="00000").get(exchange = username_order_request["exchange"], exchange_trading_symbol = username_order_request["exchange_trading_symbol"])

                    instrument_master_dict[instrument_master_key] = instrument_master_entry

                
                broker_order_book_entry, create = BrokerOrderBookModel.objects.get_or_create(
                    broker_order_id = username_order_response["broker_order_id"],
                    client = client
                )

                if create:

                    broker_order_book_entry.exchange = instrument_master_entry.exchange
                    broker_order_book_entry.exchange_token = instrument_master_entry.exchange_token
                    broker_order_book_entry.exchange_trading_symbol = instrument_master_entry.exchange_trading_symbol

                    broker_order_book_entry.symbol = instrument_master_entry.symbol
                    broker_order_book_entry.instrument_type = instrument_master_entry.instrument_type
                    broker_order_book_entry.strike_price = instrument_master_entry.strike_price
                    broker_order_book_entry.option_type = instrument_master_entry.option_type
                    broker_order_book_entry.expiry_date = instrument_master_entry.expiry_date

                    broker_order_book_entry.transaction_type = username_order_request["transaction_type"]

                broker_order_book_entry.is_amo = username_order_request["is_amo"]

                broker_order_book_entry.order_type = username_order_request["order_type"]
                broker_order_book_entry.order_price = username_order_response["order_price"]
                broker_order_book_entry.trigger_price = username_order_response["trigger_price"]
                broker_order_book_entry.order_quantity = username_order_response["order_quantity"]
                broker_order_book_entry.disclosed_quantity = username_order_response["disclosed_quantity"]

                broker_order_book_entry.average_traded_price = username_order_response["average_traded_price"]
                broker_order_book_entry.traded_quantity = username_order_response["traded_quantity"]

                broker_order_book_entry.product_type = username_order_request["product_type"]

                broker_order_book_entry.validity = username_order_request["validity"]

                broker_order_book_entry.order_timestamp = username_order_response["order_timestamp"]

                broker_order_book_entry.status = username_order_response["order_status"]
                broker_order_book_entry.remarks = username_order_response["remarks"]

                broker_order_book_entry.save()


                if username_order_response["order_status"] in ["OPEN", "COMPLETED"]:

                    response_list.append({
                        "broker_client_code" : username_order_request["broker_client_code"],
                        "exchange_trading_symbol" : username_order_request["exchange_trading_symbol"],
                        "transaction_type" : username_order_request["transaction_type"],
                        "order_type": username_order_request["order_type"],
                        "order_price": username_order_request["order_price"],
                        "broker_order_id" : username_order_response["broker_order_id"],
                        "status" : username_order_response["order_status"],
                        "message": f"ORDER {username_order_response['order_status']}"
                    })


                else:

                    response_list.append({
                        "broker_client_code" : username_order_request["broker_client_code"],
                        "exchange_trading_symbol" : username_order_request["exchange_trading_symbol"],
                        "transaction_type" : username_order_request["transaction_type"],
                        "order_type": username_order_request["order_type"],
                        "order_price": username_order_request["order_price"],
                        "broker_order_id" : username_order_response["broker_order_id"],
                        "status" : username_order_response["order_status"],
                        "remarks" : username_order_response["remarks"],
                        "message" : username_order_response['remarks'],
                    })

                    create_bulk_order_entry = True

            if create_bulk_order_entry:

                bulk_order_model_entry = BulkOrderModel.objects.create(
                    client = client,

                    exchange = username_order_request["exchange"],
                    exchange_trading_symbol = username_order_request["exchange_trading_symbol"],

                    transaction_type = username_order_request["transaction_type"],

                    order_type = username_order_request["requested_order_type"],
                    order_price = username_order_request["requested_order_price"],
                    trigger_price = username_order_request["requested_trigger_price"],
                    order_lot = username_order_request["order_quantity"] / username_order_request["lot_size"],
                    order_quantity = username_order_request["order_quantity"],
                    disclosed_quantity = username_order_request["disclosed_quantity"],

                    product_type = username_order_request["product_type"]
                )

                bulk_order_model_entry.save()

    return response_list
