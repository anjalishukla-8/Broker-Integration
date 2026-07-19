from doctest import master

import numpy as np
from apps.broker_gateway.tasks import common_all_broker_fetch_data_v1
from asgiref.sync import async_to_sync
from datetime import datetime, date
import io
import json
import pandas as pd
import redis
import traceback

from django.conf import settings
from django.http import HttpResponse

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework import status

from apps.broker_gateway.services.broker_book import broker_book_handlers

from apps.broker_gateway.services.bulk_order import bulk_order_action_handlers

from apps.broker_gateway.services.order_placement_helper.cancel import cancel_orders_helper
from apps.broker_gateway.services.order_placement_helper.modify import modify_orders_helper

from apps.broker_gateway.services.order_placement_utilities.calculate_strategy_builder import calculate_strategy_builder
from apps.broker_gateway.services.order_placement_utilities.get_margin_info import get_margin_info

from apps.broker_gateway.utilities.get_broker_gateway import get_broker_gateway

from apps.broker_gateway.models import InstrumentMasterModel, BrokerOrderBookModel, BrokerMarginStatementModel, \
    BasketCollectionsModel, BasketClientModel, BrokerHoldingBookModel, BrokerPositionBookModel

from apps.users.models import ClientProfile

from apps.broker_gateway.serializers import ClientFundsSerializer, BasketCreationSerializer, \
    AddClientsToBasketSerializer, GetAllBasketsSerializer, GetAllBasketClientsSerializer, \
    GetAllClientsWithMarginSerializer

from apps.users.permissions import IsMaster, IsTrader
from apps.broker_gateway.services.order_placement_helper.initiate import initiate_orders
from apps.broker_gateway.utilities.get_broker_redirect_url import get_redirect_url
from apps.broker_gateway.utilities.get_broker_login_url import BROKER_LOGIN_URL
from apps.users.serializers import ClientHealthSerializer
from apps.broker_gateway import broker_constants



@api_view(['POST'])
@permission_classes([IsAuthenticated, IsMaster])
def generate_token_for_client(request, client_id):
    try:
        client = ClientProfile.objects.get(id=client_id)
        print('GETTING CLIENT', client)
    except ClientProfile.DoesNotExist:
        return Response({"detail": "Client not found."}, status=status.HTTP_404_NOT_FOUND)

    # Ensure access control:
    user = request.user
    print("CURRENT USER", user)
    print("CURRENT CLIENT MASTER", client.master)
    print("CURRENT USER IS MASTER", user.is_master)
    if client.master != user and not user.is_master():
        return Response({"detail": "Unauthorized access."}, status=status.HTTP_403_FORBIDDEN)
    
    try:
        broker_gateway = get_broker_gateway(client.broker_name)
        print("BROKER GATEWAY", broker_gateway)
        client_gateway = broker_gateway(client, "AuthenticationService")
        print("CLIENT GATEWAY", client_gateway)
        token_response = async_to_sync(client_gateway.authenticate)()
        print("TOKEN RESPONSE", token_response)


        if token_response["status"] == False:

            print(f"Token Generation failed for {client_gateway.client.user.username}: {token_response['message']}")

            client.refresh_from_db()

            client.update_last_endpoint_status(
                endpoint="authentication",
                status=False,
                error_type="broker_error",
                message=str(token_response['message'])
            )
            client.save()
            
            return Response({"detail" : token_response["message"]}, status=status.HTTP_400_BAD_REQUEST)

        else:

            print(f"Token Generated for {client_gateway.client.user.username}")

            client.refresh_from_db()

            client.update_last_endpoint_status(
                endpoint="authentication",
                status=True,
            )
            client.save()

            return Response({"detail" : token_response["message"]}, status=status.HTTP_200_OK)

    except Exception as e:

        traceback.print_exc()

        print(f"Token refresh failed for {client.user.username}: {str(e)}")

        client.refresh_from_db()

        client.update_last_endpoint_status(
            endpoint="authentication",
            status=False,
            error_type="code_error",
            message=str(e)
        )

        client.save()
        return Response({
            "detail" : f"Token refresh failed for {client.user.username}",
            "error": str(e)
        }, status=status.HTTP_400_BAD_REQUEST)

