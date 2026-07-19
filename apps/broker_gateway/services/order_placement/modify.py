from collections import defaultdict

from apps.broker_gateway.models import BrokerOrderBookModel
from apps.users.models import ClientProfile

from .helper import handle_order_placement_request_wrapper

def modify_order(modify_request:defaultdict):

    if len(list(modify_request.keys())) == 0:
        return [], []
    
    modify_response = handle_order_placement_request_wrapper(modify_request, "MODIFY")

    response_list = []

    for username in modify_request.keys():

        username_modify_request_list = modify_request[username]
        username_modify_response_list = modify_response[username]

        for username_modify_request, username_modify_response in zip(username_modify_request_list, username_modify_response_list):

            print("username_modify_request")
            print(username_modify_request)
            print("username_modify_response")
            print(username_modify_response)
            print("###############################################")

            create_bulk_order_entry = False

            if username_modify_response["status"] == False:
                
                response_list.append({
                    "broker_client_code" : username_modify_request["broker_client_code"],
                    "exchange_trading_symbol" : username_modify_request["exchange_trading_symbol"],
                    "transaction_type" : username_modify_request["transaction_type"],
                    "status" : "Order Not Modified",
                    "reason" : username_modify_response["message"]
                })

            else:
                
                client = ClientProfile.objects.get(user__username=username)

                username_modify_response = username_modify_response["details"]

                broker_order_book_entry = BrokerOrderBookModel.objects.get(
                    broker_order_id = username_modify_response["broker_order_id"],
                    client = client
                )

                broker_order_book_entry.order_type = username_modify_request["order_type"]
                broker_order_book_entry.order_price = username_modify_response["order_price"]
                broker_order_book_entry.trigger_price = username_modify_response["trigger_price"]
                broker_order_book_entry.order_quantity = username_modify_response["order_quantity"]
                broker_order_book_entry.disclosed_quantity = username_modify_response["disclosed_quantity"]

                broker_order_book_entry.average_traded_price = username_modify_response["average_traded_price"]
                broker_order_book_entry.traded_quantity = username_modify_response["traded_quantity"]

                broker_order_book_entry.product_type = username_modify_response["product_type"]
                broker_order_book_entry.validity = username_modify_request["validity"]

                broker_order_book_entry.status = username_modify_response["order_status"]
                broker_order_book_entry.remarks = username_modify_response["remarks"]

                broker_order_book_entry.save()

                if username_modify_response["order_status"] not in ["OPEN", "COMPLETED"]:

                    response_list.append({
                        "broker_client_code" : username_modify_request["broker_client_code"],
                        "exchange_trading_symbol" : username_modify_request["exchange_trading_symbol"],
                        "transaction_type" : username_modify_request["transaction_type"],
                        "broker_order_id" : username_modify_response["broker_order_id"],
                        "order_quantity" : username_modify_request["order_quantity"],
                        "status" : username_modify_response["order_status"],
                        "remarks" : username_modify_response["remarks"],
                    })
                else:
                    response_list.append({
                        "broker_client_code": username_modify_request["broker_client_code"],
                        "exchange_trading_symbol": username_modify_request["exchange_trading_symbol"],
                        "transaction_type": username_modify_request["transaction_type"],
                        "broker_order_id": username_modify_response["broker_order_id"],
                        "order_quantity": username_modify_request["order_quantity"],
                        "status": username_modify_response["order_status"],
                        "remarks": username_modify_response["remarks"],
                    })


    print(f"modify order response {response_list}")
    return response_list
