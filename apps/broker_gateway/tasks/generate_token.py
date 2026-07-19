import asyncio
from celery import shared_task
from datetime import datetime

from apps.broker_gateway.utilities.get_broker_gateway import get_broker_gateway

from apps.users.models import ClientProfile

from apps.broker_gateway.utilities.trading_holidays import skip_if_holiday

async def run_async_task(request_list):
    return await asyncio.gather(*request_list)

@shared_task
@skip_if_holiday
def generate_all_broker_tokens():

    broker_gateway_dict = {}

    clients = ClientProfile.objects.filter(is_active = True)

    request_list = []

    for client in clients:

        try:

            if client.broker_name not in broker_gateway_dict:

                broker_gateway = get_broker_gateway(client.broker_name)

                broker_gateway_dict[client.broker_name] = broker_gateway

            broker_gateway = broker_gateway_dict[client.broker_name]

            client_gateway = broker_gateway(client, "AuthenticationService")

            request_list.append(client_gateway)
            
        except Exception as e:

            print(f"Token refresh failed for {client.user.username}: {str(e)}")

            client.refresh_from_db()

            client.update_last_endpoint_status(
                endpoint="authentication",
                status=False,
                error_type="code_error",
                message=str(e)
            )

            client.save()

    if len(request_list) == 0:

        print(f"No Client To Generate Token")

        return

    response_list = asyncio.run(run_async_task([client_gateway.authenticate() for client_gateway in request_list]))

    for client_gateway, token_response in zip(request_list, response_list):

        if token_response["status"] == False:

            print(f"Token Generation failed for {client_gateway.client.user.username}: {token_response['message']}")

            client.refresh_from_db()

            client.update_last_endpoint_status(
                endpoint="authentication",
                status=False,
                error_type="broker_error",
                message=str(e)
            )

            client.save()

        else:

            print(f"Token Generated for {client_gateway.client.user.username}")

            client.refresh_from_db()

            client.update_last_endpoint_status(
                endpoint="authentication",
                status=True,
            )

            client.save()

# generate_all_broker_tokens.delay()
