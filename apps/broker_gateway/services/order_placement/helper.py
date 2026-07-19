from asgiref.sync import sync_to_async
import asyncio
import pandas as pd

from apps.broker_gateway.utilities.get_broker_gateway import get_broker_gateway

from apps.broker_gateway.broker_constants import angel_one_instrument_master_file_path

from apps.users.models import ClientProfile
import logging
from datetime import datetime

logger = logging.getLogger("OrderPlacementService")
broker_gateway_dict = {}

handler = logging.FileHandler(f"CommonBrokerLogs/{datetime.now().strftime('%d%m%Y')}/order_placement.log", mode='a')
handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))

logger.addHandler(handler)
logger.propagate = False
logger.setLevel(logging.INFO)

async def handle_order_placement_request(order_request, request_type):

    broker_gateway_dict = {}

    broker_instrument_master_cache = {}

    order_action_task = []

    for row in order_request:

        client = row["client"]
        order_list = row["order_list"]

        print(f"Client Profile- {await sync_to_async(lambda: client.user.username)()}")
        print(f"{request_type} Order Details - {order_list}")

        if client.broker_name not in broker_gateway_dict:

            broker_gateway = get_broker_gateway(client.broker_name)

            broker_gateway_dict[client.broker_name] = broker_gateway

        broker_gateway = broker_gateway_dict[client.broker_name]

        if client.broker_name == "ANGELONE":

            if client.broker_name not in broker_instrument_master_cache:
                broker_instrument_master_cache[client.broker_name] = pd.read_csv(angel_one_instrument_master_file_path)

        else:

            if client.broker_name not in broker_instrument_master_cache:
                broker_instrument_master_cache[client.broker_name] = None

        client_gateway = broker_gateway(client=client, log_type="OrderPlacementService", instrument_master=broker_instrument_master_cache[client.broker_name])
        if request_type == "NEW":
            order_action_task.append(client_gateway.order_placement_request(order_list))

        elif request_type == "MODIFY":
            order_action_task.append(client_gateway.order_modification_request(order_list))

        elif request_type == "CANCEL":
            order_action_task.append(client_gateway.order_cancellation_request(order_list))

    return await asyncio.gather(*order_action_task)

def handle_order_placement_request_wrapper(order_request, request_type):
    
    print(f"Request for {request_type}")
    print(order_request)

    client_order_request_list = []

    for username, value in order_request.items():

        client_order_request_list.append({
            "client" : ClientProfile.objects.get(user__username=username),
            "order_list" : value
        })

    response_list = asyncio.run(handle_order_placement_request(client_order_request_list, request_type))
    response_dict = {}

    for response in response_list:

        response_dict[response["client_username"]] = response["response_list"]

    return response_dict
