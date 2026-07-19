import asyncio
from datetime import datetime
import functools
import hashlib
import json
import logging
import aiohttp
import pandas as pd
import pyotp
from asgiref.sync import sync_to_async

from apps.broker_gateway.models import InstrumentMasterModel
from apps.users.models import ClientProfile
from getmac import get_mac_address as gma

def with_retry(total_attempts=5, delay=2):

    def decorator(func):

        @functools.wraps(func)
        async def wrapper(self, *args, **kwargs):

            attempts_limit = kwargs.pop("total_attempts", total_attempts)
            sleep_seconds = kwargs.pop("retry_delay", delay)

            attempt = 0
            response =None

            while attempt < attempts_limit:

                attempt += 1

                self.logger.info(f"{func.__name__} Attempt - {attempt}", extra=self.extra_log_details)

                response = await func(self, *args, **kwargs)

                if response.get("status") == True:
                    return response

                if attempt >= attempts_limit:
                    return response

                await asyncio.sleep(sleep_seconds)

            return response

        return wrapper

    return decorator

class InfinnBrokerGateway:

    base_url = "https://api.infinn.in/NorenWClientAPI"

    # ORDER TYPE
    ORDER_TYPE_MARKET = "MKT"
    ORDER_TYPE_LIMIT = "LMT"
    ORDER_TYPE_SL_LIMIT = "SL-LMT"
    ORDER_TYPE_SL_MARKET = "SL-MKT"

    # PRODUCT TYPE
    PRODUCT_TYPE_CNC = 'C'
    PRODUCT_TYPE_NRML = 'M'
    PRODUCT_TYPE_MIS = 'I'
    PRODUCT_TYPE_MTF = 'F'

    # TRANSACTION TYPE
    TRANSACTION_TYPE_BUY  = "B"
    TRANSACTION_TYPE_SELL = "S"

    # VALIDITY
    VALIDITY_DAY = "DAY"
    VALIDITY_IOC = "IOC"

    # AMO
    AMO_YES = "Yes"

    # RATE LIMIT
    RATE_LIMIT = 10

    def __init__(self, client:ClientProfile, log_type = "CommonFetchDataService", instrument_master = None):
        self.client = client
        self.broker_details_extra_fields = self.client.broker_details_extra_fields
        self.user_id = self.broker_details_extra_fields.get("user_id")
        self.password = self.broker_details_extra_fields.get("password")
        self.tfa = self.broker_details_extra_fields.get("tfa")
        self.access_token = self.broker_details_extra_fields.get("access_token")
        self.instrument_master = instrument_master
        self.imei = gma()

        if not self.user_id or not self.password:
            raise ValueError("Missing required credentials")

        self.proxy_ip = self.broker_details_extra_fields.get("proxy_ip", "")
        self.proxy_username = self.broker_details_extra_fields.get("proxy_username", "")
        self.proxy_password = self.broker_details_extra_fields.get("proxy_password", "")
        self.proxy_port = self.broker_details_extra_fields.get("proxy_port", "3128")

        self.proxy_ip = f'http://{self.proxy_username}:{self.proxy_password}@{self.proxy_ip}:{self.proxy_port}'

        self.headers = {
            "Content-Type": "application/json",
        }

        if log_type != "AuthenticationService":
            self.access_token = self.broker_details_extra_fields.get("access_token")

        self.extra_log_details = {
            "helper_name": self.__class__.__name__,
            "broker_client_code": self.client.broker_client_code
        }

        self.logger = logging.getLogger(log_type)
        self.logger.info(f"headers - {self.headers}", extra=self.extra_log_details)

    async def _send_request(self, method, endpoint, params=None, headers=None):

        if params is None:
            params = {}

        request_headers = headers if headers is not None else self.headers

        url = f"{self.base_url}{endpoint}"

        self.logger.info(f"{method} {url}", extra=self.extra_log_details)
        self.logger.info(f"{params}", extra=self.extra_log_details)

        final_payload = f"jData={json.dumps(params)}&jKey={self.access_token}"

        try:
            async with aiohttp.request(
                method=method,
                url=url,
                data=final_payload,
                headers=request_headers,
                proxy = self.proxy_ip if self.proxy_ip else None,
            ) as response:

                response_text = await response.text()

                self.logger.info(f"Response {response_text}", extra=self.extra_log_details)

                if response.status == 200:
                    return {
                        "status": True,
                        "message": await response.json()
                    }

                elif response.status == 401:
                    return{
                        "status": False,
                        "message": "Unauthorized Access"
                    }
                else:
                    try:
                        return {
                            "status": False,
                            "message": await response.json()
                        }

                    except:
                        return {
                            "status": False,
                            "message": await response.text()
                        }

        except asyncio.TimeoutError:

            return {
                "status": False,
                "message": f"Request Timeout Exception: method - {method}, endpoint - {endpoint}, params - {params}."
            }

        except Exception as e:
            self.logger.exception(f"Request Exception {e}", extra=self.extra_log_details)
            return{
                "status": False,
                "message": f"Request Exception: {e}"
            }

    async def authenticate(self):

        auth_headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        }

        encrypted_password = hashlib.sha256(self.password.encode()).hexdigest()
        key = self.user_id + "|" + "S3cur3!d"
        encrypted_appkey = hashlib.sha256(key.encode("utf-8")).hexdigest()

        payload = {
            "apkversion": "W2_20250826",
            "uid": self.user_id,
            "pwd": encrypted_password,
            "factor2": pyotp.TOTP(self.tfa).now(),
            "vc": "NOREN_API",
            "appkey": encrypted_appkey,
            "imei": self.imei,
            "source": "API",
        }

        payload_response = await self._send_request("POST", "/QuickAuth", params=payload, headers=auth_headers)

        self.logger.info(f"Payload Response {payload_response}", extra=self.extra_log_details)


        if not payload_response["status"]:
            return payload_response

        try:
            broker_data = payload_response["message"]

            if broker_data.get("stat") == "Not_Ok":
                return {
                    "status": False,
                    "message": broker_data["emsg"]
                }

            token = broker_data.get("susertoken")

        except Exception as e:
            self.logger.exception(f"Unexpected response shape: {e}")
            return{
                "status": False,
                "message": f"Unexpected response shape: {e}"
            }

        self.access_token = token

        self.broker_details_extra_fields["access_token"] = token
        self.client.broker_details_extra_fields = self.broker_details_extra_fields
        await self.client.asave()

        self.logger.info("TOKEN GENERATED", extra=self.extra_log_details)

        return {
            "status": True,
            "message": "TOKEN GENERATED SUCCESSFULLY"
        }

    @with_retry(total_attempts=5)
    async def order_book(self, total_attempts=None):
        required_data = {
            "uid": self.user_id,
            "actid": self.user_id
        }
        return await self._send_request("POST", "/OrderBook", params=required_data)

    @with_retry(total_attempts=5)
    async def trade_book(self, total_attempts=None):
        required_data = {
            "uid": self.user_id,
            "actid": self.user_id
        }
        return await self._send_request("POST", "/TradeBook", params=required_data)

    @with_retry(total_attempts=5)
    async def position_book(self, total_attempts=None):
        required_data = {
            "uid": self.user_id,
            "actid": self.user_id
        }
        return await self._send_request("POST", "/PositionBook", params=required_data)

    @with_retry(total_attempts=5)
    async def holding_book(self, product_type, total_attempts=None):
        required_data = {
            "uid": self.user_id,
            "actid": self.user_id,
            "prd": product_type
        }

        return await self._send_request("POST", "/Holdings", params=required_data)

    @with_retry(total_attempts=5)
    async def margin_statement(self, total_attempts=None):
        required_data = {
            "uid": self.user_id,
            "actid": self.user_id
        }
        return await self._send_request("POST", "/Limits", params=required_data)

    async def place_order(self, pre_processing_response):

        if pre_processing_response["status"]:

            params = pre_processing_response["params"]

            return await self._send_request("POST", "/PlaceOrder", params=params)

        else:
            return pre_processing_response

    async def place_order_pre_processing(self, order):

        self.logger.info(f"Place {order}", extra=self.extra_log_details)

        if 'status' in order and order['status'].upper() == 'Order Not Placed'.upper():
            self.logger.exception(f"{order}", extra=self.extra_log_details)

            return {
                'status': False,
                'message': order['message']
            }

        symbol_token = order["exchange_token"]
        exchange = order["exchange"]

        try:
            instrument_master_entry = await sync_to_async(
                InstrumentMasterModel.objects.exclude(zerodha_segment="INDICES").get
            )(
                exchange=exchange,
                exchange_token=symbol_token
            )

        except Exception as e:
            self.logger.exception(f"Instrument not found | {symbol_token} | {exchange}", extra=self.extra_log_details)
            return {
                "status": False,
                "message": f"Instrument Not Found in DB | {symbol_token} | {exchange}"
            }

        # Trading symbol is same for progressive and as well as infinn.

        if instrument_master_entry.progressive_trading_symbol == "PROGRESSIVE":
            self.logger.exception(
                f"Infinn(progressive)_trading_symbol Not Found in DB | {symbol_token} | {exchange} | {order['exchange_trading_symbol']}")
            return {
                'status': False,
                'message': f"Infinn(progressive)_trading_symbol Not Found in DB | {symbol_token} | {exchange} | {order['exchange_trading_symbol']}"
            }

        trading_symbol = instrument_master_entry.progressive_trading_symbol

        if order["transaction_type"].upper() in ["B", "BUY"]:
            transaction_type = self.TRANSACTION_TYPE_BUY

        elif order["transaction_type"].upper() in ["S", "SELL"]:
            transaction_type = self.TRANSACTION_TYPE_SELL

        else:

            self.logger.error(f"transaction_type {order['transaction_type'].upper()} not in [B, BUY, S, SELL]",
                              extra=self.extra_log_details)

            return {
                'status': False,
                'message': f"transaction_type not in correct format: {order['transaction_type']},  Required : [B, BUY, S, SELL]"
            }

        if order["order_type"].upper() == "LIMIT":
            ordertype = self.ORDER_TYPE_LIMIT

        elif order["order_type"].upper() == "STOPLOSS_LIMIT":
            ordertype = self.ORDER_TYPE_SL_LIMIT

        else:

            self.logger.error(f"order_type {order['order_type'].upper()} not in [LIMIT, STOPLOSS_LIMIT]",
                              extra=self.extra_log_details)

            return {
                'status': False,
                'message': f"order_type not in correct format: {order['order_type']},  Required : [LIMIT, STOPLOSS_LIMIT]"
            }

        try:
            quantity = int(float(order['order_quantity']))

        except Exception as e:

            self.logger.exception(f"order_quantity ({order['order_quantity']}) not Integer",
                                  extra=self.extra_log_details)

            return {
                'status': False,
                'message': f'order_quantity not in correct format: {order["order_quantity"]}, Required : 0'
            }

        if order['product_type'].upper() == 'DELIVERY' and order['exchange'].upper() in ['BSE', 'NSE']:
            producttype = self.PRODUCT_TYPE_CNC

        elif order['product_type'].upper() == 'MARGIN' and order['exchange'].upper() in ['BSE', 'NSE']:
            producttype = self.PRODUCT_TYPE_MTF

        elif order['product_type'].upper() == 'DELIVERY' and order['exchange'].upper() == 'NFO':
            producttype = self.PRODUCT_TYPE_NRML

        elif order['product_type'].upper() == 'INTRADAY':
            producttype = self.PRODUCT_TYPE_MIS

        else:

            self.logger.error(
                f"product_type ({order['product_type'].upper()}) not in [DELIVERY, MARGIN, INTRADAY] or exchange ({order['exchange'].upper()}) not in [NSE, BSE, NFO]",
                extra=self.extra_log_details)

            return {
                'status': False,
                'message': f'product_type and exchange not in correct format: ({order["product_type"]}, {order["exchange"]}, Required : [(DELIVERY, MARGIN, INTRADAY), (NSE, BSE, NFO)]'
            }

        try:
            price = float(order['order_price'])

        except Exception as e:

            self.logger.exception(f"order_price ({order['order_price']}) not Float",
                                  extra=self.extra_log_details)

            return {
                'status': False,
                'message': f'order_price not in correct format: {order["order_price"]}, Required : 0'
            }

        try:
            trigger_price = float(order['trigger_price'])

        except Exception as e:

            self.logger.exception(f"trigger_price ({order['trigger_price']}) not Float",
                                  extra=self.extra_log_details)

            return {
                'status': False,
                'message': f'trigger_price not in correct format: {order["trigger_price"]}, Required : 0'
            }

        try:

            disclosed_quantity = int(float(order['disclosed_quantity']))

        except Exception as e:

            self.logger.exception(f"disclosed_quantity ({order['disclosed_quantity']}) not Integer",
                                  extra=self.extra_log_details)

            return {
                'status': False,
                'message': f'disclosed_quantity not in correct format -> Passing : {order["disclosed_quantity"]}, Required : 0'
            }

        if order['validity'].upper() == 'DAY':
            duration = self.VALIDITY_DAY

        elif order['validity'].upper() == 'IOC':
            duration = self.VALIDITY_IOC
        else:

            self.logger.error(f"validity ({order['validity'].upper()}) not in [DAY, IOC]", extra=self.extra_log_details)

            return {
                'status': False,
                'message': f'validity not in correct format: {order["validity"]}, Required : [DAY, IOC]'
            }

        if order.get("is_amo") == True:
            amo = self.AMO_YES
        else:
            amo = "No"

        return {
            'status': True,
            'params': {
                'uid': self.user_id,
                'actid': self.user_id,
                'exch': exchange,
                'tsym': trading_symbol,
                'qty': str(quantity),
                'prc': str(price),
                'trgprc': str(trigger_price),
                'dscqty': str(disclosed_quantity),
                'prd': producttype,
                'trantype': transaction_type,
                'prctyp': ordertype,
                'ret': duration,
                'amo': amo
            }
        }

    async def order_placement_request(self, order_list):

        request_list = []
        response_list = []

        for order in order_list:
            response = await self.place_order_pre_processing(order)

            request_list.append(self.place_order(response))

        for i in range(0, len(request_list), self.RATE_LIMIT):
            response_list += await(asyncio.gather(*request_list[i: i + self.RATE_LIMIT]))

            await asyncio.sleep(1)

        await asyncio.sleep(2)

        order_book_attempt = False
        order_book_df = None

        final_response_list = []

        for order, response in zip(order_list, response_list):

            self.logger.info(f"Placement Input Parameters - {order}", extra=self.extra_log_details)
            self.logger.info(f"Placement Output Response - {response}", extra=self.extra_log_details)

            try:
                if response["status"] == False:
                    final_response_list.append(response)

                else:

                    if order_book_attempt == False:

                        order_book_attempt = True

                        order_book_response = await self.order_book()

                        if order_book_response["status"] == True:

                            broker_data = order_book_response["message"]

                            if isinstance(broker_data, list):
                                order_book_df = pd.DataFrame(broker_data)

                            else:
                                order_book_df = None

                        else:
                            order_book_df = None

                    broker_response = response["message"]

                    if broker_response["stat"].upper() == "OK":

                        if order_book_df is None:

                            order_price = order["order_price"]
                            trigger_price = order["trigger_price"]

                            order_quantity = order["order_quantity"]
                            disclosed_quantity = order["disclosed_quantity"]

                            average_traded_price = 0
                            traded_quantity = 0

                            order_timestamp = datetime.now()

                            order_status = "OPEN"
                            remarks = ""

                        else:
                            order_book_row = \
                            order_book_df[order_book_df["norenordno"].astype(str) == str(broker_response["norenordno"])].iloc[0]

                            order_price = order_book_row["prc"]
                            if pd.isna(order_price):
                                order_price = 0

                            trigger_price = order_book_row.get("trgprc", 0)
                            if pd.isna(trigger_price):
                                trigger_price = 0

                            order_quantity = order_book_row["qty"]
                            if pd.isna(order_quantity):
                                order_quantity = 0


                            disclosed_quantity = order_book_row["dscqty"]
                            if pd.isna(disclosed_quantity):
                                disclosed_quantity = 0

                            average_traded_price = order_book_row.get("avgprc", 0)
                            if pd.isna(average_traded_price):
                                average_traded_price = 0

                            traded_quantity = order_book_row.get("fillshares", 0)
                            if pd.isna(traded_quantity):
                                traded_quantity = 0

                            _order_status = order_book_row["status"].upper()
                            order_status = self.get_order_status(_order_status)

                            remarks = order_book_row.get("rejreason", "")
                            if pd.isna(remarks):
                                remarks = ""

                            order_timestamp = datetime.strptime(f"{order_book_row['norentm']}+0530",
                                                                "%H:%M:%S %d-%m-%Y%z")

                        final_response_list.append({
                            "status": True,
                            "details": {
                                "broker_order_id": broker_response["norenordno"],
                                "broker": self.client.broker_name,
                                "order_price": order_price,
                                "trigger_price": trigger_price,
                                "order_quantity": order_quantity,
                                "disclosed_quantity": disclosed_quantity,
                                "average_traded_price": average_traded_price,
                                "traded_quantity": traded_quantity,
                                "order_timestamp": order_timestamp,
                                "order_status": order_status,
                                "remarks": remarks
                            }
                        })

                    else:
                        final_response_list.append({
                            "status": False,
                            "message": {
                                'input_parameters': order,
                                'response': response
                            }
                        })

            except Exception as e:

                self.logger.exception("Exception in Post Order Placement Processing", extra=self.extra_log_details)

                final_response_list.append({
                    'status': False,
                    'message': {
                        'input_parameters': order,
                        'response': response,
                        'error': str(e)
                    }
                })

        return {
            "client_username": self.client.user.username,
            "response_list": final_response_list
        }

    async def modify_order(self, pre_processing_response):

        if pre_processing_response["status"] == True:

            params = pre_processing_response["params"]

            return await self._send_request("POST", "/ModifyOrder", params=params)

        else:
            return pre_processing_response

    async def modify_order_pre_processing(self, order, order_book_df):

        self.logger.info(f"Modify {order}", extra=self.extra_log_details)

        if 'status' in order and order['status'].upper() == 'Order Not Modified'.upper():
            self.logger.exception(f"{order}", extra=self.extra_log_details)

            return {
                'status': False,
                'message': order['message']
            }
        if order_book_df is None:
            return {
                "status": False,
                "message": f"order_book not available for broker_order_id: {order['broker_order_id']}"
            }

        try:
            order_book_row = order_book_df[order_book_df["norenordno"] == order["broker_order_id"]].iloc[0]

        except Exception as e:

            self.logger.exception(f'broker_order_id not found in order_book: {order["broker_order_id"]}',
                                  extra=self.extra_log_details)

            return {
                'status': False,
                'message': f'broker_order_id not found in order_book: {order["broker_order_id"]}'
            }

        symbol_token = order["exchange_token"]
        exchange = order["exchange"]

        try:
            instrument_master_entry = await sync_to_async(
                InstrumentMasterModel.objects.exclude(zerodha_segment="INDICES").get
            )(
                exchange=exchange,
                exchange_token=symbol_token
            )

        except Exception as e:
            self.logger.exception(f"Instrument not found | {symbol_token} | {exchange}", extra=self.extra_log_details)
            return {
                "status": False,
                "message": f"Instrument Not Found in DB | {symbol_token} | {exchange}"
            }

        # Trading symbol is same for progressive and as well as infinn.

        if instrument_master_entry.progressive_trading_symbol == "PROGRESSIVE":
            self.logger.exception(
                f"Infinn(progressive)_trading_symbol Not Found in DB | {symbol_token} | {exchange} | {order['exchange_trading_symbol']}")
            return {
                'status': False,
                'message': f"Infinn(progressive)_trading_symbol Not Found in DB | {symbol_token} | {exchange} | {order['exchange_trading_symbol']}"
            }

        trading_symbol = instrument_master_entry.progressive_trading_symbol

        if order["order_type"].upper() == "LIMIT":
            ordertype = self.ORDER_TYPE_LIMIT

        elif order["order_type"].upper() == "STOPLOSS_LIMIT":
            ordertype = self.ORDER_TYPE_SL_LIMIT

        else:

            self.logger.error(f"order_type {order['order_type']} not in [LIMIT, STOPLOSS_LIMIT]",
                              extra=self.extra_log_details)

            return {
                'status': False,
                'message': f"order_type not in correct format: {order['order_type'].upper()},  Required : [LIMIT, STOPLOSS_LIMIT]"
            }

        try:
            quantity = int(float(order['order_quantity']))

        except Exception as e:

            self.logger.exception(f"order_quantity ({order['order_quantity']}) not Integer",
                                  extra=self.extra_log_details)

            return {
                'status': False,
                'message': f'order_quantity not in correct format: {order["order_quantity"]}, Required : 0'
            }

        try:
            price = float(order['order_price'])

        except Exception as e:

            self.logger.exception(f"order_price ({order['order_price']}) not Float",
                                  extra=self.extra_log_details)

            return {
                'status': False,
                'message': f'order_price not in correct format: {order["order_price"]}, Required : 0'
            }

        try:
            triggerprice = float(order['trigger_price'])

        except Exception as e:

            self.logger.exception(f"trigger_price ({order['trigger_price']}) not Float",
                                  extra=self.extra_log_details)

            return {
                'status': False,
                'message': f'trigger_price not in correct format: {order["trigger_price"]}, Required : 0'
            }

        try:

            disclosedquantity = int(float(order['disclosed_quantity']))

        except Exception as e:

            self.logger.exception(f"disclosed_quantity ({order['disclosed_quantity']}) not Integer",
                                  extra=self.extra_log_details)

            return {
                'status': False,
                'message': f'disclosed_quantity not in correct format: {order["disclosed_quantity"]}, Required : 0'
            }

        if order['validity'].upper() == 'DAY':
            duration = self.VALIDITY_DAY

        elif order['validity'].upper() == 'IOC':
            duration = self.VALIDITY_IOC

        else:

            self.logger.error(f"validity ({order['validity'].upper()}) not in [DAY, IOC]", extra=self.extra_log_details)

            return {
                'status': False,
                'message': f'validity not in correct format: {order["validity"]}, Required : [DAY, IOC]'
            }
        params = {
            'uid': self.user_id,
            'norenordno': order["broker_order_id"],
            'exch': exchange,
            'tsym': trading_symbol,
            'qty': str(quantity),
            'prc': str(price),
            'dscqty': str(disclosedquantity),
            'prctyp': ordertype,
            'ret': duration
        }

        if ordertype == self.ORDER_TYPE_SL_LIMIT:
            params['trgprc'] = str(triggerprice)

        return {
            'status': True,
            'params': params
        }


    async def order_modification_request(self, modify_list):

        request_list = []
        response_list = []

        order_book_df = None

        order_book_attempt = False

        for order in modify_list:

            if order_book_attempt == False:

                order_book_attempt = True

                order_book_response = await self.order_book()

                if order_book_response["status"] == True:

                    broker_data = order_book_response["message"]

                    if isinstance(broker_data, list):
                        order_book_df = pd.DataFrame(broker_data)

                    else:
                        order_book_df = None

                else:
                    order_book_df = None

            response = await self.modify_order_pre_processing(order, order_book_df)

            request_list.append(self.modify_order(response))

        for i in range(0, len(request_list), self.RATE_LIMIT):
            response_list += await(asyncio.gather(*request_list[i: i + self.RATE_LIMIT]))

            await asyncio.sleep(1)

        await asyncio.sleep(2)

        order_book_attempt = False
        order_book_df = None

        final_response_list = []

        for order, response in zip(modify_list, response_list):

            self.logger.info(f"Modification Input Parameters - {order}", extra=self.extra_log_details)
            self.logger.info(f"Modification Output Response - {response}", extra=self.extra_log_details)

            try:

                if not response['status']:

                    final_response_list.append(response)

                else:

                    if not order_book_attempt:

                        order_book_attempt = True

                        order_book_response = await self.order_book()

                        if order_book_response["status"] == True:

                            broker_data = order_book_response["message"]

                            if isinstance(broker_data, list):
                                order_book_df = pd.DataFrame(broker_data)

                            else:
                                order_book_df = None

                        else:
                            order_book_df = None

                    broker_response = response["message"]

                    if broker_response["stat"].upper() == "OK":

                        if order_book_df is None:

                            order_price = order["order_price"]
                            trigger_price = order["trigger_price"]

                            order_quantity = order["order_quantity"]
                            disclosed_quantity = order["disclosed_quantity"]
                            average_traded_price = 0
                            traded_quantity = 0

                            order_timestamp = datetime.now()

                            order_status = "OPEN"
                            remarks = ""

                            product_type = order["product_type"]

                        else:

                            order_book_row = \
                                order_book_df[order_book_df["norenordno"].astype(str) == str(order["broker_order_id"])].iloc[0]

                            order_price = order_book_row["prc"]
                            if pd.isna(order_price):
                                order_price = 0

                            trigger_price = order_book_row.get("trgprc", 0)
                            if pd.isna(trigger_price):
                                trigger_price = 0

                            order_quantity = order_book_row["qty"]
                            if pd.isna(order_quantity):
                                order_quantity = 0

                            disclosed_quantity = order_book_row["dscqty"]
                            if pd.isna(disclosed_quantity):
                                disclosed_quantity = 0

                            average_traded_price = order_book_row.get("avgprc", 0)
                            if pd.isna(average_traded_price):
                                average_traded_price = 0

                            traded_quantity = order_book_row.get("fillshares", 0)
                            if pd.isna(traded_quantity):
                                traded_quantity = 0

                            order_timestamp = datetime.strptime(f"{order_book_row['norentm']}+0530",
                                                                "%H:%M:%S %d-%m-%Y%z")

                            _order_status = order_book_row["status"].upper()
                            order_status = self.get_order_status(_order_status)

                            _product_type = order_book_row["prd"].upper()
                            product_type = self.get_product_type(_product_type)

                            remarks = order_book_row.get("rejreason", "")
                            if pd.isna(remarks):
                                remarks = ""

                        final_response_list.append({
                            'status': True,
                            'details': {
                                "broker_order_id": order["broker_order_id"],
                                "broker": self.client.broker_name,
                                "order_price": order_price,
                                "trigger_price": trigger_price,
                                "order_quantity": order_quantity,
                                "disclosed_quantity": disclosed_quantity,
                                "average_traded_price": average_traded_price,
                                "traded_quantity": traded_quantity,
                                "order_timestamp": order_timestamp,
                                "order_status": order_status,
                                "product_type": product_type,
                                "remarks": remarks
                            }
                        })

                    else:

                        final_response_list.append({
                            "status": False,
                            "message": broker_response
                        })

            except Exception as e:

                self.logger.exception("Exception in Post Order Modification Processing", extra=self.extra_log_details)

                final_response_list.append({
                    'status': False,
                    'message': {
                        'input_parameters': order,
                        'response': response,
                        'error': str(e)
                    }
                })

        return {
            "client_username": self.client.user.username,
            "response_list": final_response_list
        }

    async def cancel_order(self, pre_processing_response):

        if pre_processing_response["status"]:

            params = pre_processing_response["params"]

            return await self._send_request("POST", "/CancelOrder", params=params)

        else:
            return pre_processing_response

    async def cancel_order_pre_processing(self, order):

        self.logger.info(f"Cancel {order}", extra=self.extra_log_details)

        if "status" in order and order["status"].upper() == "Order Not Cancelled".upper():
            self.logger.exception(f"{order}", extra=self.extra_log_details)
            return {
                "status": False,
                "message": order["message"]
            }

        return {
            "status": True,
            "params": {
                "uid": self.user_id,
                "norenordno": order["broker_order_id"],
            }
        }

    async def order_cancellation_request(self, cancel_list):

        request_list = []
        response_list = []

        order_book_df = None
        order_book_attempt = False

        for order in cancel_list:

            if not order_book_attempt:

                order_book_attempt = True

                order_book_response = await self.order_book()

                if order_book_response["status"] == True:

                    broker_data = order_book_response["message"]

                    if isinstance(broker_data, list):
                        order_book_df = pd.DataFrame(broker_data)

            response = await self.cancel_order_pre_processing(order, order_book_df)

            request_list.append(self.cancel_order(response))

        for i in range(0, len(request_list), self.RATE_LIMIT):
            response_list += await(asyncio.gather(*request_list[i: i + self.RATE_LIMIT]))

            await asyncio.sleep(1)

        await asyncio.sleep(2)

        final_response_list = []

        for order, response in zip(cancel_list, response_list):

            self.logger.info(f"Cancellation Input Parameters - {order}", extra=self.extra_log_details)
            self.logger.info(f"Cancellation Output Response - {response}", extra=self.extra_log_details)

            try:

                if response['status'] == False:

                    final_response_list.append(response)

                else:

                    broker_response = response["message"]

                    if broker_response["stat"].upper() == "OK":

                        final_response_list.append({
                            "status": True,
                            "details": {
                                "broker_order_id": order["broker_order_id"],
                                "broker": self.client.broker_name,
                                "order_status": "CANCELLED"
                            }
                        })

                    else:

                        final_response_list.append({
                            "status": False,
                            "message": broker_response
                        })

            except Exception as e:

                self.logger.exception("Exception in Post Order Cancellation Processing", extra=self.extra_log_details)

                final_response_list.append({
                    'status': False,
                    'message': {
                        'input_parameters': order,
                        'response': response,
                        'error': str(e)
                    }
                })

        return {
            "client_username": self.client.user.username,
            "response_list": final_response_list
        }

    async def common_format_order_book(self):

        self.logger.info(f"Order Book", extra=self.extra_log_details)

        order_book_response = await self.order_book(total_attempts=1)

        self.logger.info(f"Order Book Response - {order_book_response}", extra=self.extra_log_details)

        if not order_book_response["status"]:
            return order_book_response

        broker_data = order_book_response.get("message", [])

        if not isinstance(broker_data, list) or not broker_data:
            return {
                "status": False,
                "message": broker_data
            }

        broker_data_list = broker_data

        common_format_list = []

        for row in broker_data_list:

            if row.get("stat") != "Ok":
                self.logger.error(f"Invalid order row - {row}", extra=self.extra_log_details)
                continue

            try:
                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    exchange=str(row.get("exch")),
                    exchange_token=str(row.get("token"))
                )

            except Exception as e:
                self.logger.error(f"{row['exch']} - {row['token']} Not Found", extra=self.extra_log_details)
                continue

            _order_type = str(row.get("prctyp")).upper()
            order_type = self.get_order_type(_order_type)

            _order_status = str(row.get("status")).upper()
            order_status = self.get_order_status(_order_status)

            _product_type = str(row.get("prd")).upper()
            product_type = self.get_product_type(_product_type)

            _transaction_type = str(row.get("trantype", "")).upper()
            transaction_type = "BUY" if _transaction_type == self.TRANSACTION_TYPE_BUY else "SELL"

            # order timestamp
            exchange_time = row.get("exch_tm")

            if exchange_time:
                order_time = datetime.strptime(f"{exchange_time}+0530", "%d-%m-%Y %H:%M:%S%z")
                order_timestamp = order_time.strftime("%Y-%m-%dT%H:%M:%S%z")
            else:
                order_timestamp = ""

            # norentm is present for every order (including AMO). exch_tm is empty for AMO.

            noren_time = row.get("norentm", "").strip()
            dt = datetime.strptime(f"{noren_time}+0530", "%H:%M:%S %d-%m-%Y%z") if noren_time else None
            exchange_timestamp = dt.strftime("%Y-%m-%dT%H:%M:%S%z") if dt else ""

            amo = row.get("amo", "No") == self.AMO_YES

            common_format_list.append({
                "order_id": row["norenordno"],
                "exchange_order_id": row.get("exchordid", ""),
                "status": order_status,
                "remarks": row.get("remarks", ""),
                "order_timestamp": order_timestamp,
                "exchange_timestamp": exchange_timestamp,
                "amo": amo,
                "exchange": instrument_master_entry.exchange,
                "exchange_token": instrument_master_entry.exchange_token,
                "trading_symbol": instrument_master_entry.exchange_trading_symbol,
                "symbol": instrument_master_entry.symbol,
                "instrument_type": instrument_master_entry.instrument_type,
                "strike_price": instrument_master_entry.strike_price,
                "option_type": instrument_master_entry.option_type,
                "expiry_date": instrument_master_entry.expiry_date.strftime("%Y-%m-%d"),
                "order_type": order_type,
                "transaction_type": transaction_type,
                "validity": str(row.get("ret", "")).upper(),
                "product_type": product_type,
                "quantity": str(row.get("qty", 0)),
                "disclosed_quantity": str(row.get("dscqty", 0)),
                "order_price": str(row.get("prc", 0)),
                "trigger_price": str(row.get("trgprc", 0)),
                "average_traded_price": str(row.get("avgprc", 0)),
                "traded_quantity": str(row.get("fillshares", 0))
            })

        return {
            "status": True,
            "data": common_format_list
        }

    async def common_format_trade_book(self):

        self.logger.info(f"Trade Book", extra=self.extra_log_details)

        trade_book_response = await self.trade_book(total_attempts=1)

        self.logger.info(f"Trade Book Response - {trade_book_response}", extra=self.extra_log_details)

        if not trade_book_response["status"]:
            return trade_book_response

        broker_data = trade_book_response.get("message", [])

        if not isinstance(broker_data, list) or not broker_data:
            return {
                "status": False,
                "message": broker_data
            }

        broker_data_list = broker_data

        common_format_list = []

        for row in broker_data_list:

            if row.get("stat") != "Ok":
                self.logger.error(f"Invalid trade row - {row}", extra=self.extra_log_details)
                continue

            try:
                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    exchange=str(row.get("exch")),
                    exchange_token=str(row.get("token"))
                )
            except Exception as e:
                self.logger.error(f'{row["exch"]} - {row["token"]} Not Found', extra=self.extra_log_details)
                continue

            _product_type = str(row.get("prd")).upper()
            product_type = self.get_product_type(_product_type)

            _transaction_type = str(row.get("trantype", "")).upper()
            transaction_type = "BUY" if _transaction_type == self.TRANSACTION_TYPE_BUY else "SELL"

            trade_time = row.get("fltm")
            if trade_time and trade_time != 0:
                dt = datetime.strptime(f"{trade_time}+0530", "%d-%m-%Y %H:%M:%S%z")
                complete_timestamp = dt.strftime("%Y-%m-%dT%H:%M:%S%z")
            else:
                complete_timestamp = ""

            exch_time = row.get("exch_tm")
            if exch_time and exch_time != 0:
                dt = datetime.strptime(f"{exch_time}+0530", "%d-%m-%Y %H:%M:%S%z")
                exchange_timestamp = dt.strftime("%Y-%m-%dT%H:%M:%S%z")
            else:
                exchange_timestamp = ""

            common_format_list.append({
                "order_id": row.get("norenordno"),
                "exchange_order_id": row.get("exchordid"),
                "trade_id": row.get("flid"),
                "completed_timestamp": complete_timestamp,
                "exchange_timestamp": exchange_timestamp,
                "exchange": instrument_master_entry.exchange,
                "exchange_token": instrument_master_entry.exchange_token,
                "trading_symbol": instrument_master_entry.exchange_trading_symbol,
                "symbol": instrument_master_entry.symbol,
                "instrument_type": instrument_master_entry.instrument_type,
                "strike_price": instrument_master_entry.strike_price,
                "option_type": instrument_master_entry.option_type,
                "expiry_date": instrument_master_entry.expiry_date.strftime("%Y-%m-%d"),
                "transaction_type": transaction_type,
                "product_type": product_type,
                "traded_price": str(row.get("flprc", 0)),
                "traded_quantity": str(row.get("flqty", 0)),
            })

        return {
            "status": True,
            "data": common_format_list
        }

    async def common_format_position_book(self):

        self.logger.info(f"Position Book", extra=self.extra_log_details)

        position_book_response = await self.position_book(total_attempts=1)

        self.logger.info(f"Position Book Response - {position_book_response}", extra=self.extra_log_details)

        if position_book_response["status"] == False:
            return position_book_response

        broker_data = position_book_response.get("message", [])

        if not isinstance(broker_data, list) or not broker_data:
            return {
                "status": False,
                "message": broker_data
            }
        broker_data_list = broker_data

        common_format_list = []

        for row in broker_data_list:

            if row.get("stat") != "Ok":
                self.logger.error(f"Invalid position row - {row}", extra=self.extra_log_details)
                continue

            try:
                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    exchange=str(row["exch"]),
                    exchange_token=str(row["token"])
                )

            except Exception as e:
                self.logger.error(f'{row["exch"]} - {row["token"]} Not Found', extra=self.extra_log_details)
                continue

            _product_type = str(row.get("prd")).upper()
            product_type = self.get_product_type(_product_type)

            buy_quantity = int(row["cfbuyqty"]) + int(row["daybuyqty"])
            buy_price = float(row["netavgprc"])
            buy_value = float(row["cfbuyamt"]) + float(row["daybuyamt"])

            sell_quantity = int(row["cfsellqty"]) + int(row["daysellqty"])
            sell_price = float(row["cfsellavgprc"]) if float(row["cfsellqty"]) > 0 else float(row["daysellavgprc"])
            sell_value = float(row["cfsellamt"]) + float(row["daysellamt"])

            last_price = float(row.get("lp") or 0)

            common_format_list.append({
                "exchange": instrument_master_entry.exchange,
                "exchange_token": instrument_master_entry.exchange_token,
                "trading_symbol": instrument_master_entry.exchange_trading_symbol,
                "symbol": instrument_master_entry.symbol,
                "instrument_type": instrument_master_entry.instrument_type,
                "strike_price": instrument_master_entry.strike_price,
                "option_type": instrument_master_entry.option_type,
                "expiry_date": instrument_master_entry.expiry_date.strftime("%Y-%m-%d"),
                "product_type": product_type,
                "buy_quantity": str(buy_quantity),
                "buy_price": str(buy_price),
                "buy_value": str(buy_value),
                "sell_quantity": str(sell_quantity),
                "sell_price": str(sell_price),
                "sell_value": str(sell_value),
                "last_price": str(last_price),
            })

        return {
            "status": True,
            "data": common_format_list
        }

    async def common_format_holding_book(self):

        self.logger.info(f"Holdings Book", extra=self.extra_log_details)

        holding_book_response = await self.holding_book('C')

        self.logger.info(f"Holding Book Response", extra=self.extra_log_details)

        if holding_book_response["status"] is False:
            return holding_book_response

        broker_data = holding_book_response.get("message", [])

        if not isinstance(broker_data, list) or not broker_data:
            return {
                "status": False,
                "message": broker_data
            }

        broker_data_list = broker_data

        common_format_list = []

        for data in broker_data_list:

            if data.get("stat") != "Ok":
                self.logger.error(data.get("emsg"), extra=self.extra_log_details)

                continue

            exch_tsym_list = data.get("exch_tsym", [])

            nse_rows = []
            other_rows = []
            for row in exch_tsym_list:
                if isinstance(row, dict) and row.get("exch") == "NSE":
                    nse_rows.append(row)
                else:
                    other_rows.append(row)
            ordered_rows = nse_rows + other_rows

            instrument_master_entry = None

            for row in ordered_rows:
                exch = row.get("exch")
                isin = row.get("isin")

                if not exch or not isin:
                    self.logger.error("exch or isin missing in symbol row", extra=self.extra_log_details)
                    continue

                try:
                    instrument_master_entry = await sync_to_async(
                        InstrumentMasterModel.objects.get
                    )(
                        exchange=exch,
                        eq_isin=isin
                    )
                    break

                except Exception as e:
                    self.logger.error(f"{exch} | {isin} Not Found", extra=self.extra_log_details)
                    continue

            if instrument_master_entry is None:
                self.logger.error("No matching instrument found for holding", extra=self.extra_log_details)
                continue

            _product_type = str(data.get("prd")).upper()
            product_type = self.get_product_type(_product_type)

            total_quantity = int(data.get("holdqty"))

            t1_quantity = int(data.get("btstqty"))

            collateral_quantity = int(float(data.get("colqty") or 0))

            buy_price = float(data.get("upldprc") or 0)

            last_price = float(data.get("c") or 0)

            haircut = int(round(float(data.get("hair_cut") or 0) * 100))

            common_format_list.append({
                "exchange": instrument_master_entry.exchange,
                "exchange_token": instrument_master_entry.exchange_token,
                "trading_symbol": instrument_master_entry.exchange_trading_symbol,
                "isin": instrument_master_entry.eq_isin,
                "product_type": product_type,
                "total_quantity": str(total_quantity),
                "t1_quantity": str(t1_quantity),
                "collateral_quantity": str(collateral_quantity),
                "buy_price": str(buy_price),
                "last_price": str(last_price),
                "haircut": str(haircut),
            })

        return {
            "status": True,
            "data": common_format_list
        }

    async def common_format_margin_statement(self):

        self.logger.info(f"Margin Statement", extra=self.extra_log_details)

        margin_statement_response = await self.margin_statement(total_attempts=1)

        self.logger.info(f"Margin Statement Response", extra=self.extra_log_details)

        if not margin_statement_response["status"]:
            return margin_statement_response

        broker_data = margin_statement_response.get("message", {})

        if broker_data.get("stat") != "Ok":
            return {
                "status": False,
                "message": broker_data.get("emsg")
            }

        collateral_value = float(broker_data.get("collateral", 0))
        notional_cash = 0

        margin_used = float(broker_data.get("marginused", 0))
        available_margin = float(broker_data.get("cash", 0))
        total_margin = available_margin + margin_used
        cash_margin = float(broker_data.get("cash", 0))

        common_format = {
            'cash_margin': str(cash_margin),
            'collateral_value': str(collateral_value),
            'notional_cash': str(notional_cash),
            'margin_used': str(margin_used),
            'available_margin': str(available_margin),
            'total_margin': str(total_margin)
        }

        return {
            'status': True,
            'data': common_format
        }

    def get_order_type(self, _order_type):
        if _order_type == self.ORDER_TYPE_MARKET:
            return "MARKET"
        elif _order_type == self.ORDER_TYPE_SL_MARKET:
            return "STOPLOSS_MARKET"
        elif _order_type == self.ORDER_TYPE_SL_LIMIT:
            return "STOPLOSS_LIMIT"
        else:
            return "LIMIT"

    def get_order_status(self, _order_status):
        if 'COMPLETE' in _order_status:
            return 'COMPLETED'
        elif 'REJECT' in _order_status:
            return 'REJECTED'
        elif 'CANCEL' in _order_status:
            return 'CANCELLED'
        else:
            return 'OPEN'

    def get_product_type(self, _product_type):
        if _product_type == self.PRODUCT_TYPE_CNC:
            return "DELIVERY"
        elif _product_type == self.PRODUCT_TYPE_NRML:
            return "DELIVERY"
        elif _product_type == self.PRODUCT_TYPE_MIS:
            return "INTRADAY"
        elif _product_type == self.PRODUCT_TYPE_MTF:
            return "MARGIN"
        else:
            return "DELIVERY"



