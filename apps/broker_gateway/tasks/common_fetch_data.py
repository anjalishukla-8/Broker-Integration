import asyncio
from celery import shared_task
from datetime import datetime, timedelta, date, time as tm, timezone
import pandas as pd
import redis
import time
import traceback

from apps.broker_gateway.utilities.get_broker_gateway import get_broker_gateway

from apps.broker_gateway.models import BrokerOrderBookModel, BrokerTradeBookModel, BrokerPositionBookModel, BrokerHoldingBookModel, BrokerMarginStatementModel
from apps.broker_gateway.utilities.trading_holidays import skip_if_holiday
from apps.users.models import ClientProfile

from django.db import transaction
from django.db.utils import OperationalError
import logging

logger = logging.getLogger("CommonFetchDataService")
broker_gateway_dict = {}

handler = logging.FileHandler(f"CommonBrokerLogs/{datetime.now().strftime('%d%m%Y')}/common_fetch_data.log", mode='a')
handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))

logger.addHandler(handler)
logger.propagate = False
logger.setLevel(logging.INFO)

async def make_api_call(client_gateway):

    # Order Book
    order_book_response = await client_gateway.common_format_order_book()

    # Trade Book
    trade_book_response = await client_gateway.common_format_trade_book()

    # Position Book
    position_book_response = await client_gateway.common_format_position_book()

    # Holding Book
    holding_book_response = await client_gateway.common_format_holding_book()

    # Margin Statement
    margin_statement_response = await client_gateway.common_format_margin_statement()

    return (client_gateway.client, order_book_response, trade_book_response, position_book_response, holding_book_response, margin_statement_response)

async def run_async_task(request_list):
    return await asyncio.gather(*request_list)

