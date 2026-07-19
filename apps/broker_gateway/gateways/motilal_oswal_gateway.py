import asyncio
import functools
import hashlib
import json
import logging
from datetime import datetime

import aiohttp
import pandas as pd
import pyotp
from asgiref.sync import sync_to_async

from apps.users.models import ClientProfile
from apps.broker_gateway.models import InstrumentMasterModel


def retry(total_attempts=10, delay=2):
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

                if response["status"] == True:
                    return response

                if attempt >= attempts_limit:
                    return response

                await asyncio.sleep(delay)

            return response

        return wrapper

    return decorator


class MotilalOswalGateway:

    base_url = "https://openapi.motilaloswal.com"

    # PRODUCT_TYPE
    PRODUCT_TYPE_DELIVERY = "DELIVERY"
    PRODUCT_TYPE_NORMAL = "NORMAL"
    PRODUCT_TYPE_MTF = "MTF"
    PRODUCT_TYPE_VALUEPLUS = "VALUEPLUS"

    # EXCHANGE
    EXCHANGE_MAP = {
        "NSE": "NSE",
        "BSE": "BSE",
        "NSEFO": "NFO",
    }
    EXCHANGE_REVERSE_MAP = {"NFO": "NSEFO"}  # MotilalOswal uses NFO as NSEFO

    # TRANSACTION
    TRANSACTION_TYPE_BUY = "BUY"
    TRANSACTION_TYPE_SELL = "SELL"

    # ORDER TYPE
    ORDER_TYPE_MARKET = "MARKET"
    ORDER_TYPE_LIMIT = "LIMIT"
    ORDER_TYPE_STOPLOSS = "STOPLOSS"

    # VALIDITY
    VALIDITY_DAY = "DAY"
    VALIDITY_IOC = "IOC"

    # RATE LIMIT
    RATE_LIMIT = 10

    def __init__(self, client: ClientProfile, log_type="CommonFetchDataService", instrument_master=None):
        self.client = client
        self.broker_details_extra_fields = self.client.broker_details_extra_fields
        self.instrument_master = instrument_master
        self.auth_token = None
        self.access_token = None

        self.proxy_ip = self.broker_details_extra_fields.get("proxy_ip", "")
        self.proxy_username = self.broker_details_extra_fields.get("proxy_username", "")
        self.proxy_password = self.broker_details_extra_fields.get("proxy_password", "")
        self.proxy_port = self.broker_details_extra_fields.get("proxy_port", "3128")

        self.proxy_ip = f'http://{self.proxy_username}:{self.proxy_password}@{self.proxy_ip}:{self.proxy_port}'

        self.headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "MOSL/V.1.1.0",
            "SourceId": "WEB",
            "ApiKey": self.broker_details_extra_fields.get("api_key"),
            "apisecretkey": self.broker_details_extra_fields.get("api_secret"),
            "vendorinfo": self.client.broker_client_code,
            "ClientLocalIp": "1.2.3.4",
            "ClientPublicIp": "1.2.3.4",
            "MacAddress": "00:00:00:00:00:00",
            "osname": "Windows",
            "osversion": "10",
            "devicemodel": "AHV",
            "manufacturer": "DELL",
            "productname": "Investor",
            "productversion": "v.1.1.1",
            "browsername": "Chrome",
            "browserversion": "105.0",
        }

        if log_type == "AuthenticationService":
            pass

        elif log_type == "OrderPlacementService" or log_type == "CommonFetchDataService":

            self.headers["Authorization"] = self.broker_details_extra_fields.get("auth_token", "")
            self.headers["accesstoken"] = self.broker_details_extra_fields.get("access_token", "")

        self.extra_log_details = {'helper_name': self.__class__.__name__, 'broker_client_code': self.client.broker_client_code}
        self.logger = logging.getLogger(log_type)
        self.logger.info(f'headers - {self.headers}', extra=self.extra_log_details)

    async def _send_request(self, method, endpoint, params=None, headers=None):

        if params is None:
            params = {}

        req_headers = headers if headers is not None else self.headers

        self.logger.info(f"{method} {endpoint}", extra=self.extra_log_details)
        self.logger.info(f"Payload {params}", extra=self.extra_log_details)

        try:
            async with aiohttp.request(
                    method=method,
                    url=f"{self.base_url}{endpoint}",
                    data=json.dumps(params),
                    headers=req_headers,
                    proxy=self.proxy_ip

            ) as response:

                response_text = await response.text()

                self.logger.info(f"Response {response_text}", extra=self.extra_log_details)

                if response.status == 200:
                    return {
                        "status": True,
                        "message": await response.json(),
                    }

                elif response.status == 401:
                    return {
                        "status": False,
                        "message": "Unauthorized Access",
                    }

                else:
                    return {
                        "status": False,
                        "message": response_text,
                    }

        except Exception as e:

            self.logger.exception(
                f"Request Exception: method - {method}, endpoint - {endpoint}, params - {params}. error - {e}",
                extra=self.extra_log_details
            )

            return {
                "status": False,
                "message": f"Request Exception: method - {method}, endpoint - {endpoint}, params - {params}. error - {e}"
            }

    async def authenticate(self):

        password = self.broker_details_extra_fields["password"]
        api_key = self.broker_details_extra_fields["api_key"]
        client_id = self.broker_details_extra_fields["client_id"]

        hashed_password = hashlib.sha256((password + api_key).encode("utf-8")).hexdigest()

        totp_key = pyotp.TOTP(self.broker_details_extra_fields["totp_key"]).now()

        login_payload = {
            "userid": client_id,
            "password": hashed_password,
            "totp": totp_key,
            "2FA": self.broker_details_extra_fields["tfa"]
        }

        self.logger.info(f"Authentication Process", extra=self.extra_log_details)

        login_res = await self._send_request(method="POST", endpoint="/rest/login/v7/authdirectapi",
                                             params=login_payload)

        self.logger.info(f"Login Response {login_res}", extra=self.extra_log_details)

        if login_res["status"] == False:
            return login_res

        try:
            broker_res = login_res["message"]

            if broker_res.get("status") != "SUCCESS" or not broker_res.get("AuthToken"):
                errorcode = broker_res.get("errorcode", "")

                self.logger.error(f"Login Failed - {errorcode}", extra=self.extra_log_details)

                return {
                    "status": False,
                    "message": broker_res,
                }
            self.auth_token = broker_res.get("AuthToken")
            self.logger.info(f"Auth Token Recieved", extra=self.extra_log_details)
            self.headers["Authorization"] = self.auth_token

            access_res = await self._send_request(method="POST", endpoint="/rest/login/v1/getaccesstoken", params={})

            if access_res.get("status") == False:
                return access_res

            access_data = access_res["message"]

            if access_data.get("status") != "SUCCESS" or not access_data.get("accesstoken"):
                errorcode = access_data.get("errorcode", "")
                self.logger.error(f"Access Token Failed - {errorcode}", extra=self.extra_log_details)
                return {
                    "status": False,
                    "message": access_data
                }

            self.access_token = access_data.get("accesstoken")
            self.headers["accesstoken"] = self.access_token

            self.logger.info(f"Access Token Received", extra=self.extra_log_details)

        except (TypeError, KeyError, AttributeError) as e:

            self.logger.exception(f"Unexpected response shape: {e}", extra=self.extra_log_details)
            return {
                "status": False,
                "message": f"Invalid broker data: {e}",
            }

        # Saving Token into DB.

        self.broker_details_extra_fields["access_token"] = self.access_token
        self.broker_details_extra_fields["auth_token"] = self.auth_token
        self.client.broker_details_extra_fields = self.broker_details_extra_fields

        await self.client.asave()

        self.logger.info(f"Authentication Successful and Token saved to DB", extra=self.extra_log_details)

        return {
            "status": True,
            "message": "TOKEN GENERATED SUCCESSFULLY"
        }

    @retry(total_attempts=5)
    async def order_book(self, total_attempts=None):
        return await self._send_request("POST", "/rest/book/v5/getorderbook")

    @retry(total_attempts=5)
    async def trade_book(self, total_attempts=None):
        return await self._send_request("POST", "/rest/book/v4/gettradebook")

    @retry(total_attempts=5)
    async def position_book(self, total_attempts=None):
        return await self._send_request("POST", "/rest/book/v4/getposition")

    @retry(total_attempts=5)
    async def holding_book(self, total_attempts=None):
        return await self._send_request("POST", "/rest/report/v3/getdpholding")

    @retry(total_attempts=5)
    async def margin_statement(self, total_attempts=None):
        return await self._send_request("POST", "/rest/report/v3/getreportmarginsummary")

    async def place_order(self, pre_processing_response):

        if pre_processing_response["status"]:

            params = pre_processing_response["params"]

            return await self._send_request("POST", "/rest/trans/v2/placeorder", params)

        else:
            return pre_processing_response

    async def place_order_pre_processing(self, order):

        self.logger.info(f"Place {order}", extra=self.extra_log_details)

        if "status" in order and order["status"].upper() == "Order Not Placed".upper():
            self.logger.exception(f"{order}", extra=self.extra_log_details)
            return {
                "status": False,
                "message": order["message"]
            }

        symboltoken = order["exchange_token"]
        exchange = order["exchange"]

        try:
            instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                exchange=exchange,
                exchange_token=symboltoken
            )
        except Exception as e:
            self.logger.exception(f"Instrument not found | {symboltoken} | {exchange}", extra=self.extra_log_details)
            return {
                "status": False,
                "message": f"Instrument Not Found| {symboltoken} | {exchange}"
            }

        if order["transaction_type"].upper() in ["B", "BUY"]:
            buyorsell = self.TRANSACTION_TYPE_BUY

        elif order["transaction_type"].upper() in ["S", "SELL"]:
            buyorsell = self.TRANSACTION_TYPE_SELL

        else:
            self.logger.error(f"transaction_type {order['transaction_type']} not in [B, BUY, S, SELL]",
                              extra=self.extra_log_details)
            return {
                "status": False,
                "message": f"transaction type wrong {order['transaction_type'].upper()}, Required: [B, BUY, S, SELL]"
            }
        if order["order_type"].upper() == "LIMIT":
            ordertype = self.ORDER_TYPE_LIMIT

        elif order["order_type"].upper() == "MARKET":
            ordertype = self.ORDER_TYPE_MARKET

        elif order["order_type"].upper() in ["STOPLOSS_LIMIT", "STOPLOSS_MARKET"]:
            ordertype = self.ORDER_TYPE_STOPLOSS

        else:
            return {'status': False,
                    'message': "order_type wrong... Required: [LIMIT, MARKET, STOPLOSS_LIMIT, STOPLOSS_MARKET]"}

        try:
            quantity = int(float(order["order_quantity"]))
        except Exception as e:
            self.logger.exception(f"order_quantity ({order['order_quantity']})not Integer",
                                  extra=self.extra_log_details)
            return {
                "status": False,
                "message": f"order_quantity_wrong({order['order_quantity']}) Required:0"
            }

        lotsize = instrument_master_entry.lot_size

        if not lotsize or int(lotsize) <= 0:
            self.logger.error(f"lot_size invalid ({lotsize}) | {symboltoken} | {exchange}",
                              extra=self.extra_log_details)
            return {
                "status": False,
                "message": f"lot_size invalid in DB: {lotsize} | {symboltoken} | {exchange}"
            }

        quantityinlot = int(quantity / lotsize)

        if quantityinlot <= 0:
            self.logger.error(f"quantity ({quantity}) less than lot_size ({lotsize})",
                              extra=self.extra_log_details)
            return {
                "status": False,
                "message": f"order_quantity ({quantity}) is less than lot_size ({lotsize}), Required : multiple of lot_size"
            }

        if order["product_type"].upper() == "DELIVERY" and order["exchange"].upper() in ["BSE", "NSE"]:
            producttype = self.PRODUCT_TYPE_DELIVERY
        elif order["product_type"].upper() == "DELIVERY" and order["exchange"].upper() == "NFO":
            producttype = self.PRODUCT_TYPE_NORMAL
        elif order["product_type"].upper() == "INTRADAY":
            producttype = self.PRODUCT_TYPE_VALUEPLUS
        elif order['product_type'].upper() == 'MARGIN' and order['exchange'].upper() in ['BSE', 'NSE']:
            producttype = self.PRODUCT_TYPE_MTF
        else:
            self.logger.error(
                f"product_type_wrong ({order['product_type'].upper()}) / exchange ({order['exchange'].upper()})",
                extra=self.extra_log_details)
            return {'status': False,
                    'message': f"product_type/exchange_wrong: ({order['product_type']}, {order['exchange']}), "
                               f"Required: [(DELIVERY, INTRADAY, MARGIN), (NSE, BSE, NFO)]"}

        try:
            price = float(order["order_price"])

        except Exception as e:
            self.logger.exception(f"order_price ({order['order_price']}) not Float", extra=self.extra_log_details)
            return {
                "status": False,
                "message": f"order_price_wrong ({order['order_price']}) Required:0"
            }

        try:
            triggerprice = float(order["trigger_price"])
        except Exception as e:
            self.logger.exception(f"trigger_price ({order['trigger_price']}) not Float", extra=self.extra_log_details)
            return {'status': False,
                    'message': f"trigger_price_wrong: {order['trigger_price']}, Required: 0"}

        try:
            disclosedquantity = int(float(order['disclosed_quantity']))
        except Exception as e:
            self.logger.exception(f"disclosed_quantity ({order['disclosed_quantity']}) not Integer",
                                  extra=self.extra_log_details)
            return {'status': False,
                    'message': f"disclosed_quantity_wrong: {order['disclosed_quantity']}, Required: 0"}

        if order['validity'].upper() == 'DAY':
            orderduration = self.VALIDITY_DAY
        elif order['validity'].upper() == 'IOC':
            orderduration = self.VALIDITY_IOC
        else:
            self.logger.error(f"validity ({order['validity'].upper()}) not in [DAY, IOC]", extra=self.extra_log_details)
            return {
                'status': False,
                'message': f"wrong_validity: {order['validity']}, Required: [DAY, IOC]"
            }

        motilal_exchange = self.EXCHANGE_REVERSE_MAP.get(exchange.upper(), exchange.upper())

        amo_order = "Y" if order.get("is_amo") else "N"

        return {
            'status': True,
            'params': {
                'clientcode': "",
                'exchange': motilal_exchange,
                'symboltoken': int(symboltoken),
                'buyorsell': buyorsell,
                'ordertype': ordertype,
                'producttype': producttype,
                'orderduration': orderduration,
                'price': price,
                'triggerprice': triggerprice,
                'quantityinlot': quantityinlot,
                'disclosedquantity': disclosedquantity,
                'amoorder': amo_order,
            }
        }

    async def order_placement_request(self, order_list):

        request_list = []
        response_list = []

        for order in order_list:
            response = await self.place_order_pre_processing(order)

            request_list.append(self.place_order(response))

        for i in range(0, len(request_list), self.RATE_LIMIT):
            response_list += await(asyncio.gather(*request_list[i:i + self.RATE_LIMIT]))

            await asyncio.sleep(1)

        await asyncio.sleep(2)

        order_book_attempt = False
        order_book_df = None

        final_response_list = []

        for order, response in zip(order_list, response_list):

            self.logger.info(f"Placement Input Parameters - {order}", extra=self.extra_log_details)
            self.logger.info(f"Placement Output Response - {response}", extra=self.extra_log_details)

            try:
                if not response["status"]:
                    final_response_list.append(response)

                else:

                    if not order_book_attempt:

                        order_book_attempt = True

                        order_book_response = await self.order_book()

                        if order_book_response["status"] == True:

                            if order_book_response["message"].get("status") == "SUCCESS" and isinstance(
                                    order_book_response["message"].get("data"), list):
                                order_book_df = pd.DataFrame(order_book_response["message"]["data"])

                            else:
                                order_book_df = None

                        else:
                            order_book_df = None

                    broker_response = response["message"]

                    if broker_response.get("status").upper() == "SUCCESS":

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
                                order_book_df[order_book_df["uniqueorderid"].astype(str) == str(broker_response["uniqueorderid"])].iloc[
                                    0]

                            order_price = order_book_row["price"]
                            trigger_price = order_book_row["triggerprice"]
                            order_quantity = order_book_row["orderqty"]
                            disclosed_quantity = order_book_row["disclosedqty"]
                            average_traded_price = order_book_row["averageprice"]
                            traded_quantity = order_book_row["totalqtytraded"]
                            remarks = order_book_row["error"]

                            _order_status = order_book_row["orderstatus"].upper()
                            order_status = self.get_order_status(_order_status)

                            # MotilalOswal sends lastmodifiedtime as "0" for unmodified/AMO/rejected orders, strptime can't parse "0+0530" — fall back to current time.

                            last_modified_time = order_book_row["lastmodifiedtime"]
                            if last_modified_time and last_modified_time != "0":
                                order_timestamp = datetime.strptime(f"{last_modified_time}+0530", "%d-%b-%Y %H:%M:%S%z")
                            else:
                                order_timestamp = datetime.now()


                        final_response_list.append({
                            "status": True,
                            "details": {
                                "broker_order_id": broker_response["uniqueorderid"],
                                "broker": self.client.broker_name,
                                "order_price": order_price,
                                "trigger_price": trigger_price,
                                "order_quantity": order_quantity,
                                "disclosed_quantity": disclosed_quantity,
                                "average_traded_price": average_traded_price,
                                "traded_quantity": traded_quantity,
                                "order_timestamp": order_timestamp,
                                "order_status": order_status,
                                "remarks": remarks,
                            }
                        })

                    else:
                        final_response_list.append({
                            "status": False,
                            "message": broker_response,
                        })

            except Exception as e:
                self.logger.exception("Exception in post order placement processing", extra=self.extra_log_details)
                final_response_list.append({
                    "status": False,
                    "message": {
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

            return await self._send_request("POST", "/rest/trans/v5/modifyorder", params)

        else:
            return pre_processing_response

    async def modify_order_pre_processing(self, order, order_book_df):

        self.logger.info(f"Modify {order}", extra=self.extra_log_details)

        if "status" in order and order["status"].upper() == "Order Not Modified".upper():
            self.logger.exception(f"{order}", extra=self.extra_log_details)

            return {
                "status": False,
                "message": order["message"]
            }

        if order_book_df is None:
            return {
                "status": False,
                "message": f"order_book not available for broker_order_id: {order['broker_order_id']}"
            }

        try:
            order_book_row = order_book_df[order_book_df["uniqueorderid"].astype(str) == str(order["broker_order_id"])].iloc[0]

        except Exception as e:

            self.logger.exception(f"broker_order_id not found in order book: {order['broker_order_id']}",
                                  extra=self.extra_log_details)

            return {
                "status": False,
                "message": f"broker_order_id not found in order book: {order['broker_order_id']}"
            }

        symboltoken = order["exchange_token"]
        exchange = order["exchange"]

        try:
            instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                exchange=exchange,
                exchange_token=symboltoken
            )

        except Exception as e:
            self.logger.exception(f"Instrument Not Found | {symboltoken} | {exchange}", extra=self.extra_log_details)
            return {'status': False,
                    'message': f"Instrument Not Found | {symboltoken} | {exchange}"
                    }

        if order["order_type"].upper() == "LIMIT":
            newordertype = self.ORDER_TYPE_LIMIT

        elif order["order_type"].upper() == "MARKET":
            newordertype = self.ORDER_TYPE_MARKET

        elif order["order_type"].upper() in ["STOPLOSS_LIMIT", "STOPLOSS_MARKET"]:
            newordertype = self.ORDER_TYPE_STOPLOSS

        else:
            return {'status': False,
                    'message': "order_type wrong... Required: [LIMIT, MARKET, STOPLOSS_LIMIT, STOPLOSS_MARKET]"}

        try:
            quantity = int(float(order['order_quantity']))
        except Exception as e:
            self.logger.exception(f"order_quantity ({order['order_quantity']}) not Integer",
                                  extra=self.extra_log_details)
            return {'status': False, 'message': f"order_quantity wrong {order['order_quantity']}, Required: 0"}

        lotsize = instrument_master_entry.lot_size

        if not lotsize or int(lotsize) <= 0:
            self.logger.error(f"lot_size invalid ({lotsize}) | {symboltoken} | {exchange}",
                              extra=self.extra_log_details)
            return {
                "status": False,
                "message": f"lot_size invalid in DB: {lotsize} | {symboltoken} | {exchange}"
            }

        quantityinlot = int(quantity / lotsize)

        if quantityinlot <= 0:
            self.logger.error(f"quantity ({quantity}) less than lot_size ({lotsize})",
                              extra=self.extra_log_details)
            return {
                "status": False,
                "message": f"order_quantity ({quantity}) is less than lot_size ({lotsize}), Required : multiple of lot_size"
            }

        try:
            newprice = float(order['order_price'])
        except Exception as e:
            self.logger.exception(f"order_price ({order['order_price']}) not Float", extra=self.extra_log_details)
            return {'status': False, 'message': f"order_price wrong {order['order_price']}, Required: 0"}

        try:
            newtriggerprice = float(order['trigger_price'])
        except Exception as e:
            self.logger.exception(f"trigger_price ({order['trigger_price']}) not Float", extra=self.extra_log_details)
            return {'status': False, 'message': f"trigger_price wrong {order['trigger_price']}, Required: 0"}

        try:
            newdisclosedquantity = int(float(order['disclosed_quantity']))
        except Exception as e:
            self.logger.exception(f"disclosed_quantity ({order['disclosed_quantity']}) not Integer",
                                  extra=self.extra_log_details)
            return {'status': False,
                    'message': f"disclosed_quantity wrong {order['disclosed_quantity']}, Required: 0"}

        if order['validity'].upper() == 'DAY':
            neworderduration = self.VALIDITY_DAY
        elif order['validity'].upper() == 'IOC':
            neworderduration = self.VALIDITY_IOC
        else:
            self.logger.error(f"validity ({order['validity'].upper()}) not in [DAY, IOC]", extra=self.extra_log_details)
            return {'status': False, 'message': f"validity wrong {order['validity']}, Required: [DAY, IOC]"}

        return {
            'status': True,
            'params': {
                'clientcode': '',
                'uniqueorderid': order["broker_order_id"],
                'newordertype': newordertype,
                'neworderduration': neworderduration,
                'newprice': newprice,
                'newtriggerprice': newtriggerprice,
                'newquantityinlot': quantityinlot,
                'newdisclosedquantity': newdisclosedquantity,
                'newgoodtilldate': '',
                'lastmodifiedtime': order_book_row["lastmodifiedtime"],
                'qtytradedtoday': int(order_book_row["qtytradedtoday"]),
            }
        }

    async def order_modification_request(self, modify_list):

        request_list = []
        response_list = []

        order_book_attempt = False
        order_book_df = None

        for order in modify_list:

            if order_book_attempt == False:

                order_book_attempt = True

                order_book_response = await self.order_book()

                if order_book_response["status"] == True:

                    if order_book_response["message"]["status"] == "SUCCESS" and isinstance(
                            order_book_response["message"].get("data"), list):

                        order_book_df = pd.DataFrame(order_book_response["message"]["data"])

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

                if response["status"] == False:

                    final_response_list.append(response)

                else:

                    if order_book_attempt == False:

                        order_book_attempt = True

                        order_book_response = await self.order_book()

                        if order_book_response['status'] == True:

                            if order_book_response["message"].get("status") == "SUCCESS" and isinstance(
                                    order_book_response["message"].get("data"), list):
                                order_book_df = pd.DataFrame(order_book_response["message"]["data"])
                            else:
                                order_book_df = None

                        else:
                            order_book_df = None

                    broker_response = response["message"]

                    if broker_response.get("status") == "SUCCESS":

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
                                order_book_df[order_book_df["uniqueorderid"].astype(str) == str(order["broker_order_id"])].iloc[0]

                            order_price = order_book_row["price"]
                            trigger_price = order_book_row["triggerprice"]
                            order_quantity = order_book_row["orderqty"]
                            disclosed_quantity = order_book_row["disclosedqty"]
                            average_traded_price = order_book_row["averageprice"]
                            traded_quantity = order_book_row["qtytradedtoday"]

                            # MotilalOswal sends lastmodifiedtime as "0" for unmodified/AMO/rejected orders, strptime can't parse "0+0530" — fall back to current time.

                            last_modified_time = order_book_row["lastmodifiedtime"]
                            if last_modified_time and last_modified_time != "0":
                                order_timestamp = datetime.strptime(f"{last_modified_time}+0530", '%d-%b-%Y %H:%M:%S%z')
                            else:
                                order_timestamp = datetime.now()

                            remarks = order_book_row["error"]

                            _product_type = order_book_row["producttype"].upper()
                            product_type = self.get_product_type(_product_type)

                            _order_status = order_book_row["orderstatus"].upper()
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
                        final_response_list.append({
                            "status": False,
                            "message": broker_response
                        })

            except Exception as e:
                self.logger.exception("Exception in Post Order Modification Processing", extra=self.extra_log_details)
                final_response_list.append({
                    "status": False,
                    "message": {
                        "input_parameters": order,
                        "response": response,
                        "error": str(e)
                    }
                })

        return {
            "client_username": self.client.user.username,
            "response_list": final_response_list
        }

    async def cancel_order(self, pre_processing_response):

        if pre_processing_response["status"] == True:

            params = pre_processing_response["params"]

            return await self._send_request("POST", "/rest/trans/v2/cancelorder", params)

        else:
            return pre_processing_response

    async def cancel_order_pre_processing(self, order, order_book_df):

        self.logger.info(f"Cancel {order}", extra=self.extra_log_details)

        if "status" in order and order["status"].upper() == "Order Not Cancelled".upper():
            self.logger.exception(f"{order}", extra=self.extra_log_details)

            return {
                "status": False,
                "message": order["message"]
            }

        if order_book_df is None:
            return {
                "status": False,
                "message": f"broker_order_id not found in order book : {order['broker_order_id']}"
            }

        try:
            order_book_row = order_book_df[order_book_df["uniqueorderid"].astype(str) == str(order["broker_order_id"])].iloc[0]
        except Exception as e:
            self.logger.exception(f"broker_order_id not found in order book : {order['broker_order_id']}",
                                  extra=self.extra_log_details)

            return {
                "status": False,
                "message": f"broker_order_id not found in order book : {order['broker_order_id']}"
            }

        return {
            "status": True,
            "params": {
                "clientcode": "",
                "uniqueorderid": order_book_row["uniqueorderid"],
            }
        }

    async def order_cancellation_request(self, cancel_list):

        request_list = []
        response_list = []
        order_book_df = None

        order_book_attempt = False

        for order in cancel_list:

            if order_book_attempt == False:
                order_book_attempt = True
                order_book_response = await self.order_book()

                if order_book_response["status"] == True:

                    if order_book_response['message'].get('status') == 'SUCCESS' \
                            and isinstance(order_book_response['message'].get('data'), list):
                        order_book_df = pd.DataFrame(order_book_response['message']['data'])
                    else:
                        order_book_df = None
                else:
                    order_book_df = None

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

                    if broker_response.get("status").upper() == "SUCCESS":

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

        self.logger.info("Order Book", extra=self.extra_log_details)

        order_book_response = await self.order_book(total_attempts=1)

        self.logger.info(f"Order Book Response - {order_book_response}", extra=self.extra_log_details)

        if order_book_response["status"] == False:
            return order_book_response

        broker_res = order_book_response.get("message", [])

        if broker_res.get("status") != "SUCCESS":
            return {
                "status": False,
                "message": broker_res
            }

        broker_data = broker_res.get("data") or []

        common_format_list = []

        for row in broker_data:

            exchange = self.EXCHANGE_MAP.get(row.get("exchange"), row.get("exchange"))

            try:
                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    exchange=exchange,
                    exchange_token=str(row["symboltoken"])
                )

            except Exception as e:

                self.logger.error(f"{row['exchange']} - {row['symboltoken']} Not Found", extra=self.extra_log_details)
                continue

            _order_status = row.get("orderstatus").upper()
            order_status = self.get_order_status(_order_status)

            _product_type = row.get("producttype").upper()
            product_type = self.get_product_type(_product_type)

            _order_type = row.get("ordertype").upper()
            order_type = self.get_order_type(_order_type, row.get("price", 0))

            entry_time = row.get("entrydatetime")
            if entry_time and entry_time != "0":
                dt = datetime.strptime(f"{entry_time}+0530", "%d-%b-%Y %H:%M:%S%z")
                order_timestamp = dt.strftime("%Y-%m-%dT%H:%M:%S%z")
            else:
                order_timestamp = ""

            amo = str(row.get("ordercategory", "")).upper() == "AMO"

            common_format_list.append({
                "order_id": row["uniqueorderid"],
                "exchange_order_id": row.get("orderid", ""),
                "status": order_status,
                "remarks": row.get("error", ""),
                "order_timestamp": order_timestamp,
                "exchange_timestamp": order_timestamp,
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
                "transaction_type": row["buyorsell"].upper(),
                "validity": str(row.get("orderduration", "")).upper(),
                "product_type": product_type,
                "quantity": str(row.get("orderqty", 0)),
                "disclosed_quantity": str(row.get("disclosedqty", 0)),
                "order_price": str(row.get("price", 0)),
                "trigger_price": str(row.get("triggerprice", 0)),
                "average_traded_price": str(row.get("averageprice", 0)),
                "traded_quantity": str(row.get("totalqtytraded", 0))
            })

        return {
            "status": True,
            "data": common_format_list
        }

    async def common_format_trade_book(self):

        self.logger.info(f"Trade Book", extra=self.extra_log_details)

        trade_book_response = await self.trade_book(total_attempts=1)

        self.logger.info(f"Trade Book Response - {trade_book_response}", extra=self.extra_log_details)

        if trade_book_response["status"] == False:
            return trade_book_response

        broker_res = trade_book_response.get("message", [])

        if broker_res.get("status") != "SUCCESS":
            return {
                "status": False,
                "message": broker_res
            }

        broker_data = broker_res.get("data") or []

        common_format_list = []

        for row in broker_data:

            exchange = self.EXCHANGE_MAP.get(row.get("exchange"), row.get("exchange"))

            try:
                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    exchange=exchange,
                    exchange_token=str(row["symboltoken"])
                )

            except Exception as e:

                self.logger.error(f"{row['exchange']} - {row['symboltoken']} Not Found", extra=self.extra_log_details)
                continue

            _product_type = row.get("producttype").upper()

            product_type = self.get_product_type(_product_type)

            tradetime = row.get("tradetime")
            if tradetime and tradetime != "0":
                dt = datetime.strptime(f"{tradetime}+0530", "%d-%b-%Y %H:%M:%S%z")
                completed_timestamp = dt.strftime("%Y-%m-%dT%H:%M:%S%z")
            else:
                completed_timestamp = ""

            common_format_list.append({
                "order_id": row["uniqueorderid"],
                "exchange_order_id": row["orderid"],
                "trade_id": row["tradeno"],
                "completed_timestamp": completed_timestamp,
                "exchange_timestamp": completed_timestamp,
                "exchange": instrument_master_entry.exchange,
                "exchange_token": instrument_master_entry.exchange_token,
                "trading_symbol": instrument_master_entry.exchange_trading_symbol,
                "symbol": instrument_master_entry.symbol,
                "instrument_type": instrument_master_entry.instrument_type,
                "strike_price": instrument_master_entry.strike_price,
                "option_type": instrument_master_entry.option_type,
                "expiry_date": instrument_master_entry.expiry_date.strftime("%Y-%m-%d"),
                "transaction_type": row["buyorsell"].upper(),
                "product_type": product_type,
                "traded_price": str(row["tradeprice"]),
                "traded_quantity": str(row["tradeqty"])
            })

        return {
            "status": True,
            "data": common_format_list
        }

    async def common_format_position_book(self):

        self.logger.info(f"Position Book", extra=self.extra_log_details)

        position_book_response = await self.position_book(total_attempts=1)

        self.logger.info(f"Position Book Response- {position_book_response}", extra=self.extra_log_details)

        if position_book_response["status"] == False:
            return position_book_response

        broker_res = position_book_response.get("message", [])

        if broker_res.get("status") != "SUCCESS":
            return {
                "status": False,
                "message": broker_res
            }

        broker_data = broker_res.get("data") or []

        common_format_list = []

        for row in broker_data:

            exchange = self.EXCHANGE_MAP.get(row.get("exchange"), row.get("exchange"))

            try:
                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    exchange=exchange,
                    exchange_token=str(row["symboltoken"])
                )

            except Exception as e:
                self.logger.error(f"{row['exchange']} - {row['symboltoken']} Not Found", extra=self.extra_log_details)
                continue

            _product_type = row.get("productname").upper()
            product_type = self.get_product_type(_product_type)

            buy_quantity = int(row.get("buyquantity") or 0)
            buy_value = float(row.get("buyamount") or 0)
            buy_price = buy_value / buy_quantity if buy_quantity else 0.0  # There is no direct field of average buy price in MotilalOswal.

            sell_quantity = int(row.get("sellquantity") or 0)
            sell_value = float(row.get("sellamount") or 0)
            sell_price = sell_value / sell_quantity if sell_quantity else 0.0  # There is no direct field of average sell price in MotilalOswal.

            last_price = float(row.get("LTP") or 0)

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

        self.logger.info(f"Holding Book", extra=self.extra_log_details)

        holding_book_response = await self.holding_book(total_attempts=1)

        self.logger.info(f"Holding Book Response - {holding_book_response}", extra=self.extra_log_details)

        if holding_book_response["status"] == False:
            return holding_book_response

        broker_res = holding_book_response.get("message", [])

        if broker_res.get("status") != "SUCCESS":
            return {"status": False, "message": broker_res}

        holding_book_list = broker_res.get("data") or []

        common_format_list = []

        for row in holding_book_list:
            try:
                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    eq_isin=row["scripisinno"],
                    exchange="NSE"
                )

            except Exception as e:

                self.logger.error(f"{row['scripisinno']} Not Found", extra=self.extra_log_details)
                continue

            total_quantity = int(row.get("dpquantity") or 0)
            collateral_quantity = int(row.get("collateralquantity") or 0)
            buy_price = float(row.get("buyavgprice") or 0)

            # MotilalOswal holding API does not return last price, T1 quantity, or haircut, Producttype.
            # We default use them to "0" to keep the common format structure consistent across all brokers.

            t1_quantity = "0"
            last_price = "0"
            haircut = "0"
            product_type = "DELIVERY"

            common_format_list.append({
                "exchange": instrument_master_entry.exchange,
                "exchange_token": instrument_master_entry.exchange_token,
                "trading_symbol": instrument_master_entry.exchange_trading_symbol,
                "isin": instrument_master_entry.eq_isin,
                "product_type": product_type,
                "total_quantity": str(total_quantity),
                "t1_quantity": t1_quantity,
                "collateral_quantity": str(collateral_quantity),
                "buy_price": str(buy_price),
                "last_price": last_price,
                "haircut": haircut,
            })

        return {
            "status": True,
            "data": common_format_list
        }

    async def common_format_margin_statement(self):

        self.logger.info(f"Margin Statement", extra=self.extra_log_details)

        margin_statement_response = await self.margin_statement(total_attempts=1)

        self.logger.info(f"Margin Statement Response- {margin_statement_response}", extra=self.extra_log_details)

        if margin_statement_response["status"] == False:
            return margin_statement_response

        broker_res = margin_statement_response.get("message", [])

        if broker_res.get("status") != "SUCCESS":
            return {
                "status": False,
                "message": broker_res
            }

        margin_data = broker_res.get("data") or []

        # MotilalOswal returns margin as a list of {srno, particulars, amount} entries.

        margin_map = {item.get("srno"): item.get("amount", 0) for item in margin_data}

        # MotilalOswal margin srno codes (Motilal API fixed IDs)

        collateral_value = float(margin_map.get(220, 0))
        available_margin = float(margin_map.get(102, 0))

        margin_used = (
                float(margin_map.get(301, 0)) +  # Cash
                float(margin_map.get(321, 0)) +  # FO
                float(margin_map.get(340, 0)) +  # Currency
                float(margin_map.get(360, 0)) +  # Commodity
                float(margin_map.get(381, 0))  # Brokerage
        )
        notional_cash = 0
        total_margin = available_margin + margin_used
        cash_margin = float(margin_map.get(201, 0))

        common_format = {
            "cash_margin": str(cash_margin),
            "collateral_value": str(collateral_value),
            "notional_cash": str(notional_cash),
            "margin_used": str(margin_used),
            "available_margin": str(available_margin),
            "total_margin": str(total_margin),
        }

        return {
            "status": True,
            "data": common_format
        }

    def get_order_status(self, _order_status):
        if "PARTIAL" in _order_status:
            order_status = "OPEN"

        elif 'TRADED' in _order_status:
            order_status = "COMPLETED"

        elif 'REJECT' in _order_status or 'ERROR' in _order_status:
            order_status = "REJECTED"

        elif 'CANCEL' in _order_status:
            order_status = "CANCELLED"

        elif "SENT" in _order_status or "CONFIRM" in _order_status:
            order_status = "OPEN"

        else:
            order_status = "OPEN"

        return order_status

    def get_product_type(self, _product_type):
        if "DELIVERY" in _product_type:
            product_type = "DELIVERY"

        elif "NORMAL" in _product_type:
            product_type = "DELIVERY"

        elif "VALUEPLUS" in _product_type:
            product_type = "INTRADAY"

        elif "MTF" in _product_type:
            product_type = "MARGIN"

        else:
            product_type = "DELIVERY"

        return product_type

    def get_order_type(self, _order_type, price=0):
        if "STOPLOSS" in _order_type or "STOP LOSS" in _order_type:
            return "STOPLOSS_LIMIT" if float(price) > 0 else "STOPLOSS_MARKET"
        elif "MARKET" in _order_type:
            return "MARKET"
        elif "LIMIT" in _order_type:
            return "LIMIT"
        else:
            return "LIMIT"
