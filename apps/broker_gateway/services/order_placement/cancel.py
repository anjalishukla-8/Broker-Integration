from collections import defaultdict

from apps.broker_gateway.models import BrokerOrderBookModel
from apps.users.models import ClientProfile

from .helper import handle_order_placement_request_wrapper

def cancel_order(cancel_request:defaultdict):
    
    if len(list(cancel_request.keys())) == 0:
        return [], []
    
    cancel_response = handle_order_placement_request_wrapper(cancel_request, "CANCEL")

    response_list = []

    for username in cancel_request.keys():

        username_cancel_request_list = cancel_request[username]
        username_cancel_response_list = cancel_response[username]

        for username_cancel_request, username_cancel_response in zip(username_cancel_request_list, username_cancel_response_list):
            
            print(username_cancel_request)
            print(username_cancel_response)
            print("###############################################")

            if username_cancel_response["status"] == False:
                
                response_list.append({
                    "broker_client_code" : username_cancel_request["broker_client_code"],
                    "broker_order_id" : username_cancel_request["broker_order_id"],
                    "exchange_trading_symbol" : username_cancel_request["exchange_trading_symbol"],
                    "transaction_type" : username_cancel_request["transaction_type"],
                    "status" : "Order Not Cancelled",
                    "reason" : username_cancel_response["message"]
                })

            else:

                client = ClientProfile.objects.get(user__username=username)

                username_cancel_response = username_cancel_response["details"]

                broker_order_book_entry = BrokerOrderBookModel.objects.get(
                    broker_order_id = username_cancel_response["broker_order_id"],
                    client = client
                )

                broker_order_book_entry.status = username_cancel_response["order_status"]
                broker_order_book_entry.save()

    return response_list
