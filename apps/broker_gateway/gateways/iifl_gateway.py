import aiohttp
from asgiref.sync import sync_to_async
import asyncio
import base64
from datetime import datetime
import functools
import hashlib
import json
import logging
import os
import pandas as pd
import pyotp
import struct

from Crypto.Cipher import AES, PKCS1_v1_5
from Crypto.PublicKey import RSA
from Crypto.Util.Padding import pad

from apps.broker_gateway.models import InstrumentMasterModel
from apps.users.models import ClientProfile


def retry(total_attempts=5, delay=2):
    def decorator(func):

        @functools.wraps(func)
        async def wrapper(self, *args, **kwargs):

            attempt = 0
            response = None

            attempts_limit = kwargs.pop("total_attempts", total_attempts)

            while attempt < attempts_limit:

                attempt += 1

                self.logger.info(f"{func.__name__} Attempt- {attempt}", extra=self.extra_log_details)

                response = await func(self, *args, **kwargs)

                if response["status"]:
                    return response

                if attempt >= attempts_limit:
                    return response
                
                await asyncio.sleep(delay)

            return response

        return wrapper

    return decorator


class IIFLGateway:
    base_url = "https://api.iiflcapital.com/v1"

    # CLIENT_PUBLIC_KEY_B64
    CLIENT_PUBLIC_KEY_B64 = "MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEA0Is8Ta2fkcniiRtGxLBMM4Oy0M..."

    # EXCHANGE
    EXCHANGE_NSEEQ = "NSEEQ"
    EXCHANGE_BSEEQ = "BSEEQ"
    EXCHANGE_NSEFO = "NSEFO"

    # TRANSACTION TYPE
    TRANSACTION_TYPE_BUY = "BUY"
    TRANSACTION_TYPE_SELL = "SELL"

    # ORDER TYPE
    ORDER_TYPE_LIMIT = "LIMIT"
    ORDER_TYPE_STOPLOSS_LIMIT = "SL"
    ORDER_TYPE_STOPLOSS_MARKET = "SLM"
    ORDER_TYPE_MARKET = "MARKET"

    # PRODUCT TYPE
    PRODUCT_TYPE_DELIVERY = "DELIVERY"
    PRODUCT_TYPE_INTRADAY = "INTRADAY"
    PRODUCT_TYPE_BNPL = "BNPL"  # MTF
    PRODUCT_TYPE_NORMAL = "NORMAL"

    # ORDER COMPLEXITY
    ORDER_COMPLEXITY_REGULAR = "REGULAR"
    ORDER_COMPLEXITY_AMO = "AMO"

    # VALIDITY
    VALIDITY_DAY = "DAY"
    VALIDITY_IOC = "IOC"

    # RATE LIMIT
    RATE_LIMIT = 10

    def __init__(self, client: ClientProfile, log_type="CommonFetchDataService", instrument_master=None):

        self.client = client
        self.broker_details_extra_fields = self.client.broker_details_extra_fields
        self.instrument_master = instrument_master

        # self.proxy_ip = self.broker_details_extra_fields["proxy_ip"]
        self.proxy_ip = self.broker_details_extra_fields.get("proxy_ip", "")
        self.proxy_username = self.broker_details_extra_fields.get("proxy_username", "")
        self.proxy_password = self.broker_details_extra_fields.get("proxy_password", "")
        self.proxy_port = self.broker_details_extra_fields.get("proxy_port", "3128")

        self.proxy_ip = f'http://{self.proxy_username}:{self.proxy_password}@{self.proxy_ip}:{self.proxy_port}'

        # if not check_ip_v4_address(self.proxy_ip):
        #     self.proxy_ip = ''
        #
        # else:
        #     self.proxy_ip = f'http://{self.proxy_ip}:3128'

        self.headers = {
            "Content-Type": "application/json",
            "Authorization": ""
        }

        if log_type != "AuthenticationService":
            access_token = self.broker_details_extra_fields.get("access_token")
            self.headers["Authorization"] = f"Bearer {access_token}"

        self.extra_log_details = {
            "helper_name": self.__class__.__name__,
            "broker_client_code": self.client.broker_client_code
        }

        self.logger = logging.getLogger(log_type)

        self.logger.info(f"headers - {self.headers}", extra=self.extra_log_details)

    def _encrypt(self, payload, server_pub_b64):
        plain = json.dumps(payload, separators=(",", ":")).encode()

        aes_key = os.urandom(32)
        iv = os.urandom(16)
        encrypted_data = AES.new(aes_key, AES.MODE_CBC, iv).encrypt(pad(plain, 16))

        server_pub = RSA.import_key(base64.b64decode(server_pub_b64))
        encrypted_aes_key = PKCS1_v1_5.new(server_pub).encrypt(aes_key)

        client_pub_bytes = self.CLIENT_PUBLIC_KEY_B64.encode()
        final_bytes = (
                struct.pack(">I", len(client_pub_bytes)) + client_pub_bytes +
                struct.pack(">I", len(iv)) + iv +
                struct.pack(">I", len(encrypted_aes_key)) + encrypted_aes_key +
                encrypted_data
        )
        return base64.b64encode(final_bytes).decode()

    async def _send_request(self, method, endpoint, params={}):

        url = f"{self.base_url}{endpoint}"

        self.logger.info(f"{method} {url}", extra=self.extra_log_details)
        self.logger.info(f"{params}", extra=self.extra_log_details)

        try:

            async with aiohttp.request(
                    method=method,
                    headers=self.headers,
                    url=url,
                    data=json.dumps(params) if method != "GET" else None,
                    proxy=self.proxy_ip,
            ) as response:
                response_text = await response.text()

                self.logger.info(f"Response {response_text} | {response.status}", extra=self.extra_log_details)

                if response.status == 200:
                    return {
                        "status": True,
                        "message": await response.json(),
                    }

                elif response.status == 401:
                    return {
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

            self.logger.exception(f"Request Exception: method-{method}, url-{url}, params-{params}, error-{e}")

            return {
                "status": False,
                "message": f"Request Exception: method - {method}, url - {url}, params - {params}. error - {e}",
            }

    async def authenticate(self):

        # For getting server public key

        enckey_response = await self._send_request(
            method="POST",
            endpoint="/get/enckey",
            params={"ceData": self.CLIENT_PUBLIC_KEY_B64}
        )

        if not enckey_response["status"]:
            return enckey_response

        server_pub = enckey_response["message"].get("cPubKey")

        if not server_pub:
            return {
                "status": False,
                "message": enckey_response["message"]
            }

        # To validate password

        encrypted = self._encrypt(
            {"clientId": self.client.broker_client_code, "password": self.broker_details_extra_fields["trading_password"]},
            server_pub
        )

        validate_password_res = await self._send_request(
            method="POST",
            endpoint="/validatepassword",
            params={"cEncData": encrypted}
        )

        if not validate_password_res["status"]:
            return validate_password_res

        bearer = validate_password_res["message"].get("result", {}).get("token")
        if not bearer:
            return {
                "status": False,
                "message": validate_password_res["message"]
            }

        # To validate Totp

        self.headers["Authorization"] = f"Bearer {bearer}"

        validate_totp_response = await self._send_request(
            method="POST",
            endpoint="/validatetotp",
            params={
                "clientId": self.client.broker_client_code,
                "totp": pyotp.TOTP(self.broker_details_extra_fields["totp_key"]).now(),
                "appKey": self.broker_details_extra_fields["api_key"],
            }
        )
        if not validate_totp_response["status"]:
            return validate_totp_response

        auth_code = validate_totp_response["message"].get("result", {}).get("authCode")
        if not auth_code:
            return {"status": False, "message": validate_totp_response["message"]}

        # Final session token(This will use for further data/order calls.)

        checksum = hashlib.sha256(f"{self.client.broker_client_code}{auth_code}{self.broker_details_extra_fields["api_secret"]}".encode()).hexdigest()

        session_response = await self._send_request(
            method="POST",
            endpoint="/getusersession",
            params={
                "clientId": self.client.broker_client_code,
                "authCode": auth_code,
                "checkSum": checksum,
            },
        )
        if not session_response["status"]:
            return session_response

        data = session_response["message"]
        access_token = data.get("userSession") or data.get("result", {}).get("userSession")

        if not access_token:
            return {"status": False, "message": session_response["message"]}

        # Token saved into DB.

        broker_details_extra_fields = self.client.broker_details_extra_fields
        broker_details_extra_fields["access_token"] = access_token
        self.client.broker_details_extra_fields = broker_details_extra_fields
        await self.client.asave()

        return {
            "status" : True,
            "message" : "TOKEN GENERATED"
        }

    @retry(total_attempts=30)
    async def order_book(self, total_attempts=None):
        return await self._send_request("GET", "/orders")

    @retry(total_attempts=15)
    async def trade_book(self, total_attempts=None):
        return await self._send_request("GET", "/trades")

    @retry(total_attempts=15)
    async def position_book(self, total_attempts=None):
        return await self._send_request("GET", "/positions")

    @retry(total_attempts=15)
    async def holding_book(self, total_attempts=None):
        return await self._send_request("GET", "/holdings")

    @retry(total_attempts=15)
    async def margin_statement(self, total_attempts=None):
        return await self._send_request("GET", "/limits")

    async def place_order(self, pre_processing_response):

        if pre_processing_response["status"] is True:

            params = pre_processing_response["params"]

            response = await self._send_request("POST", "/orders", [params])

            return response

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
            instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                exchange_token=symbol_token,
                exchange=exchange

            )

        except Exception as e:
            self.logger.exception(f"Instrument not found | {symbol_token} | {exchange}", extra=self.extra_log_details)
            return {
                "status": False,
                "message": f"Instrument Not Found| {symbol_token} | {exchange}"
            }

        if order["transaction_type"].upper() in ["B", "BUY"]:
            transaction_type = self.TRANSACTION_TYPE_BUY

        elif order["transaction_type"].upper() in ["S", "SELL"]:
            transaction_type = self.TRANSACTION_TYPE_SELL

        else:
            self.logger.error(f"transaction_type {order['transaction_type']} not in [B, BUY, S, SELL]",
                              extra=self.extra_log_details)
            return {
                "status": False,
                "message": f"transaction type wrong {order['transaction_type'].upper()}, Required: [B, BUY, S, SELL]"
            }

        if order["order_type"].upper() == "LIMIT":
            order_type = self.ORDER_TYPE_LIMIT
        elif order["order_type"].upper() == "MARKET":
            order_type = self.ORDER_TYPE_MARKET
        elif order["order_type"].upper() == "STOPLOSS_LIMIT":
            order_type = self.ORDER_TYPE_STOPLOSS_LIMIT
        elif order["order_type"].upper() == "STOPLOSS_MARKET":
            order_type = self.ORDER_TYPE_STOPLOSS_MARKET
        else:
            self.logger.error(
                f"order_type{order['order_type']} not in ['LIMIT', 'MARKET', 'STOPLOSS_LIMIT', 'STOPLOSS_MARKET']",
                extra=self.extra_log_details)
            return {
                "status": False,
                "message": f"order_type not in correct format: {order['order_type'].upper()},  Required : [LIMIT, MARKET, STOPLOSS_LIMIT, STOPLOSS_MARKET]"
            }

        try:
            quantity = int(float(order["order_quantity"]))
        except Exception as e:
            self.logger.exception(f"order_quantity ({order['order_quantity']})not Integer",
                                  extra=self.extra_log_details)
            return {
                "status": False,
                "message": f"order_quantity_wrong({order['order_quantity']}) Required:0"
            }

        if order["product_type"].upper() == "DELIVERY" and order["exchange"].upper() in ["NSE", "BSE"]:
            product_type = self.PRODUCT_TYPE_DELIVERY

        elif order["product_type"].upper() == "MARGIN" and order["exchange"].upper() in ["NSE", "BSE"]:
            product_type = self.PRODUCT_TYPE_BNPL

        elif order["product_type"].upper() == "DELIVERY" and order["exchange"].upper() == "NFO":
            product_type = self.PRODUCT_TYPE_NORMAL

        elif order['product_type'].upper() == 'INTRADAY':
            product_type = self.PRODUCT_TYPE_INTRADAY

        else:
            self.logger.error(
                f"product_type ({order['product_type'].upper()}) not in [DELIVERY, MARGIN, INTRADAY] OR exchange ({order['exchange'].upper()}) not in [NSE, BSE, NFO]",
                extra=self.extra_log_details)

            return {
                'status': False,
                'message': f'product_type and exchange not in correct format: ({order["product_type"]}, {order["exchange"]}), Required : [(DELIVERY, MARGIN, INTRADAY), (NSE, BSE, NFO)]'
            }

        try:
            price = float(order['order_price'])

        except Exception as e:

            self.logger.exception(f"order_price ({order['order_price']}) not Float", extra=self.extra_log_details)

            return {
                'status': False,
                'message': f'order_price not in correct format: {order["order_price"]}, Required : 0'
            }

        try:
            triggerprice = float(order['trigger_price'])

        except Exception as e:

            self.logger.exception(f"trigger_price ({order['trigger_price']}) not Float", extra=self.extra_log_details)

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

        if order["exchange"].upper() == "NSE":
            iifl_exchange = self.EXCHANGE_NSEEQ
        elif order["exchange"].upper() == "BSE":
            iifl_exchange = self.EXCHANGE_BSEEQ
        elif order["exchange"].upper() == "NFO":
            iifl_exchange = self.EXCHANGE_NSEFO
        else:
            self.logger.error(f"exchange {order['exchange']} not in [NSE, BSE, NFO]", extra=self.extra_log_details)
            return {"status": False, "message": f"exchange wrong: {order['exchange']}, Required: [NSE, BSE, NFO]"}

        if order.get("is_amo"):
            ordercomplexity = self.ORDER_COMPLEXITY_AMO

        else:
            ordercomplexity = self.ORDER_COMPLEXITY_REGULAR

        return {
            "status": True,
            "params": {
                "instrumentId": str(symbol_token),
                "exchange": iifl_exchange,
                "transactionType": transaction_type,
                "quantity": quantity,
                "orderComplexity": ordercomplexity,
                "product": product_type,
                "orderType": order_type,
                "validity": duration,
                "price": price,
                "slTriggerPrice": str(triggerprice),
                "disclosedQuantity": str(disclosedquantity),
            }
        }

    async def order_placement_request(self, order_list):

        request_list = []
        response_list = []

        for order in order_list:
            response = await self.place_order_pre_processing(order)
            request_list.append(self.place_order(response))

        for i in range(0, len(request_list), self.RATE_LIMIT):
            response_list += await asyncio.gather(*request_list[i: i + self.RATE_LIMIT])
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

                            order_book_data = order_book_response["message"]

                            if order_book_data.get("message", "").upper() == "SUCCESS" and isinstance(order_book_data.get("result"), list):
                                order_book_df = pd.DataFrame(order_book_data["result"])
                            else:
                                order_book_df = None
                        else:
                            order_book_df = None

                    broker_response = response["message"]
                    result_list = broker_response.get("result", [])
                    data = result_list[0] if isinstance(result_list, list) and result_list else {}

                    if isinstance(data, dict) and data.get("status", "").upper() == "SUCCESS":

                        broker_order_id = data["brokerOrderId"]

                        if type(order_book_df) == type(None):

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

                            order_book_row = order_book_df[order_book_df["brokerOrderId"].astype(str) == str(broker_order_id)].iloc[0]

                            order_price = order_book_row["price"]
                            trigger_price = order_book_row["slTriggerPrice"]

                            order_quantity = order_book_row["quantity"]
                            disclosed_quantity = order_book_row["disclosedQuantity"]

                            average_traded_price = order_book_row["averageTradedPrice"]
                            traded_quantity = order_book_row["filledQuantity"]

                            order_timestamp = datetime.strptime(f"{order_book_row['brokerUpdateTime']}+0530",'%d-%b-%Y %H:%M:%S%z')

                            _order_status = order_book_row["orderStatus"].upper()
                            order_status = self.get_order_status(_order_status)

                            remarks = order_book_row["rejectionReason"]

                        final_response_list.append({
                            "status": True,
                            "details": {
                                "broker_order_id": broker_order_id,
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
                            "message": broker_response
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

            broker_order_id = pre_processing_response["broker_order_id"]

            params = pre_processing_response["params"]

            return await self._send_request("PUT", f"/orders/{broker_order_id}", params)

        else:
            return pre_processing_response

    async def modify_order_pre_processing(self, order):

        self.logger.info(f"Modify {order}", extra=self.extra_log_details)

        if 'status' in order and order['status'].upper() == 'Order Not Modified'.upper():
            self.logger.exception(f"{order}", extra=self.extra_log_details)
            return {
                'status': False,
                'message': order['message']
            }

        if order["order_type"].upper() == "LIMIT":
            ordertype = self.ORDER_TYPE_LIMIT
        elif order["order_type"].upper() == "MARKET":
            ordertype = self.ORDER_TYPE_MARKET
        elif order["order_type"].upper() == "STOPLOSS_LIMIT":
            ordertype = self.ORDER_TYPE_STOPLOSS_LIMIT
        elif order["order_type"].upper() == "STOPLOSS_MARKET":
            ordertype = self.ORDER_TYPE_STOPLOSS_MARKET
        else:
            self.logger.error(
                f"order_type {order['order_type']} not in [LIMIT, MARKET, STOPLOSS_LIMIT, STOPLOSS_MARKET]",
                extra=self.extra_log_details)
            return {'status': False,
                    'message': f"order_type not in correct format: {order['order_type'].upper()}, Required : [LIMIT, MARKET, STOPLOSS_LIMIT, STOPLOSS_MARKET]"}

        # quantity
        try:
            quantity = int(float(order['order_quantity']))
        except Exception as e:
            self.logger.exception(f"order_quantity ({order['order_quantity']}) not Integer",
                                  extra=self.extra_log_details)
            return {'status': False,
                    'message': f'order_quantity not in correct format -> Passing : {order["order_quantity"]}, Required : 0'}

        # price
        try:
            price = float(order['order_price'])
        except Exception as e:
            self.logger.exception(f"order_price ({order['order_price']}) not Float", extra=self.extra_log_details)
            return {'status': False,
                    'message': f'order_price not in correct format: {order["order_price"]}, Required : 0'}

        # trigger price
        try:
            triggerprice = float(order['trigger_price'])
        except Exception as e:
            self.logger.exception(f"trigger_price ({order['trigger_price']}) not Float", extra=self.extra_log_details)
            return {'status': False,
                    'message': f'trigger_price not in correct format -> Passing : {order["trigger_price"]}, Required : 0'}

        # disclosed quantity
        try:
            disclosedquantity = int(float(order['disclosed_quantity']))
        except Exception as e:
            self.logger.exception(f"disclosed_quantity ({order['disclosed_quantity']}) not Integer",
                                  extra=self.extra_log_details)
            return {'status': False,
                    'message': f'disclosed_quantity not in correct format: {order["disclosed_quantity"]}, Required : 0'}

        # validity
        if order['validity'].upper() == 'DAY':
            duration = self.VALIDITY_DAY
        elif order['validity'].upper() == 'IOC':
            duration = self.VALIDITY_IOC
        else:
            self.logger.error(f"validity ({order['validity'].upper()}) not in [DAY, IOC]", extra=self.extra_log_details)
            return {'status': False,
                    'message': f'validity not in correct format: {order["validity"]}, Required : [DAY, IOC]'}

        return {
            'status': True,
            'broker_order_id': order["broker_order_id"],
            'params': {
                'quantity': quantity,
                'orderType': ordertype,
                'validity': duration,
                'price': price,
                'slTriggerPrice': str(triggerprice),
                'disclosedQuantity': str(disclosedquantity),
            }
        }

    async def order_modification_request(self, modify_list):

        request_list = []
        response_list = []

        for order in modify_list:

            response = await self.modify_order_pre_processing(order)
            request_list.append(self.modify_order(response))

        for i in range(0, len(request_list), self.RATE_LIMIT):
            response_list += await asyncio.gather(*request_list[i: i + self.RATE_LIMIT])
            await asyncio.sleep(1)

        await asyncio.sleep(2)

        order_book_attempt = False
        order_book_df = None
        final_response_list = []

        for order, response in zip(modify_list, response_list):

            self.logger.info(f"Modification Input Parameters - {order}", extra=self.extra_log_details)
            self.logger.info(f"Modification Output Response - {response}", extra=self.extra_log_details)

            try:

                if response['status'] == False:
                    final_response_list.append(response)

                else:
                    if order_book_attempt == False:
                        order_book_attempt = True
                        order_book_response = await self.order_book()

                        if order_book_response["status"] == True:
                            ob_message = order_book_response["message"]
                            if ob_message.get("message", "").upper() == "SUCCESS" and isinstance(
                                    ob_message.get("result"), list):
                                order_book_df = pd.DataFrame(ob_message["result"])
                            else:
                                order_book_df = None
                        else:
                            order_book_df = None

                    broker_response = response["message"]
                    result = broker_response.get("result", {})

                    if isinstance(result, dict) and result.get("status", "").upper() == "SUCCESS":

                        if type(order_book_df) == type(None):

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

                            order_book_row = order_book_df[
                                order_book_df["brokerOrderId"].astype(str) == str(order["broker_order_id"])].iloc[0]

                            order_price = order_book_row["price"]
                            trigger_price = order_book_row["slTriggerPrice"]
                            order_quantity = order_book_row["quantity"]
                            disclosed_quantity = order_book_row["disclosedQuantity"]
                            average_traded_price = order_book_row["averageTradedPrice"]
                            traded_quantity = order_book_row["filledQuantity"]
                            order_timestamp = datetime.strptime(f"{order_book_row['brokerUpdateTime']}+0530",
                                                                '%d-%b-%Y %H:%M:%S%z')
                            remarks = order_book_row["rejectionReason"]

                            _product_type = order_book_row["product"].upper()
                            product_type = self.get_product_type(_product_type)

                            _order_status = order_book_row["orderStatus"].upper()
                            order_status = self.get_order_status(_order_status)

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
                                "product_type": product_type,
                                "order_timestamp": order_timestamp,
                                "order_status": order_status,
                                "remarks": remarks
                            }
                        })

                    else:
                        final_response_list.append({"status": False, "message": broker_response})

            except Exception as e:
                self.logger.exception("Exception in Post Order Modification Processing", extra=self.extra_log_details)
                final_response_list.append({
                    'status': False,
                    'message': {'input_parameters': order, 'response': response, 'error': str(e)}
                })

        return {
            "client_username": self.client.user.username,
            "response_list": final_response_list
        }

    async def cancel_order(self, pre_processing_response):

        if pre_processing_response["status"] == True:

            broker_order_id = pre_processing_response["broker_order_id"]

            return await self._send_request("DELETE", f"/orders/{broker_order_id}")

        else:
            return pre_processing_response

    async def cancel_order_pre_processing(self, order):

        self.logger.info(f"Cancel {order}", extra=self.extra_log_details)

        if 'status' in order and order['status'].upper() == 'Order Not Cancelled'.upper():
            self.logger.exception(f"{order}", extra=self.extra_log_details)
            return {'status': False, 'message': order['message']}

        return {
            'status': True,
            'broker_order_id': order["broker_order_id"],
        }

    async def order_cancellation_request(self, cancel_list):

        request_list = []
        response_list = []

        for order in cancel_list:

            response = await self.cancel_order_pre_processing(order)
            request_list.append(self.cancel_order(response))

        for i in range(0, len(request_list), self.RATE_LIMIT):
            response_list += await asyncio.gather(*request_list[i: i + self.RATE_LIMIT])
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
                    result = broker_response.get("result", {})

                    if isinstance(result, dict) and result.get("status", "").upper() == "SUCCESS":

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
                    'message': {'input_parameters': order, 'response': response, 'error': str(e)}
                })

        return {
            "client_username": self.client.user.username,
            "response_list": final_response_list
        }

    async def common_format_order_book(self):
        self.logger.info(f"Order Book", extra=self.extra_log_details)

        order_book_response = await self.order_book(total_attempts=1)

        self.logger.info(f"Order Book Response - {order_book_response}", extra=self.extra_log_details)

        if order_book_response["status"] is False:
            return order_book_response

        else:
            order_book_data = order_book_response["message"]

        if not (order_book_data.get("status").upper() == "OK" and isinstance(order_book_data.get("result"), list)):
            return {
                "status": False,
                "message": order_book_response["message"]
            }

        order_book_list = order_book_data.get("result", [])

        common_format_list = []

        for row in order_book_list:

            exchange = row.get("exchange")

            if exchange == self.EXCHANGE_NSEEQ:
                common_exchange = "NSE"

            elif exchange == self.EXCHANGE_BSEEQ:
                common_exchange = "BSE"

            elif exchange == self.EXCHANGE_NSEFO:
                common_exchange = "NFO"

            else:
                self.logger.error(
                    f"Exchange {exchange} not in [NSE, BSE, NFO]", extra=self.extra_log_details)
                return {
                    "status": False,
                    "message": f"Exchange Not Tradeable: {exchange}, Required : [NSEEQ, BSEEQ, NSEFO]"
                }

            try:
                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    exchange=common_exchange,
                    exchange_token=str(row.get("instrumentId"))
                )

            except Exception as e:
                self.logger.error(f"{row.get('exchange')} and {row.get('instrumentId')} Not Found", extra=self.extra_log_details)
                continue

            _order_status = row.get("orderStatus", "").upper()
            order_status = self.get_order_status(_order_status)

            _product_type = row.get("product", "").upper()
            product_type = self.get_product_type(_product_type)

            _order_type = row.get("orderType", "").upper()
            order_type = self.get_order_type(_order_type)

            # timestamp parse

            order_timestamp = datetime.strptime(f"{row['brokerUpdateTime']}+05:30", "%d-%b-%Y %H:%M:%S%z")

            if row['exchangeTimestamp'] in [None, '']:
                exchange_timestamp = order_timestamp
            else:
                exchange_timestamp = datetime.strptime(f"{row['exchangeTimestamp']}+05:30", "%d-%b-%Y %H:%M:%S%z")

            amo = row.get("orderComplexity", "").upper() == "AMO"

            common_format_list.append({
                "order_id": row.get("brokerOrderId"),
                "exchange_order_id": row.get("exchangeOrderId"),
                "status": order_status,
                "remarks": row.get("rejectionReason"),
                "order_timestamp": order_timestamp.strftime('%Y-%m-%dT%H:%M:%S%z'),
                "exchange_timestamp": exchange_timestamp.strftime('%Y-%m-%dT%H:%M:%S%z'),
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
                "transaction_type": row.get("transactionType"),
                "validity": row.get("validity").upper(),
                "product_type": product_type,
                "quantity": str(row.get("quantity", 0)),
                "disclosed_quantity": str(row.get("disclosedQuantity", 0)),
                "order_price": str(row.get("price", 0)),
                "trigger_price": str(row.get("slTriggerPrice", 0)),
                "average_traded_price": str(row.get("averageTradedPrice", 0)),
                "traded_quantity": str(row.get("filledQuantity", 0)),
            })

        return {
            "status": True,
            "data": common_format_list
        }

    async def common_format_trade_book(self):

        self.logger.info(f"Trade Book", extra=self.extra_log_details)

        trade_book_response = await self.trade_book(total_attempts=1)

        self.logger.info(f"Trade Book Response - {trade_book_response}", extra=self.extra_log_details)

        if trade_book_response["status"] is False:
            return trade_book_response

        else:
            trade_book_data = trade_book_response["message"]

        if not (trade_book_data.get("status").upper() == "OK" and isinstance(trade_book_data.get("result"), list)):
            return {
                "status": False,
                "message": trade_book_response["message"]
            }

        trade_book_list = trade_book_data.get("result", [])

        common_format_list = []

        for row in trade_book_list:

            exchange = row.get("exchange")

            if exchange == self.EXCHANGE_NSEEQ:
                common_exchange = "NSE"

            elif exchange == self.EXCHANGE_BSEEQ:
                common_exchange = "BSE"

            elif exchange == self.EXCHANGE_NSEFO:
                common_exchange = "NFO"

            else:
                self.logger.error(
                    f"Exchange {exchange} not in [NSE, BSE, NFO]", extra=self.extra_log_details)
                return {
                    "status": False,
                    "message": f"Exchange Not Tradeable: {exchange}, Required : [NSEEQ, BSEEQ, NSEFO]"
                }

            try:
                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    exchange=common_exchange,
                    exchange_token=str(row.get("instrumentId"))
                )
            except Exception as e:
                self.logger.error(f"{row.get('exchange')} and {row.get('instrumentId')} Not Found",extra=self.extra_log_details)
                continue

            _product_type = row.get("product").upper()
            product_type = self.get_product_type(_product_type)

            completed_timestamp = datetime.strptime(f"{row['fillTimestamp']}+05:30", "%d-%b-%Y %H:%M:%S%z")

            common_format_list.append({
                "order_id": row.get("brokerOrderId"),
                "exchange_order_id": row.get("exchangeOrderId"),
                "trade_id": row.get("exchangeTradeId"),
                "completed_timestamp": completed_timestamp.strftime('%Y-%m-%dT%H:%M:%S%z'),
                "exchange_timestamp": completed_timestamp.strftime('%Y-%m-%dT%H:%M:%S%z'),
                "exchange": instrument_master_entry.exchange,
                "exchange_token": instrument_master_entry.exchange_token,
                "trading_symbol": instrument_master_entry.exchange_trading_symbol,
                "symbol": instrument_master_entry.symbol,
                "instrument_type": instrument_master_entry.instrument_type,
                "strike_price": instrument_master_entry.strike_price,
                "option_type": instrument_master_entry.option_type,
                "expiry_date": instrument_master_entry.expiry_date.strftime("%Y-%m-%d"),
                "transaction_type": row.get("transactionType", "").upper(),
                "product_type": product_type,
                "traded_price": str(row.get("tradedPrice", 0)),
                "traded_quantity": str(row.get("filledQuantity", 0)),
            })

        return {
            "status": True,
            "data": common_format_list
        }

    async def common_format_position_book(self):

        self.logger.info(f"Position Book", extra=self.extra_log_details)

        position_book_response = await self.position_book(total_attempts=1)

        self.logger.info(f"Position Book Response - {position_book_response}", extra=self.extra_log_details)

        if position_book_response["status"] is False:
            return position_book_response

        else:
            position_book_data = position_book_response["message"]

        if not (position_book_data.get("status").upper() == "OK" and isinstance(position_book_data.get("result"), list)):
            return {
                "status": False,
                "message": position_book_response["message"]
            }

        position_book_list = position_book_data.get("result", [])

        common_format_list = []

        for row in position_book_list:

            exchange = row.get("exchange")

            if exchange == self.EXCHANGE_NSEEQ:
                common_exchange = "NSE"

            elif exchange == self.EXCHANGE_BSEEQ:
                common_exchange = "BSE"

            elif exchange == self.EXCHANGE_NSEFO:
                common_exchange = "NFO"

            else:
                self.logger.error(
                    f"Exchange {exchange} not in [NSE, BSE, NFO]", extra=self.extra_log_details)
                return {
                    "status": False,
                    "message": f"Exchange Not Tradeable: {exchange}, Required : [NSEEQ, BSEEQ, NSEFO]"
                }

            try:
                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    exchange=common_exchange,
                    exchange_token=str(row.get("instrumentId"))
                )

            except Exception as e:
                self.logger.error(f"Exchange - {exchange} and exchange_token - {row.get('instrumentId')} Not Found",
                                  extra=self.extra_log_details)
                continue

            _product_type = row.get("product").upper()
            product_type = self.get_product_type(_product_type)

            buy_quantity = int(row.get("buyQuantity") or 0)
            sell_quantity = int(row.get("sellQuantity") or 0)

            buy_price = float(row.get("buyPrice") or 0)
            sell_price = float(row.get("sellPrice") or 0)

            buy_value = float(row.get("dayBuyValue") or 0)
            sell_value = float(row.get("daySellValue") or 0)

            ltp = float(row.get("previousDayClose") or 0)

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
                "last_price": str(ltp)
            })

        return {
            "status": True,
            "data": common_format_list
        }

    async def common_format_holding_book(self):

        self.logger.info(f"Holding Book", extra=self.extra_log_details)

        holding_book_response = await self.holding_book(total_attempts=1)

        self.logger.info(f"Holding Book Response - {holding_book_response}", extra=self.extra_log_details)

        if holding_book_response["status"] is False:
            return holding_book_response

        else:
            holding_book_data = holding_book_response["message"]

        if not (holding_book_data.get("status").upper() == "OK" and isinstance(holding_book_data.get("result"), list)):
            return {
                "status": False,
                "message": holding_book_response["message"]
            }

        holding_book_list = holding_book_data.get("result", [])

        common_format_list = []

        for row in holding_book_list:

            try:
                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    exchange="NSE",
                    eq_isin=row.get("isin")
                )

            except Exception as e:
                self.logger.error(f'NSE | {row.get("isin")} - {row.get("nseTradingSymbol")} Not Found',
                                  extra=self.extra_log_details)
                continue

            _product_type = row.get("product").upper()
            product_type = self.get_product_type(_product_type)

            total_quantity = int(row.get("totalQuantity") or 0)
            t1_quantity = int(row.get("t1Quantity") or 0)
            collateral_quantity = int(row.get("collateralQuantity") or 0)

            buy_price = float(row.get("averageTradedPrice") or 0)
            last_price = float(row.get("previousDayClose") or 0)

            haircut = 0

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
                "haircut": str(haircut)
            })

        return {
            'status': True,
            'data': common_format_list
        }

    async def common_format_margin_statement(self):

        self.logger.info(f"Margin Statement", extra=self.extra_log_details)

        margin_statement_response = await self.margin_statement(total_attempts=1)

        self.logger.info(f"Margin Statement Response - {margin_statement_response}", extra=self.extra_log_details)

        if margin_statement_response["status"] is False:
            return margin_statement_response

        else:
            margin_statement_data = margin_statement_response["message"]

        if not (margin_statement_data.get("status").upper() == "OK" and isinstance(margin_statement_data.get("result"), dict)):
            return {
                "status": False,
                "message": margin_statement_response["message"]
            }

        margin_statement_list = margin_statement_data.get("result", {})

        openingCashLimit = float(margin_statement_list["openingCashLimit"])
        intradayPayin = float(margin_statement_list["intradayPayin"])
        blockedForPayout = float(margin_statement_list["blockedForPayout"])

        cash_margin = openingCashLimit + intradayPayin - blockedForPayout

        margin_used = float(margin_statement_list["utilizedMargin"])
        available_margin = float(margin_statement_list["tradingLimit"])
        collateral_value = float(margin_statement_list['collateralMargin'])

        notional_cash = 0

        adhocMargin = float(margin_statement_list["adhocMargin"])
        total_margin = adhocMargin + collateral_value + cash_margin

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

    def get_order_status(self, _order_status):
        if "COMPLETE" in _order_status:
            return "COMPLETED"
        elif "CANCELLED" in _order_status:
            return "CANCELLED"
        elif "REJECTED" in _order_status:
            return "REJECTED"

        return "OPEN"

    def get_product_type(self, _product_type):
        if _product_type == "INTRADAY":
            return "INTRADAY"
        elif _product_type == "BNPL":
            return "MARGIN"
        elif _product_type == "NORMAL":
            return "DELIVERY"

        return "DELIVERY"

    def get_order_type(self, _order_type):
        if _order_type == "MARKET":
            return "MARKET"
        elif _order_type == "SL":
            return "STOPLOSS_LIMIT"
        elif _order_type == "SLM":
            return "STOPLOSS_MARKET"

        return "LIMIT"