@shared_task
@skip_if_holiday
def common_all_broker_fetch_data_v1():

    broker_gateway_dict = {}

    while True:

        start_time = time.time()

        clients = ClientProfile.objects.filter(is_active = True)

        request_list = []

        for client in clients:

            try:

                if client.broker_name not in broker_gateway_dict:

                    broker_gateway = get_broker_gateway(client.broker_name)

                    broker_gateway_dict[client.broker_name] = broker_gateway

                broker_gateway = broker_gateway_dict[client.broker_name]

                client_gateway = broker_gateway(client=client, log_type="CommonFetchDataService")

                request_list.append(client_gateway)
                
            except Exception as e:

                print(f"Not Fetching Data for {client.user.username}: {str(e)}")

                client.refresh_from_db()

                endpoint_keys = ["order_book", "trade_book", "position_book", "holding_book", "margin_statement"]

                for endpoint_key in endpoint_keys:

                    client.update_last_endpoint_status(
                        endpoint=endpoint_key,
                        status=False,
                        error_type="code_error",
                        message=str(e)
                    )

                client.save()

        if len(request_list) == 0:

            print("Inside Loop")

            if (datetime.now().time() > tm(15,40,0,0) and datetime.now().time() < tm(17,0,0,0)) or datetime.now().time() > tm(22,0,0,0):
                print(f'Exiting All Broker Data Fetch V1')

                break

            time.sleep(300)

            continue

        response_list = asyncio.run(run_async_task([make_api_call(client_gateway) for client_gateway in request_list]))

        for response in response_list:

            client, order_book_response, trade_book_response, position_book_response, holding_book_response, margin_statement_response = response

            print(f"Fetching Data for {client.broker_client_code}")

            # Order Book

            order_book_status = order_book_response["status"]

            if order_book_status == False:
                
                print(f"Order Book - {order_book_response}")

                client.refresh_from_db()

                client.update_last_endpoint_status(
                    endpoint="order_book",
                    status=False,
                    error_type="broker_error",
                    message=order_book_response["message"]
                )

                client.save()

                order_book_data = []

            else:
                order_book_data = order_book_response["data"]

            save_attempts = 0

            while save_attempts < 5 and order_book_status:

                save_attempts += 1

                try:

                    with transaction.atomic():

                        for row in order_book_data:

                            try:

                                order_timestamp = datetime.strptime(row['exchange_timestamp'], '%Y-%m-%dT%H:%M:%S%z')

                            except Exception as e:

                                traceback.print_exc()

                                print(f'Error in Parsing Order Book Row KnI\t{row}')

                                continue

                            if row['exchange_order_id'] == '':
                                exchange_order_id = 0

                            else:
                                try:
                                    exchange_order_id = int(row['exchange_order_id'])

                                except:
                                    exchange_order_id = 0

                            broker_order_book_entry, create = BrokerOrderBookModel.objects.get_or_create(
                                broker_order_id = row["order_id"],
                                client = client
                            )

                            broker_order_book_entry.exchange_order_id = exchange_order_id

                            if create:

                                broker_order_book_entry.exchange = row["exchange"]
                                broker_order_book_entry.exchange_token = row["exchange_token"]
                                broker_order_book_entry.exchange_trading_symbol = row["trading_symbol"]

                                broker_order_book_entry.symbol = row["symbol"]
                                broker_order_book_entry.instrument_type = row["instrument_type"]
                                broker_order_book_entry.strike_price = row["strike_price"]
                                broker_order_book_entry.option_type = row["option_type"]
                                broker_order_book_entry.expiry_date = row["expiry_date"]

                                broker_order_book_entry.transaction_type = row["transaction_type"]

                            broker_order_book_entry.is_amo = row['amo']

                            broker_order_book_entry.order_type = row["order_type"]
                            broker_order_book_entry.order_price = float(row["order_price"])
                            broker_order_book_entry.trigger_price = float(row["trigger_price"])
                            broker_order_book_entry.order_quantity = int(row["quantity"])
                            broker_order_book_entry.disclosed_quantity = int(row["disclosed_quantity"])

                            broker_order_book_entry.average_traded_price = float(row["average_traded_price"])
                            broker_order_book_entry.traded_quantity = int(row["traded_quantity"])

                            broker_order_book_entry.product_type = row["product_type"]

                            broker_order_book_entry.validity = row["validity"]

                            broker_order_book_entry.order_timestamp = order_timestamp

                            broker_order_book_entry.status = row["status"]
                            broker_order_book_entry.remarks = row["remarks"]

                            broker_order_book_entry.save()

                    client.refresh_from_db()

                    client.update_last_endpoint_status(
                        endpoint="order_book",
                        status=True
                    )

                    client.save()

                    break

                except OperationalError as e:

                    print(e)
                    time.sleep(0.2)

                    client.refresh_from_db()

                    client.update_last_endpoint_status(
                        endpoint="order_book",
                        status=False,
                        error_type="db_error",
                        message=str(e)
                    )

                    client.save()

                except Exception as e:

                    client.refresh_from_db()

                    client.update_last_endpoint_status(
                        endpoint="order_book",
                        status=False,
                        error_type="code_error",
                        message=str(e)
                    )

                    client.save()

                    traceback.print_exc()

                    break

            # Trade Book

            trade_book_status = trade_book_response["status"]

            if trade_book_status == False:

                print(f"Trade Book - {trade_book_response}")

                client.refresh_from_db()

                client.update_last_endpoint_status(
                    endpoint="trade_book",
                    status=False,
                    error_type="broker_error",
                    message=trade_book_response["message"]
                )

                client.save()

                trade_book_data = []

            else:

                trade_book_data = trade_book_response["data"]

            save_attempts = 0

            while save_attempts < 5 and trade_book_status:

                save_attempts += 1

                try:
                    
                    with transaction.atomic():

                        for row in trade_book_data:

                            try:

                                if client.broker_name.upper() == "ANGELONE":
                                    
                                    broker_order_book_entry = BrokerOrderBookModel.objects.get(
                                        exchange_order_id = row["order_id"],
                                        client = client
                                    )

                                else:

                                    broker_order_book_entry = BrokerOrderBookModel.objects.get(
                                        broker_order_id = str(row["order_id"]),
                                        client = client
                                    )

                            except:

                                print(f"Broker Order Book History Not Found - {row['order_id']}")

                                continue

                            try:

                                trade_timestamp = datetime.strptime(row['completed_timestamp'], '%Y-%m-%dT%H:%M:%S%z')

                            except Exception as e:

                                traceback.print_exc()

                                print(f'Error in Parsing Trade Book Row KnI\t{row}')

                                continue

                            if row['exchange_order_id'] == '':
                                exchange_order_id = 0

                            else:
                                try:
                                    exchange_order_id = int(row['exchange_order_id'])

                                except:
                                    exchange_order_id = 0

                            broker_trade_book_entry, create = BrokerTradeBookModel.objects.get_or_create(
                                broker_order_id = str(row["order_id"]),
                                broker_trade_id = row["trade_id"],
                                client = client,
                                trade_timestamp = trade_timestamp
                            )

                            if create:

                                broker_trade_book_entry.exchange_order_id = exchange_order_id

                                broker_trade_book_entry.exchange = row["exchange"]
                                broker_trade_book_entry.exchange_token = row["exchange_token"]
                                broker_trade_book_entry.exchange_trading_symbol = row["trading_symbol"]

                                broker_trade_book_entry.symbol = row["symbol"]
                                broker_trade_book_entry.instrument_type = row["instrument_type"]
                                broker_trade_book_entry.strike_price = row["strike_price"]
                                broker_trade_book_entry.option_type = row["option_type"]
                                broker_trade_book_entry.expiry_date = row["expiry_date"]

                                broker_trade_book_entry.transaction_type = row["transaction_type"]

                                broker_trade_book_entry.traded_price = float(row["traded_price"])
                                broker_trade_book_entry.traded_quantity = float(row["traded_quantity"])

                                broker_trade_book_entry.product_type = row["product_type"]

                            broker_trade_book_entry.save()

                    client.refresh_from_db()

                    client.update_last_endpoint_status(
                        endpoint="trade_book",
                        status=True
                    )

                    client.save()

                    break

                except OperationalError as e:

                    print(e)
                    time.sleep(0.2)

                    client.refresh_from_db()

                    client.update_last_endpoint_status(
                        endpoint="trade_book",
                        status=False,
                        error_type="db_error",
                        message=str(e)
                    )

                    client.save()

                except Exception as e:

                    client.refresh_from_db()

                    client.update_last_endpoint_status(
                        endpoint="trade_book",
                        status=False,
                        error_type="code_error",
                        message=str(e)
                    )

                    client.save()

                    traceback.print_exc()

                    break

            # Position Book

            position_book_status = position_book_response["status"]

            if position_book_status == False:

                print(f"Position Book - {position_book_response}")

                client.refresh_from_db()

                client.update_last_endpoint_status(
                    endpoint="position_book",
                    status=False,
                    error_type="broker_error",
                    message=position_book_response["message"]
                )

                client.save()

                position_book_data = []

            else:

                position_book_data = position_book_response["data"]

            save_attempts = 0

            while save_attempts < 5 and position_book_status:

                save_attempts += 1

                try:

                    with transaction.atomic():

                        for row in position_book_data:

                            broker_position_book_entry, create = BrokerPositionBookModel.objects.get_or_create(
                                client = client,
                                exchange = row["exchange"],
                                exchange_token = row["exchange_token"],
                                product_type = row["product_type"]
                            )

                            if create:

                                broker_position_book_entry.exchange_trading_symbol = row["trading_symbol"]

                                broker_position_book_entry.symbol = row["symbol"]
                                broker_position_book_entry.instrument_type = row["instrument_type"]
                                broker_position_book_entry.strike_price = row["strike_price"]
                                broker_position_book_entry.option_type = row["option_type"]
                                broker_position_book_entry.expiry_date = row["expiry_date"]

                            buy_quantity = int(row["buy_quantity"])
                            buy_price = float(row["buy_price"])
                            buy_value = float(row["buy_value"])
                            sell_quantity = int(row["sell_quantity"])
                            sell_price = float(row["sell_price"])
                            sell_value = float(row["sell_value"])

                            last_price = float(row["last_price"])

                            net_quantity = buy_quantity - sell_quantity
                            net_value = buy_value - sell_value

                            pnl = (net_quantity * last_price) - net_value

                            broker_position_book_entry.buy_quantity = buy_quantity
                            broker_position_book_entry.buy_price = buy_price
                            broker_position_book_entry.buy_value = buy_value

                            broker_position_book_entry.sell_quantity = sell_quantity
                            broker_position_book_entry.sell_price = sell_price
                            broker_position_book_entry.sell_value = sell_value

                            broker_position_book_entry.net_quantity = net_quantity
                            broker_position_book_entry.net_value = net_value

                            broker_position_book_entry.last_price = last_price

                            broker_position_book_entry.pnl = pnl

                            broker_position_book_entry.save()

                    client.refresh_from_db()

                    client.update_last_endpoint_status(
                        endpoint="position_book",
                        status=True
                    )

                    client.save()

                    break

                except OperationalError as e:

                    print(e)
                    time.sleep(0.2)

                    client.refresh_from_db()

                    client.update_last_endpoint_status(
                        endpoint="position_book",
                        status=False,
                        error_type="db_error",
                        message=str(e)
                    )

                    client.save()

                except Exception as e:

                    client.refresh_from_db()

                    client.update_last_endpoint_status(
                        endpoint="position_book",
                        status=False,
                        error_type="code_error",
                        message=str(e)
                    )

                    client.save()

                    traceback.print_exc()

                    break

            # Holding Book

            holding_book_status = holding_book_response["status"]

            if holding_book_status == False:

                print(f"Holding Book - {holding_book_response}")

                client.refresh_from_db()

                client.update_last_endpoint_status(
                    endpoint="holding_book",
                    status=False,
                    error_type="broker_error",
                    message=holding_book_response["message"]
                )

                client.save()

                holding_book_data = []

            else:

                holding_book_data = holding_book_response["data"]

            save_attempts = 0

            while save_attempts < 5 and holding_book_status:

                save_attempts += 1

                try:
                    
                    with transaction.atomic():

                        for row in holding_book_data:

                            broker_holding_book_entry, create = BrokerHoldingBookModel.objects.get_or_create(
                                client = client,
                                exchange = row["exchange"],
                                eq_isin = row["isin"]
                            )


                            buy_price = float(row["buy_price"])
                            total_quantity = int(row["total_quantity"])
                            
                            buy_value = buy_price * total_quantity

                            if create:
                                
                                broker_holding_book_entry.exchange_token = row["exchange_token"]
                                broker_holding_book_entry.exchange_trading_symbol = row["trading_symbol"]

                                broker_holding_book_entry.haircut = int(row["haircut"])

                                broker_holding_book_entry.total_quantity = total_quantity
                                broker_holding_book_entry.t1_quantity = int(row["t1_quantity"])
                                broker_holding_book_entry.collateral_quantity = int(row["collateral_quantity"])

                                broker_holding_book_entry.buy_price = buy_price
                                broker_holding_book_entry.buy_value = buy_value

                            last_price = float(row["last_price"])

                            current_value = last_price * total_quantity
                            pnl = current_value - buy_value

                            if buy_value == 0:
                                pnl_pct = 100

                            else:
                                pnl_pct = round((pnl * 100) / buy_value, 2)

                            broker_holding_book_entry.last_price = last_price

                            broker_holding_book_entry.current_value = current_value
                            broker_holding_book_entry.pnl = pnl
                            broker_holding_book_entry.pnl_pct = pnl_pct

                            broker_holding_book_entry.save()

                    client.refresh_from_db()

                    client.update_last_endpoint_status(
                        endpoint="holding_book",
                        status=True
                    )

                    client.save()

                    break

                except OperationalError as e:

                    print(e)
                    time.sleep(0.2)

                    client.refresh_from_db()

                    client.update_last_endpoint_status(
                        endpoint="holding_book",
                        status=False,
                        error_type="db_error",
                        message=str(e)
                    )

                    client.save()

                except Exception as e:

                    client.refresh_from_db()

                    client.update_last_endpoint_status(
                        endpoint="holding_book",
                        status=False,
                        error_type="code_error",
                        message=str(e)
                    )

                    client.save()

                    traceback.print_exc()

                    break

            # Funds
            
            margin_statement_status = margin_statement_response["status"]

            if margin_statement_status == False:

                print(f"Fund Statement Book - {margin_statement_response}")

                client.refresh_from_db()

                client.update_last_endpoint_status(
                    endpoint="margin_statement",
                    status=False,
                    error_type="broker_error",
                    message=margin_statement_response["message"]
                )

                client.save()

                continue

            else:
                print("margin statement response common fetch", margin_statement_response)
                margin_statement_data = margin_statement_response["data"]

            try:

                cash_margin = float(margin_statement_data["cash_margin"])
                collateral_value = float(margin_statement_data["collateral_value"])
                notional_cash = float(margin_statement_data["notional_cash"])
                margin_used = float(margin_statement_data["margin_used"])
                available_margin = float(margin_statement_data["available_margin"])
                total_margin = float(margin_statement_data["total_margin"])

                margin_statement_entry, _ = BrokerMarginStatementModel.objects.get_or_create(
                    client = client,
                    statement_date = date.today()
                )

                margin_statement_entry.cash_margin = cash_margin
                margin_statement_entry.collateral_value = collateral_value
                margin_statement_entry.notional_cash = notional_cash
                margin_statement_entry.margin_used = margin_used
                margin_statement_entry.available_margin = available_margin
                margin_statement_entry.total_margin = total_margin

                margin_statement_entry.save()

            except Exception as e:

                client.refresh_from_db()

                client.update_last_endpoint_status(
                    endpoint="margin_statement",
                    status=False,
                    error_type="code_error",
                    message=str(e)
                )

                client.save()

                traceback.print_exc()

        time_taken = time.time() - start_time

        print(f"Fetch Cycle took {time_taken}")
        break

        time.sleep(max(5, abs(5 - time_taken)))

        if (datetime.now().time() > tm(15,40,0,0) and datetime.now().time() < tm(17,0,0,0)) or datetime.now().time() > tm(22,0,0,0):
            print(f'Exiting All Broker Data Fetch V1')

            break

# common_all_broker_fetch_data_v1.delay()