@api_view(['GET'])
@permission_classes([IsAuthenticated, (IsMaster | IsTrader)])
def get_quote_data(request):

    print(request.GET)

    if request.GET['type'] == 'get_quote_drop_down_options':

        request_quote_data_list = json.loads(request.GET['request_quote_data_list'])

        print(request_quote_data_list)

        drop_down_options_list = []

        available_instruments = InstrumentMasterModel.objects.all().exclude(zerodha_instrument_token = '00000')

        for request_quote_data in request_quote_data_list:

            exchange = request_quote_data['exchange']
            segment = request_quote_data['segment']
            symbol = request_quote_data['symbol']
            option_type = request_quote_data['option_type']
            strike_price = request_quote_data['strike_price']
            expiry_date = request_quote_data['expiry_date']

            if exchange == '':
                exchange = 'NFO'

            if exchange in ['BSE', 'NSE']:

                filtered_instruments = available_instruments.filter(exchange = exchange)

                unique_segment_options = sorted([i[0] for i in filtered_instruments.values_list('zerodha_segment').distinct()])

                if segment == '':
                    segment = unique_segment_options[0]

                filtered_instruments = filtered_instruments.filter(zerodha_segment = segment)

                unique_symbol_options = sorted([i[0] for i in filtered_instruments.values_list('symbol').distinct()])

                unique_option_type_options = sorted([i[0] for i in filtered_instruments.values_list('option_type').distinct()])

                unique_strike_price_options = sorted([i[0] for i in filtered_instruments.values_list('strike_price').distinct()])

                # unique_expiry_date_options = sorted([i[0] for i in filtered_instruments.values_list('expiry_date').distinct()])
                unique_expiry_date_options = []

            else:

                filtered_instruments = available_instruments.filter(exchange = exchange)

                unique_segment_options = sorted([i[0] for i in filtered_instruments.values_list('zerodha_segment').distinct()])

                if segment == '':
                    segment = unique_segment_options[0]

                unique_symbol_options = sorted([i[0] for i in filtered_instruments.values_list('symbol').distinct()])

                if symbol == '':
                    symbol = unique_symbol_options[0]

                if segment == 'NFO-OPT':
                    unique_option_type_options = ['CE', 'PE']

                else:
                    unique_option_type_options = ['FUT']

                if option_type == "":
                    option_type = unique_option_type_options[0]

                filtered_instruments = filtered_instruments.filter(zerodha_segment = segment, symbol = symbol, option_type = option_type)

                unique_expiry_date_options = sorted([i[0].strftime("%Y-%m-%d") for i in filtered_instruments.values_list('expiry_date').distinct()])

                if expiry_date == '':
                    expiry_date = unique_expiry_date_options[0]

                expiry_date = datetime.strptime(expiry_date, "%Y-%m-%d").date()

                filtered_instruments = filtered_instruments.filter(expiry_date = expiry_date)

                unique_strike_price_options = sorted([i[0] for i in filtered_instruments.values_list('strike_price').distinct()])

            drop_down_options_list.append({
                'unique_exchange_options' : ['NFO', 'BSE', 'NSE'],
                'unique_segment_options' : unique_segment_options,
                'unique_symbol_options' : unique_symbol_options,
                'unique_option_type_options' : unique_option_type_options,
                'unique_strike_price_options' : unique_strike_price_options,
                'unique_expiry_date_options' : unique_expiry_date_options
            })

        return Response({'quote_drop_down_options_list' : drop_down_options_list}, status=status.HTTP_200_OK)

    elif request.GET['type'] == 'get_quote_data':

        request_quote_data_list = json.loads(request.GET['request_quote_data_list'])

        print(request_quote_data_list)

        quote_data_list = []

        filtered_instruments = InstrumentMasterModel.objects.all().exclude(zerodha_instrument_token = '00000')

        price_data_redis = redis.Redis.from_url(settings.PRICE_DATA_REDIS_URL)

        for request_quote_data in request_quote_data_list:

            try:

                exchange = request_quote_data['exchange']
                segment = request_quote_data['segment']
                symbol = request_quote_data['symbol']
                option_type = request_quote_data['option_type']
                strike_price = request_quote_data['strike_price']
                expiry_date = request_quote_data['expiry_date']

                if strike_price == "":
                    strike_price = 0

                if exchange in ["NSE", "BSE"]:
                    option_type = "EQ"
                    expiry_date = date(2020, 1, 1)
                
                else:
                    expiry_date = datetime.strptime(expiry_date, "%Y-%m-%d").date()

                print(exchange, segment, symbol, option_type, strike_price, expiry_date)

                instrument_master_entry = filtered_instruments.get(
                    exchange = exchange,
                    zerodha_segment = segment,
                    symbol = symbol,
                    option_type = option_type,
                    strike_price = strike_price,
                    expiry_date = expiry_date
                )

                if instrument_master_entry.zerodha_segment == "INDICES":

                    price_data_key = f"{instrument_master_entry.exchange_token}_{instrument_master_entry.zerodha_segment}_{instrument_master_entry.exchange}"

                else:

                    price_data_key = f"{instrument_master_entry.exchange_token}_{instrument_master_entry.exchange}"

                quote_data_list.append(json.loads(price_data_redis.get(price_data_key)))

            except Exception as e:

                traceback.print_exc()

                print(e)

                return Response({"status" : False, "detail" : str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        return Response({'quote_data_list' : quote_data_list}, status=status.HTTP_200_OK)

@api_view(['GET'])
@permission_classes([IsAuthenticated, (IsMaster | IsTrader)])
def get_order_initiaion_scrip_info(request):

    scrip_list = json.loads(request.GET['request_scrip_list'])

    underlying_instrument_token = int(request.GET['request_underlying_instrument_token']) if request.GET['request_underlying_instrument_token'] != '' else ''

    try:
        strategy_builder_info = calculate_strategy_builder(scrip_list, underlying_instrument_token)

    except:
        traceback.print_exc()

        strategy_builder_info = False

    try:
        margin_info = get_margin_info(scrip_list)

    except:
        traceback.print_exc()

        margin_info = False

    return Response({"status" : True, "strategy_builder_info" : strategy_builder_info, "margin_info" : margin_info})
    
    return Response({"Sample" : "Ok"}, status=status.HTTP_200_OK)

@api_view(["POST"])
@permission_classes([IsAuthenticated, (IsMaster | IsTrader)])
def order_initiate(request):

    scrip_list = request.data["scrip_list"]
    client_multipliers = request.data["client_multipliers"]

    to_place_orders = []

    order_response = []

    for scrip in scrip_list:

        for broker_client_code, multiplier in client_multipliers.items():

            try:
                client = ClientProfile.objects.get(broker_client_code = broker_client_code, master = request.user.trader_profile.master)

            except:
                order_response.append({
                    "broker_client_code": broker_client_code,
                    "exchange_trading_symbol": scrip['trading_symbol'],
                    "transaction_type": scrip['transaction_type'],
                    "order_type": scrip['order_type'],
                    "order_price": scrip['order_price'],
                    "broker_order_id": "1234567890",
                    "status": "Order Not Placed",
                    "message": f"Client Not under your Master",
                })

                continue

            order_quantity = scrip["order_quantity"] * multiplier
            disclosed_quantity = scrip["disclosed_quantity"] * multiplier

            to_place_orders.append({
                "trader_requested_by" : request.user.username,
                "broker_client_code" : broker_client_code,
                "exchange" : scrip["exchange"],
                "exchange_trading_symbol" : scrip["trading_symbol"],
                "transaction_type" : scrip["transaction_type"],
                "is_amo" : False,
                "order_type" : scrip["order_type"],
                "order_price" : scrip["order_price"],
                "trigger_price" : scrip["trigger_price"],
                "order_quantity" : order_quantity,
                "disclosed_quantity" : disclosed_quantity,
                "product_type" : scrip["product_type"],
                "validity" : broker_constants.VALIDITY_IOC if scrip["validity"] == broker_constants.VALIDITY_IOC else broker_constants.VALIDITY_DAY,
                "lot_size" : scrip["lot_size"]
            })

    try:

        placement_response = initiate_orders(to_place_orders)

        placement_response.extend(order_response)

        return Response({"status" : True, "placement_response" : placement_response}, status=status.HTTP_200_OK)

    except Exception as e:

        traceback.print_exc()

        return Response({"status" : False, "placement_response" : order_response}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    return Response({'sample' : True}, status=status.HTTP_200_OK)

# @api_view(['GET'])
# @permission_classes([IsAuthenticated, (IsMaster | IsTrader)])
# def bulk_orders_data(request):
#     response = {}
#     if request.method == "GET":
#         print(request.user)

#         return Response({"data" : response}, status=status.HTTP_200_OK)
        

@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, (IsMaster | IsTrader)])
def bulk_order_view(request):

    if request.method == "GET":

        sample_df = pd.DataFrame([{
            "Broker Client Code" : "1010202040",
            "Transaction Type": "BUY | SELL",
            "Trading Symbol": "trading_symbol",
            "Lot \ Quantity": "0",
            "Disclosed Quantity %": "0",
            "Order Price": "0",
            "Exchange" : "BSE | NSE | NFO",
            "Order Type" : "BID ASK | MARKET | LIMIT | STOPLOSS LIMIT | STOPLOSS MARKET",
            "Product Type": "DELIVERY | INTRADAY | MARGIN",
            "Validity": "DAY | IOC"
        }])

        output = io.BytesIO()
        with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
            sample_df.to_excel(writer, index=False)

        response = HttpResponse(
            output.getvalue(),
            content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )

        response["Content-Disposition"] = 'attachment; filename="Sample Bulk Order.xlsx"'
        response["Access-Control-Expose-Headers"] = "Content-Disposition"

        return response

    else:

        action = request.data.get("action")
        handler = bulk_order_action_handlers.get(action)

        if not handler:
            return Response({"detail" : "Invalid Action"}, status=status.HTTP_400_BAD_REQUEST)
        
        return handler(request)

    return Response({"Sample" : "Ok"}, status=status.HTTP_200_OK)

@api_view(["POST"])
@permission_classes([IsAuthenticated, (IsMaster | IsTrader)])
def order_modification_view(request):

    action = request.data.get("action")
    print("MODIFY ACTION", action)

    if action == "modify":

        order_list = request.data["order_list"]
        print("ORDER LIST TO MODIFY", order_list)

        to_modify_orders = []

        for order in order_list:

            try:
                client = ClientProfile.objects.get(broker_client_code = order["broker_client_code"], master = request.user.trader_profile.master)

            except:

                continue

            to_modify_orders.append({
                "broker_order_id" : order["broker_order_id"],
                "broker_client_code" : client.broker_client_code,
                "client_username" : client.user.username,
                "order_type" : order["order_type"],
                "order_price" : order["order_price"],
                "trigger_price" : order["trigger_price"],
                "order_quantity" : order["order_quantity"],
                "disclosed_quantity" : order["disclosed_quantity"],
                "product_type" : order["product_type"]
            })

        try:

            modification_response = modify_orders_helper(to_modify_orders)
            print("MODIFICATION RESPONSE", modification_response)

            # print(modification_response)

            return Response({"status" : True, "modification_response" : modification_response}, status=status.HTTP_200_OK)
        
        except Exception as e:

            traceback.print_exc()

            print(e)

            return Response({"status" : False, "detail" : str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    elif action == "cancel":

        order_list = request.data["order_list"]
        print("ORDER TO BE CANCEL", order_list)

        to_cancel_orders = []
        order_response_err = []

        for order in order_list:

            try:
                client = ClientProfile.objects.get(broker_client_code = order["broker_client_code"], master = request.user.trader_profile.master)

            except:
                order_response_err.append({
                    "broker_client_code": order["broker_client_code"],
                    "exchange_trading_symbol": "ABCD",
                    "transaction_type": "BUY/SELL",
                    "order_type": "LIMIT",
                    "order_price": "0",
                    "broker_order_id": "123456789",
                    "status": "Order Not Placed",
                    "message": "CLIENT NOT FOUND",
                })
                continue

            to_cancel_orders.append({
                "broker_order_id" : order["broker_order_id"],
                "broker_client_code" : client.broker_client_code,
                "client_username" : client.user.username,
            })

        try:
            
            cancellation_response = cancel_orders_helper(to_cancel_orders)
            # cancellation_response.extend(order_response_err)
            return Response({"status" : True, "cancellation_response" : cancellation_response}, status=status.HTTP_200_OK)

        except Exception as e:

            traceback.print_exc()

            return Response({"status" : False, "cancellation_response" : order_response_err}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    else:
        return Response({"detail" : "Invalid Action"}, status=status.HTTP_400_BAD_REQUEST)

@api_view(['GET'])
@permission_classes([IsAuthenticated, (IsMaster | IsTrader)])
def broker_book_view(request):

    book_type = request.GET["type"]
    print("BROKER BOOK TYPE", book_type)

    handler = broker_book_handlers.get(book_type)
    print("HANDLER", handler)

    if not handler:
        return Response({"detail" : "Invalid Book Type"}, status=status.HTTP_400_BAD_REQUEST)
    
    return handler(request)


@api_view(["POST"])
@permission_classes([IsAuthenticated, (IsMaster | IsTrader)])
def repeat_order_view(request):
    try:
        order_list = request.data["order_list"]
        to_repeat_orders = []

        order_response_err = []
        required_keys = ["broker_client_code", "broker_order_id"]

        for order in order_list:
            if not all(key in order for key in required_keys):
                order_response_err.append({
                    "broker_client_code": order["broker_client_code"],
                    "exchange_trading_symbol": "ABCD",
                    "transaction_type": "BUY/SELL",
                    "order_type": "LIMIT",
                    "order_price": "0",
                    "broker_order_id": order['broker_order_id'],
                    "status": "Order Not Placed",
                    "message": "Missing one of the required fields: [ broker_client_code, broker_order_id ] ",
                })
                continue

            try:
                client = ClientProfile.objects.get(broker_client_code=order["broker_client_code"],
                                                   master=request.user.trader_profile.master)
            except ClientProfile.DoesNotExist:
                order_response_err.append({
                    "broker_client_code": order["broker_client_code"],
                    "exchange_trading_symbol": "ABCD",
                    "transaction_type": "BUY/SELL",
                    "order_type": "LIMIT",
                    "order_price": "0",
                    "broker_order_id": order['broker_order_id'],
                    "status": "Order Not Placed",
                    "message": f"CLIENT NOT FOUND",
                })
                print(f"CLIENT NOT FOUND TO REPEAT ORDER {order['broker_client_code']}")
                continue
            except :
                import traceback
                tb = traceback.format_exc()
                order_response_err.append({
                    "broker_client_code": order["broker_client_code"],
                    "exchange_trading_symbol": "ABCD",
                    "transaction_type": "BUY/SELL",
                    "order_type": "LIMIT",
                    "order_price": "0",
                    "broker_order_id": order['broker_order_id'],
                    "status": "Order Not Placed",
                    "message": "Server error fetching object. ",
                })
                # errors.append({"repeat_order": order,  "tb": tb, "error": "Server error fetching object."})
                print(tb)
                continue

            try:
                broker_order_book_entry = BrokerOrderBookModel.objects.get(
                    broker_order_id=order["broker_order_id"],
                    client=client
                )

            except BrokerOrderBookModel.DoesNotExist:
                order_response_err.append({
                    "broker_client_code": order["broker_client_code"],
                    "exchange_trading_symbol": "ABCD",
                    "transaction_type": "BUY/SELL",
                    "order_type": "LIMIT",
                    "order_price": "0",
                    "broker_order_id": order['broker_order_id'],
                    "status": "Order Not Placed",
                    "message": "Broker Order Id Not found in database ",
                })
                # errors.append({"repeat_order": order, "error": "ORDER NOT FOUND"})
                print(
                    f"{order['broker_client_code']} | {client.user.username} | Broker Order Id ({order['broker_order_id']}) | Not found in database")
                continue
            except :
                import traceback
                tb = traceback.format_exc()
                order_response_err.append({
                    "broker_client_code": order["broker_client_code"],
                    "exchange_trading_symbol": "ABCD",
                    "transaction_type": "BUY/SELL",
                    "order_type": "LIMIT",
                    "order_price": "0",
                    "broker_order_id": order['broker_order_id'],
                    "status": "Order Not Placed",
                    "message": "Server error fetching object. ",
                })
                print(tb)
                continue

            try:
                instrument_master_entry = InstrumentMasterModel.objects.get(exchange=broker_order_book_entry.exchange,
                                                                            exchange_trading_symbol=broker_order_book_entry.exchange_trading_symbol )
            except InstrumentMasterModel.DoesNotExist:
                order_response_err.append({
                    "broker_client_code": order["broker_client_code"],
                    "exchange_trading_symbol": "ABCD",
                    "transaction_type": "BUY/SELL",
                    "order_type": "LIMIT",
                    "order_price": "0",
                    "broker_order_id": order['broker_order_id'],
                    "status": "Order Not Placed",
                    "message": "exchange_trading_symbol NOT FOUND",
                })
                print(
                    f"{order} | {client.user.username} | Instrument {broker_order_book_entry.exchange_trading_symbol,
                    broker_order_book_entry.exchange} | Not found in database")
                continue
            except :
                import traceback
                tb = traceback.format_exc()
                order_response_err.append({
                    "broker_client_code": order["broker_client_code"],
                    "exchange_trading_symbol": "ABCD",
                    "transaction_type": "BUY/SELL",
                    "order_type": "LIMIT",
                    "order_price": "0",
                    "broker_order_id": order['broker_order_id'],
                    "status": "Order Not Placed",
                    "message": "Server error fetching object. ",
                })
                print(tb)
                continue


            to_repeat_orders.append({
                "trader_requested_by": request.user.username,
                "broker_client_code": client.broker_client_code,
                "exchange": broker_order_book_entry.exchange,
                "exchange_trading_symbol": broker_order_book_entry.exchange_trading_symbol,
                "transaction_type": broker_order_book_entry.transaction_type,
                "is_amo": False,
                "order_type": broker_order_book_entry.order_type,
                "order_price": broker_order_book_entry.order_price,
                "trigger_price": broker_order_book_entry.trigger_price,
                "order_quantity": broker_order_book_entry.order_quantity,
                "disclosed_quantity": broker_order_book_entry.disclosed_quantity,
                "product_type": broker_order_book_entry.product_type,
                "validity": broker_order_book_entry.validity,
                "lot_size": instrument_master_entry.lot_size
            })


        try:

            placement_response = initiate_orders(to_repeat_orders)
            placement_response.extend(order_response_err)
            return Response({"status": True, "placement_response": placement_response, "errors": order_response_err}, status=status.HTTP_200_OK)

        except Exception as e:
            import traceback
            traceback.print_exc()
            return Response({"status": False, "placement_response": order_response_err}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        return Response({"status": True, "placement_response": to_repeat_orders, "errors": errors},
                        status=status.HTTP_200_OK)

    except Exception as e:
        print(e)
        return Response({"status": False, "placement_response": []}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)




@api_view(['GET'])
@permission_classes([IsAuthenticated])
def client_funds_data(request):
    common_all_broker_fetch_data_v1()
    fund_queryset = BrokerMarginStatementModel.objects.filter(client__master=request.user, client__is_active = True, statement_date = datetime.today().date() )

    funds_serializer = ClientFundsSerializer(fund_queryset, many=True)

    return Response(funds_serializer.data , status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def client_health_data(request):
    # Client Api Health
    health_queryset = ClientProfile.objects.filter(master=request.user.trader_profile.master, is_active = True)

    health_serializer = ClientHealthSerializer(health_queryset, many=True)
    return Response(health_serializer.data , status=status.HTTP_200_OK)

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def generate_broker_redirect_url(request, broker_name, broker_client_code):
    try:
        print(f"request_user : {request.user.username}")
        print(f"broker_name : {broker_name}")
        print(f"broker_client_code : {broker_client_code}")
        broker_name_lower = broker_name.lower()
        broker_client_code_lower = broker_client_code.lower()
        master_username = request.user.username

        url = get_redirect_url(broker_name_lower, broker_client_code_lower, master_username)

        return Response({"url": url}, status=status.HTTP_200_OK)
    except Exception as e:
        return Response({"error": f"REDIRECT URL NOT FOUND : {e}"} , status=status.HTTP_404_NOT_FOUND)


@api_view(['POST'])
@permission_classes([IsAuthenticated, (IsMaster | IsTrader)])
def verify_clients_broker_details(request, client_id):
    try:
        client = ClientProfile.objects.get(id=client_id)
        verification_status = client.verification_status
        print(f" So the {client}  verification status is : {verification_status}")
    except ClientProfile.DoesNotExist:
        return Response({"detail": "Client not found."}, status=status.HTTP_404_NOT_FOUND)

    # Ensure access control:
    user = request.user
    if client.master != user and not user.is_master():
        return Response({"detail": "Unauthorized access."}, status=status.HTTP_403_FORBIDDEN)

    try:
        # if not verification_status:
        broker_name = client.broker_name
        broker_details = client.broker_details_extra_fields
        api_key = broker_details.get("api_key")
        print(f'broker name : {broker_name}')
        print(f'api key : {broker_details.get("api_key")}')

        broker_login_url_mapping = BROKER_LOGIN_URL.get(broker_name.upper())
        if not broker_login_url_mapping:
            raise ValueError(f"No adapter found for broker: {broker_name}")

        url = broker_login_url_mapping(api_key)

        print(f"url : {url}")

        if url:
            return Response({"login_url": url}, status=status.HTTP_200_OK)
        else:
            return Response({"error": "NO LOGIN URL FOUND FOR THIS USER" }, status=status.HTTP_400_BAD_REQUEST)

        # if token_response["status"] == False:
        #
        #     print(f"Token Generation failed for {client_gateway.client.user.username}: {token_response['message']}")
        #     return Response({"detail": token_response["message"]}, status=status.HTTP_400_BAD_REQUEST)
        #
        # else:
        #
        #     print(f"Token Generated for {client_gateway.client.user.username}")
        #
        #     client.refresh_from_db()
        #
        #     client.update_last_endpoint_status(
        #         endpoint="authentication",
        #         status=True,
        #     )
        #     client.save()
        #
        #     return Response({"detail": token_response["message"]}, status=status.HTTP_200_OK)

    except Exception as e:
        return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    # return Response({"detail": {}}, status=status.HTTP_200_OK)

@api_view(['GET'])
@permission_classes([AllowAny])
def broker_callback(request):

    print("CALLBACK FUNCTION IS RUNNING SUCCESSFULLY")
    print("callback values", request.GET)

    print(f"callback broker : {request.GET.get('broker')}")
    print(f'callback client code : {request.GET.get("client_code")}')
    print(f'callback master : {request.GET.get("request_token")}')

    broker_name = request.GET.get("broker")
    client_code = request.GET.get("client_code") or request.GET.get("userId")
    master_username = request.GET.get("mname")
    auth_code = request.GET.get("authCode")
    app_code = request.GET.get("appcode")

    print("PRINTING AUTH AND APP", auth_code, app_code)

    if not broker_name and auth_code and app_code:
        broker_name = "nirmalbang"

    response_data = {
        "broker_name" : broker_name,
        "client_code" : client_code,
        "mname" : master_username,
    }
    if not broker_name or not client_code or not master_username:
        print("error getting broker name , client code or its master not available")
        return Response({"response": {
            "status": False,
            "message": f"CALLBACK API missing auth_token",
        }}, status=status.HTTP_400_BAD_REQUEST)

    try:
        client_profile = ClientProfile.objects.get(
            broker_client_code=client_code.upper(),
            master__username=master_username,
            broker_name=broker_name.upper(),
        )
        print(f"client_profile found : {client_profile}")
    except ClientProfile.DoesNotExist:
        print("client profile not found error")
        return Response({"response":  {
            "status": False,
            "message": f"CLIENT PROFILE DOES NOT EXIST: {client_code}"
        }}, status=status.HTTP_400_BAD_REQUEST)

    print("Broker name", broker_name)
    if broker_name == "zerodha":
        print(request.GET.get("request_token"))
        request_token = request.GET.get("request_token")
        if not request_token :
            return Response({"response": {
                "status": False,
                "message": f"CALLBACK API missing request_token",
            }}, status=status.HTTP_400_BAD_REQUEST)

        broker_gateway = get_broker_gateway(client_profile.broker_name)
        
        client_gateway = broker_gateway(client_profile)
        token_response = async_to_sync(client_gateway.authenticate)(request_token)

        if token_response["status"]:
            verification_status = client_profile.verification_status
            access_token = token_response["access_token"]
            broker_details_extra_fields = client_profile.broker_details_extra_fields

            if not verification_status:
                client_email = token_response["email"]
                master_email = client_profile.master.email
                client_email = client_email.strip()
                master_email = master_email.strip()

                if client_email != master_email:
                    print("email does not matched")
                    error_msg = f"Email verification failed user register email is {master_email} and broker register email is {client_email} please forward an email with the broker confirmation of the mapped family account to abcd@kni.com. Also, for trading access Trading Authority Letter in your name, officially approved by the broker, on the same email."
                    client_profile.verification_remark = error_msg
                    client_profile.save()
                    response_data.update({
                        "status": False,
                        "message": error_msg
                    })
                    return Response({"response": response_data}, status=status.HTTP_200_OK)

                else:
                    client_profile.email = master_email
                    client_profile.verification_status = True

            broker_details_extra_fields["access_token"] = access_token
            client_profile.broker_details_extra_fields = broker_details_extra_fields
            client_profile.verification_remark = token_response["message"]
            client_profile.save()
            response_data.update({
                "status": token_response["status"],
                "message": token_response["message"]
            })
            return Response({"response": response_data}, status=status.HTTP_200_OK)

        response_data.update(token_response)
        return Response({"response": response_data}, status=status.HTTP_400_BAD_REQUEST)

    elif broker_name == "angelone":
        print("in get angelone broker callback request")
        print(f'auth token of angelone : {request.GET.get("?auth_token")}')
        auth_token = request.GET.get("?auth_token")

        if not auth_token:
            print(f"angelone auth_token not found")
            return Response({"response": {
                "status": False,
                "message": f"CALLBACK API missing auth_token",
            }}, status=status.HTTP_400_BAD_REQUEST)

        print(f"angelone auth_token found : {auth_token}")

        broker_gateway = get_broker_gateway(client_profile.broker_name)
        client_gateway = broker_gateway(client_profile)
        token_response = async_to_sync(client_gateway.get_profile)(auth_token)

        print(f"get profile response : {token_response}")

        if token_response["status"]:
            remark = "TOKEN GENERATED AT {}".format(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

            verification_status = client_profile.verification_status
            broker_details_extra_fields = client_profile.broker_details_extra_fields

            if not verification_status:
                return Response({"response":"Please verify first"}, status=status.HTTP_400_BAD_REQUEST)

                # # commented because angelone does not send email and phone number in get profile

                # client_email = token_response["message"]["data"]["email"]
                # master_email = client_profile.master.email
                # client_email = client_email.strip()
                # master_email = master_email.strip()
                #
                # client_phone = token_response["message"]["data"]["mobileno"]
                # master_phone = client_profile.master.phone_number
                #
                # email_matching =True if client_email == master_email else False
                # phone_matching =True if client_phone == master_phone else False
                #
                # if not email_matching and not phone_matching:
                #     print("Email or PhoneNumber does not matched")
                #     error_msg = f"Email or Phone Number verification failed for user {client_code} registration, register email/phone is {master_email}/{master_phone} and broker register email/phone is {client_email}/{client_phone} mismatched. please forward an email with the broker confirmation of the mapped family account to abcd@kni.com to get verified and Also, to get trading access Trading Authority Letter on your name, officially approved by the broker, on the same email."
                #     client_profile.verification_remark = error_msg
                #     client_profile.save()
                #     response_data.update({
                #         "status": False,
                #         "message": error_msg
                #     })
                #     return Response({"response": response_data}, status=status.HTTP_200_OK)
                #
                # else:
                #     if email_matching:
                #         client_profile.email = master_email
                #     else:
                #         client_profile.phone_number = master_phone
                #     client_profile.verification_status = True

            broker_details_extra_fields["access_token"] = auth_token
            client_profile.broker_details_extra_fields = broker_details_extra_fields
            client_profile.verification_remark = remark
            client_profile.save()

            response_data.update({
                "status": token_response["status"],
                "message": token_response["message"],
                "remark": remark
            })
            return Response({"response": response_data}, status=status.HTTP_200_OK)

        response_data.update(token_response)
        return Response({"response": response_data}, status=status.HTTP_400_BAD_REQUEST)

    elif broker_name == "nirmalbang":

        broker_gateway = get_broker_gateway(client_profile.broker_name)
        client_gateway = broker_gateway(client_profile)
        token_response = async_to_sync(client_gateway.authenticate)(auth_code, client_code)

        if token_response["status"]:
            verification_status = client_profile.verification_status
            access_token = token_response["access_token"]
            broker_details_extra_fields = client_profile.broker_details_extra_fields

            if not verification_status:
                client_email = token_response["email"]
                master_email = client_profile.master.email
                client_email = client_email.strip()
                master_email = master_email.strip()

                if client_email != master_email:
                    print("email does not matched")
                    error_msg = f"Email verification failed user register email is {master_email} and broker register email is {client_email} please forward an email with the broker confirmation of the mapped family account to abcd@kni.com. Also, for trading access Trading Authority Letter in your name, officially approved by the broker, on the same email."
                    client_profile.verification_remark = error_msg
                    client_profile.save()
                    response_data.update({
                        "status": False,
                        "message": error_msg
                    })
                    return Response({"response": response_data}, status=status.HTTP_200_OK)

                else:
                    client_profile.email = master_email
                    client_profile.verification_status = True

            broker_details_extra_fields["access_token"] = access_token
            client_profile.broker_details_extra_fields = broker_details_extra_fields
            client_profile.verification_remark = token_response["message"]
            client_profile.save()
            response_data.update({
                "status": token_response["status"],
                "message": token_response["message"]
            })
            return Response({"response": response_data}, status=status.HTTP_200_OK)

        response_data.update(token_response)
        return Response({"response": response_data}, status=status.HTTP_400_BAD_REQUEST)

    return Response({"response": "BROKER INTEGRATION NOT FOUND"}, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET','POST'])
@permission_classes([IsAuthenticated, (IsMaster | IsTrader)])
def baskets(request):
    # Get All Baskets Of Master

    if request.method == 'GET':

        print("in get client baskets request")
        # masters_basket_queryset = BasketCollectionsModel.objects.filter(master__username=request.user.username)
        masters_basket_queryset = BasketCollectionsModel.objects.filter(master= request.user.trader_profile.master)
        get_baskets_serializer = GetAllBasketsSerializer(masters_basket_queryset, many=True)
        print(f"all baskest of requested master [ {request.user} ] are : {get_baskets_serializer.data}")
        return Response({"response": get_baskets_serializer.data}, status=status.HTTP_200_OK)

    # creating the new baskets in Master here
    elif request.method == 'POST':

        print(f"request data : {request.data}")
        print(f"basket_name : {request.data.get('basket_name')}")
        print(request.user.master_profile)
        basket_name = request.data.get('basket_name')
        if basket_name:
            basket_serializer = BasketCreationSerializer(data=request.data, context={'request': request})

            if basket_serializer.is_valid():
               basket_serializer.save()
               return Response(
                   {"message": "basket created successfully"},
                   status=status.HTTP_201_CREATED
               )

            else:
                print("got some errors in Basket Serializer")
                print(basket_serializer.errors)
                return Response(
                    basket_serializer.errors,
                    status=status.HTTP_400_BAD_REQUEST
                )
        else:
            return Response({"message": "please enter basket name"}, status=status.HTTP_400_BAD_REQUEST)

    return Response({"message":request.data}, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([IsAuthenticated, (IsMaster | IsTrader)])
def add_clients_in_basket(request):
    # adding clients to basket

    basket_id = request.data.get('basket_id')
    client_ids = request.data.get('client_ids')
    if not basket_id or not isinstance(client_ids, list) or not client_ids:
        return Response({"error": "Invalid payload"}, status=400)
    if request.method == 'POST':
        basket_serializer = AddClientsToBasketSerializer(data=request.data, context={'request': request})
        if basket_serializer.is_valid():
           basket_serializer.save()
           return Response({"message": "Client Added to basket successfully"}, status=status.HTTP_201_CREATED)
        else:
            print("got some errors to add client in Basket Serializer")
            print(basket_serializer.errors)
            return Response(basket_serializer.errors,status=status.HTTP_400_BAD_REQUEST)
    return Response({"message": {}}, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([IsAuthenticated, IsMaster ])
def delete_clients_in_basket(request):
    # remove clients from basket
    print(f"request data : {request.data}")
    basket_id = request.data.get('basket_id')
    client_ids = request.data.get('client_ids')
    if not basket_id or not isinstance(client_ids, list) or not client_ids:
        return Response({"error": "Invalid payload"}, status=400)

    deleted_count, _ = BasketClientModel.objects.filter(basket_id=basket_id, client_id__in=client_ids, client_id__master=request.user ).delete()
    if deleted_count == 0:
        return Response({"message": "Client Not Found In Master"}, status=status.HTTP_404_NOT_FOUND)
    return Response({"message": "Clients removed from basket", "deleted_count": deleted_count},
                    status=status.HTTP_200_OK)


@api_view(["POST"])
@permission_classes([IsAuthenticated, (IsMaster | IsTrader)])
def get_basket_clients(request):

    basket_ids = request.data.get('basket_ids')
    basket_clients = BasketClientModel.objects.filter(basket_id__in=basket_ids).distinct('client_id')

    filtered_basket_ser = GetAllBasketClientsSerializer(basket_clients, many=True)

    return Response({"data": filtered_basket_ser.data}, status=status.HTTP_200_OK)


@api_view(['DELETE'])
@permission_classes([IsAuthenticated, IsMaster])
def delete_basket(request, basket_id):
    # remove basket
    try:
        basket = BasketCollectionsModel.objects.get(id=basket_id, master_id=request.user.id)
        print(f"basket deleted : {basket}")
    except BasketCollectionsModel.DoesNotExist:
        return Response({"message": "basket does not exist"}, status=status.HTTP_404_NOT_FOUND)
    basket.delete()
    return Response({"message":"basket deleted...!"}, status=status.HTTP_204_NO_CONTENT)

@api_view(['GET'])
@permission_classes([IsAuthenticated, (IsMaster | IsTrader) ])
def get_clients_with_margin(request):
    # all clients of master with available margin
    if request.method == 'GET':
        clients = ClientProfile.objects.filter(master= request.user.trader_profile.master, is_active = True)
        data = GetAllClientsWithMarginSerializer(clients, many=True).data
        return Response(data, status=status.HTTP_200_OK)
    return Response({"message": "METHOD not found"}, status=status.HTTP_400_BAD_REQUEST)




@api_view(["POST"])
@permission_classes([IsAuthenticated, (IsMaster | IsTrader)])
def square_off(request):
    try:
        order_list = request.data["order_list"]
        book_name = request.data["book_name"]
        to_square_off = []
        order_response_err = []
        # errors = []

        if book_name == "holding":
            required_keys = ["broker_client_code", "exchange", "eq_isin", "order_quantity", "disclosed_quantity", "order_price", "order_type"]
        else:
            required_keys = ["broker_client_code", "exchange", "exchange_token", "product_type", "order_quantity", "disclosed_quantity", "order_price", "order_type"]

        for order in order_list:
            if not all(key in order for key in required_keys):
                order_response_err.append({
                    "broker_client_code": order["broker_client_code"],
                    "exchange_trading_symbol": "ABCD",
                    "transaction_type": "BUY/SELL",
                    "order_type": "LIMIT",
                    "order_price": "0",
                    "broker_order_id": "123456789",
                    "status": "Order Not Placed",
                    "message": f"Missing one of the required fields: {required_keys}",
                })
                continue

            try:
                client = ClientProfile.objects.get(broker_client_code=order["broker_client_code"],
                                                   master=request.user.trader_profile.master)
            except ClientProfile.DoesNotExist:
                order_response_err.append({
                    "broker_client_code": order["broker_client_code"],
                    "exchange_trading_symbol": "ABCD",
                    "transaction_type": "BUY/SELL",
                    "order_type": "LIMIT",
                    "order_price": "0",
                    "broker_order_id": "123456789",
                    "status": "Order Not Placed",
                    "message": f"CLIENT NOT FOUND",
                })
                print(f"CLIENT NOT FOUND TO SQUARE OFF ORDER {order['broker_client_code']}")
                continue
            except :
                import traceback
                tb = traceback.format_exc()
                order_response_err.append({
                    "broker_client_code": order["broker_client_code"],
                    "exchange_trading_symbol": "ABCD",
                    "transaction_type": "BUY/SELL",
                    "order_type": "LIMIT",
                    "order_price": "0",
                    "broker_order_id": "123456789",
                    "status": "Order Not Placed",
                    "message": f"Server error fetching object.",
                })
                print(tb)
                continue

            if book_name == "holding":
                try:
                    trade_entry = BrokerHoldingBookModel.objects.get(client=client, exchange=order["exchange"], eq_isin=order["eq_isin"])
                except BrokerHoldingBookModel.DoesNotExist:
                    order_response_err.append({
                        "broker_client_code": order["broker_client_code"],
                        "exchange_trading_symbol": "ABCD",
                        "transaction_type": "BUY/SELL",
                        "order_type": "LIMIT",
                        "order_price": "0",
                        "broker_order_id": "123456789",
                        "status": "Order Not Placed",
                        "message": f"HOLDING NOT FOUND",
                    })
                    print(
                        f"{order} | FOR {client.user.username} | Not found in database")
                    continue
                except:
                    import traceback
                    tb = traceback.format_exc()
                    order_response_err.append({
                        "broker_client_code": order["broker_client_code"],
                        "exchange_trading_symbol": "ABCD",
                        "transaction_type": "BUY/SELL",
                        "order_type": "LIMIT",
                        "order_price": "0",
                        "broker_order_id": "123456789",
                        "status": "Order Not Placed",
                        "message": f"Server error fetching object.",
                    })
                    print(tb)
                    continue

            else:
                try:
                    trade_entry = BrokerPositionBookModel.objects.get(client=client, exchange=order["exchange"], exchange_token=order["exchange_token"], product_type=order["product_type"])
                except BrokerPositionBookModel.DoesNotExist:
                    order_response_err.append({
                        "broker_client_code": order["broker_client_code"],
                        "exchange_trading_symbol": "ABCD",
                        "transaction_type": "BUY/SELL",
                        "order_type": "LIMIT",
                        "order_price": "0",
                        "broker_order_id": "123456789",
                        "status": "Order Not Placed",
                        "message": f"POSITION NOT FOUND",
                    })
                    print(
                        f"{order} | FOR {client.user.username} | Broker Order Id ({order['broker_order_id']}) | Not found in database")
                    continue
                except:
                    import traceback
                    tb = traceback.format_exc()
                    order_response_err.append({
                        "broker_client_code": order["broker_client_code"],
                        "exchange_trading_symbol": "ABCD",
                        "transaction_type": "BUY/SELL",
                        "order_type": "LIMIT",
                        "order_price": "0",
                        "broker_order_id": "123456789",
                        "status": "Order Not Placed",
                        "message": f"Server error fetching object.",
                    })
                    print(tb)
                    continue

            try:
                instrument_master_entry = InstrumentMasterModel.objects.get(exchange=trade_entry.exchange,
                                                                            exchange_trading_symbol=trade_entry.exchange_trading_symbol )
            except InstrumentMasterModel.DoesNotExist:
                order_response_err.append({
                    "broker_client_code": order["broker_client_code"],
                    "exchange_trading_symbol": "ABCD",
                    "transaction_type": "BUY/SELL",
                    "order_type": "LIMIT",
                    "order_price": "0",
                    "broker_order_id": "123456789",
                    "status": "Order Not Placed",
                    "message": f"exchange_trading_symbol NOT FOUND",
                })
                print(
                    f"{order} | {client.user.username} | Instrument {trade_entry.exchange_trading_symbol,
                    trade_entry.exchange} | Not found in database")
                continue
            except :
                import traceback
                tb = traceback.format_exc()
                order_response_err.append({
                    "broker_client_code": order["broker_client_code"],
                    "exchange_trading_symbol": "ABCD",
                    "transaction_type": "BUY/SELL",
                    "order_type": "LIMIT",
                    "order_price": "0",
                    "broker_order_id": "123456789",
                    "status": "Order Not Placed",
                    "message": f"Server error fetching object.",
                })
                print(tb)
                continue



            product_type = broker_constants.DELIVERY
            transaction_type = broker_constants.SELL
            if book_name == "position":
                product_type = trade_entry.product_type
                if trade_entry.net_quantity == 0:
                    order_response_err.append({
                        "broker_client_code": order["broker_client_code"],
                        "exchange_trading_symbol": "ABCD",
                        "transaction_type": "BUY/SELL",
                        "order_type": "LIMIT",
                        "order_price": "0",
                        "broker_order_id": "123456789",
                        "status": "Order Not Placed",
                        "message": f"NET QUANTITY CAN'T BE ZERO",
                    })
                    print(
                        f"{order} | {client.user.username} | NET QUANTITY CAN'T BE ZERO")
                    continue
                elif trade_entry.net_quantity < 0:
                    transaction_type = broker_constants.BUY

            to_square_off.append({
                "trader_requested_by": request.user.username,
                "broker_client_code": client.broker_client_code,
                "exchange": trade_entry.exchange,
                "exchange_trading_symbol": trade_entry.exchange_trading_symbol,
                "transaction_type": transaction_type,
                "is_amo": False,
                "order_type": order["order_type"],
                "order_price": order["order_price"],
                "trigger_price": 0,
                "order_quantity": order["order_quantity"],
                "disclosed_quantity": order["disclosed_quantity"],
                "product_type": product_type,
                "validity": broker_constants.VALIDITY_DAY,
                "lot_size": instrument_master_entry.lot_size,
                "order_slice_quantity": order["order_quantity"],
            })
        try:

            placement_response = initiate_orders(to_square_off)
            placement_response.extend(order_response_err)
            return Response({"status": True, "placement_response": placement_response, "errors": order_response_err}, status=status.HTTP_200_OK)

        except Exception as e:
            import traceback
            traceback.print_exc()
            return Response({"status": False, "error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        return Response({"status": True, "placement_response": to_repeat_orders, "errors": errors},
                        status=status.HTTP_200_OK)

    except Exception as e:
        print(e)
        return Response({"status": False, "placement_response": []}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

@api_view(["POST"])
@permission_classes([IsAuthenticated, (IsMaster | IsTrader)])
def add_more_positions(request):
    try:
        order_list = request.data["order_list"]
        book_name = request.data["book_name"]
        to_add_more = []
        # errors = []
        order_response_err = []

        if book_name == "holding":
            required_keys = ["broker_client_code", "exchange", "eq_isin", "order_quantity", "disclosed_quantity", "order_price", "order_type"]
        else:
            required_keys = ["broker_client_code", "exchange", "exchange_token", "product_type", "order_quantity", "disclosed_quantity", "order_price", "order_type"]

        for order in order_list:
            if not all(key in order for key in required_keys):
                order_response_err.append({
                    "broker_client_code": order["broker_client_code"],
                    "exchange_trading_symbol": "ABCD",
                    "transaction_type": "BUY/SELL",
                    "order_type": "LIMIT",
                    "order_price": "0",
                    "broker_order_id": "123456789",
                    "status": "Order Not Placed",
                    "message": f"Missing one of the required fields: {required_keys}",
                })
                continue

            try:
                client = ClientProfile.objects.get(broker_client_code=order["broker_client_code"],
                                                   master=request.user.trader_profile.master)
            except ClientProfile.DoesNotExist:
                order_response_err.append({
                    "broker_client_code": order["broker_client_code"],
                    "exchange_trading_symbol": "ABCD",
                    "transaction_type": "BUY/SELL",
                    "order_type": "LIMIT",
                    "order_price": "0",
                    "broker_order_id": "123456789",
                    "status": "Order Not Placed",
                    "message": f"CLIENT NOT FOUND",
                })
                print(f"CLIENT NOT FOUND TO ADD MORE ORDER {order['broker_client_code']}")
                continue
            except :
                import traceback
                tb = traceback.format_exc()
                order_response_err.append({
                    "broker_client_code": order["broker_client_code"],
                    "exchange_trading_symbol": "ABCD",
                    "transaction_type": "BUY/SELL",
                    "order_type": "LIMIT",
                    "order_price": "0",
                    "broker_order_id": "123456789",
                    "status": "Order Not Placed",
                    "message": f"Server error fetching object.",
                })
                print(tb)
                continue

            if book_name == "holding":
                try:
                    trade_entry = BrokerHoldingBookModel.objects.get(client=client, exchange=order["exchange"], eq_isin=order["eq_isin"])
                except BrokerHoldingBookModel.DoesNotExist:
                    order_response_err.append({
                        "broker_client_code": order["broker_client_code"],
                        "exchange_trading_symbol": "ABCD",
                        "transaction_type": "BUY/SELL",
                        "order_type": "LIMIT",
                        "order_price": "0",
                        "broker_order_id": "123456789",
                        "status": "Order Not Placed",
                        "message": f"HOLDING NOT FOUND",
                    })
                    print(
                        f"{order} | FOR {client.user.username} | Not found in database")
                    continue
                except:
                    import traceback
                    tb = traceback.format_exc()
                    order_response_err.append({
                        "broker_client_code": order["broker_client_code"],
                        "exchange_trading_symbol": "ABCD",
                        "transaction_type": "BUY/SELL",
                        "order_type": "LIMIT",
                        "order_price": "0",
                        "broker_order_id": "123456789",
                        "status": "Order Not Placed",
                        "message": f"Server error fetching object.",
                    })
                    print(tb)
                    continue

            else:
                try:
                    trade_entry = BrokerPositionBookModel.objects.get(client=client, exchange=order["exchange"], exchange_token=order["exchange_token"], product_type=order["product_type"])
                except BrokerPositionBookModel.DoesNotExist:
                    order_response_err.append({
                        "broker_client_code": order["broker_client_code"],
                        "exchange_trading_symbol": "ABCD",
                        "transaction_type": "BUY/SELL",
                        "order_type": "LIMIT",
                        "order_price": "0",
                        "broker_order_id": "123456789",
                        "status": "Order Not Placed",
                        "message": f"POSITION NOT FOUND",
                    })
                    print(
                        f"{order} | FOR {client.user.username} | Broker Order Id ({order['broker_order_id']}) | Not found in database")
                    continue
                except:
                    import traceback
                    tb = traceback.format_exc()
                    order_response_err.append({
                        "broker_client_code": order["broker_client_code"],
                        "exchange_trading_symbol": "ABCD",
                        "transaction_type": "BUY/SELL",
                        "order_type": "LIMIT",
                        "order_price": "0",
                        "broker_order_id": "123456789",
                        "status": "Order Not Placed",
                        "message": f"Server error fetching object.",
                    })
                    # errors.append({"add_more_order": order,  "tb": tb, "error": "Server error fetching object."})
                    print(tb)
                    continue

            try:
                instrument_master_entry = InstrumentMasterModel.objects.get(exchange=trade_entry.exchange,
                                                                            exchange_trading_symbol=trade_entry.exchange_trading_symbol )
            except InstrumentMasterModel.DoesNotExist:
                order_response_err.append({
                    "broker_client_code": order["broker_client_code"],
                    "exchange_trading_symbol": "ABCD",
                    "transaction_type": "BUY/SELL",
                    "order_type": "LIMIT",
                    "order_price": "0",
                    "broker_order_id": "123456789",
                    "status": "Order Not Placed",
                    "message": f"exchange_trading_symbol NOT FOUND",
                })
                print(
                    f"{order} | {client.user.username} | Instrument {trade_entry.exchange_trading_symbol,
                    trade_entry.exchange} | Not found in database")
                continue
            except :
                import traceback
                tb = traceback.format_exc()
                order_response_err.append({
                    "broker_client_code": order["broker_client_code"],
                    "exchange_trading_symbol": "ABCD",
                    "transaction_type": "BUY/SELL",
                    "order_type": "LIMIT",
                    "order_price": "0",
                    "broker_order_id": "123456789",
                    "status": "Order Not Placed",
                    "message": f"Server error fetching object.",
                })
                print(tb)
                continue


            product_type = broker_constants.DELIVERY
            transaction_type = broker_constants.BUY
            if book_name == "position":
                product_type = trade_entry.product_type
                if trade_entry.net_quantity == 0:
                    order_response_err.append({
                        "broker_client_code": order["broker_client_code"],
                        "exchange_trading_symbol": "ABCD",
                        "transaction_type": "BUY/SELL",
                        "order_type": "LIMIT",
                        "order_price": "0",
                        "broker_order_id": "123456789",
                        "status": "Order Not Placed",
                        "message": f"NET QUANTITY CAN'T BE ZERO",
                    })
                    print(
                        f"{order} | {client.user.username} | NET QUANTITY CAN'T BE ZERO")
                    continue
                elif trade_entry.net_quantity < 0:
                    transaction_type = broker_constants.SELL

            to_add_more.append({
                "trader_requested_by": request.user.username,
                "broker_client_code": client.broker_client_code,
                "exchange": trade_entry.exchange,
                "exchange_trading_symbol": trade_entry.exchange_trading_symbol,
                "transaction_type": transaction_type,
                "is_amo": False,
                "order_type": order["order_type"],
                "order_price": order["order_price"],
                "trigger_price": 0,
                "order_quantity": order["order_quantity"],
                "disclosed_quantity": order["disclosed_quantity"],
                "product_type": product_type,
                "validity": broker_constants.VALIDITY_DAY,
                "lot_size": instrument_master_entry.lot_size,
                "order_slice_quantity": order["order_quantity"],
            })
        try:

            placement_response = initiate_orders(to_add_more)
            placement_response.extend(order_response_err)
            return Response({"status": True, "placement_response": placement_response, "errors": order_response_err}, status=status.HTTP_200_OK)

        except Exception as e:
            traceback.print_exc()
            return Response({"status": False, "placement_response": order_response_err}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    except Exception as e:
        print(e)
        return Response({"status": False, "placement_response": []}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)