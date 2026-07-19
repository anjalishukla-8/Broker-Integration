import asyncio
import functools
import json
import logging
from datetime import datetime

import aiohttp
import pandas as pd
import pyotp
from asgiref.sync import sync_to_async

from apps.users.models import ClientProfile
from apps.broker_gateway.utilities.check_ip_v4_address import check_ip_v4_address
from apps.broker_gateway.models import InstrumentMasterModel


def retry(total_attempts=5, delay=2):
    def decorator(func):

        @functools.wraps(func)
        async def wrapper(self, *args, **kwargs):

            attempt = 0
            response = None

            while attempt < total_attempts:

                attempt += 1

                self.logger.info(f"{func.__name__} Attempt- {attempt}", extra=self.extra_log_details)

                response = await func(self, *args, **kwargs)

                if response["status"]:
                    return response

                if attempt >= total_attempts:
                    return response

                await asyncio.sleep(delay)

            return response

        return wrapper

    return decorator


class NuvamaWealthGateway:
    # This base url is only for further order/data calls.

    base_url = "https://nc.nuvamawealth.com/edelmw-eq"

    # RATE LIMIT
    RATE_LIMIT = 10

    # ACTION (Transaction type)
    ACTION_BUY = "BUY"
    ACTION_SELL = "SELL"

    # ORDER TYPE
    ORDER_TYPE_LIMIT = "LIMIT"
    ORDER_TYPE_MARKET = "MARKET"
    ORDER_TYPE_STOP_LIMIT = "STOP_LIMIT"
    ORDER_TYPE_STOP_MARKET = "STOP_MARKET"

    # PRODUCT TYPE
    PRODUCT_CNC = "CNC"  # equity delivery
    PRODUCT_MIS = "MIS"  # intraday
    PRODUCT_NRML = "NRML"  # F&O carryforward / delivery
    PRODUCT_MTF = "MTF"  # margin trading

    # VALIDITY
    DURATION_DAY = "DAY"
    DURATION_IOC = "IOC"

    # EXCHANGE
    EXCHANGE_NSE = "NSE"
    EXCHANGE_BSE = "BSE"
    EXCHANGE_NFO = "NFO"

    # POSITION SQUARE OFF
    POSITION_SQUARE_OFF = "N"

    # AMO indicator
    AMO_FLAG = "AMO"

    def __init__(self, client: ClientProfile, log_type="CommonFetchDataService", instrument_master=None):
        self.client = client
        self.broker_extra_fields = self.client.broker_details_extra_fields
        self.client_id = self.broker_extra_fields.get("client_id")
        self.api_key = self.broker_extra_fields.get("api_key")
        self.api_secret = self.broker_extra_fields.get("api_secret")
        self.totp_key = self.broker_extra_fields.get("totp_key")
        self.password = self.broker_extra_fields.get("password")
        self.app_id_key = self.broker_extra_fields.get("app_id_key")
        self.eq_acc_id = self.broker_extra_fields.get("eq_acc_id")
        self.instrument_master = instrument_master

        if not self.client_id or not self.api_key or not self.api_secret or not self.totp_key:
            raise ValueError("Required credentials are missing")

        self.proxy_ip = self.broker_extra_fields.get("proxy_ip")

        if not check_ip_v4_address(self.proxy_ip):
            self.proxy_ip = ""
        else:
            self.proxy_ip = f"http://{self.proxy_ip}:3128"

        self.headers = {
            "Content-Type": "application/json",
            "Source": self.api_key,
            "SourceToken": "",
            "AppIdKey": self.app_id_key,
            "Authorization": ""
        }
        if log_type != "AuthenticationService":
            self.headers["Authorization"] = self.broker_extra_fields.get("access_token")
            self.headers["SourceToken"] = self.broker_extra_fields.get("source_token")

        self.extra_log_details = {
            "helper_name": self.__class__.__name__,
            "broker_client_code": self.client.broker_client_code
        }
        self.logger = logging.getLogger(log_type)
        self.logger.info(f"headers - {self.headers}", extra=self.extra_log_details)

    async def _send_request(self, method, endpoint="", full_url=None, params=None, headers=None):

        if params is None:
            params = {}

        url = full_url if full_url else f"{self.base_url}{endpoint}"

        req_headers = headers if headers is not None else self.headers

        self.logger.info(f"{method} {url}", extra=self.extra_log_details)
        self.logger.info(f"{params}", extra=self.extra_log_details)

        try:
            async with aiohttp.request(
                    method=method,
                    headers=req_headers,
                    url=url,
                    data=json.dumps(params) if method != "GET" else None,
                    proxy=self.proxy_ip,
            ) as response:

                self.logger.info(f"response {await response.text()}", extra=self.extra_log_details)

                if response.status == 200:
                    return {
                        "status": True,
                        "message": await response.json()
                    }

                else:
                    return {
                        "status": False,
                        "message": await response.text()
                    }

        except Exception as e:

            self.logger.exception(f"Request Exception: method-{method}, url-{url}, params-{params}, error-{e}")
            return {
                "status": False,
                "message": f"Request Exception: method - {method}, url - {url}, params - {params}. error - {e}",
            }

    async def authenticate(self):

        req_id_params = {
            "pwd": self.password,
            "accTyp": "EQ",
            "totp": pyotp.TOTP(self.totp_key).now(),
            "ip": "",
            "loginFlow": "ETOTP",
            "pL": True,
        }

        req_id_response = await self._send_request(
            method="POST",
            full_url=f'https://nw.nuvamawealth.com/edelmw-login/login/account/{self.client_id}/totplogin',
            params=req_id_params
        )

        if req_id_response["status"] == False:
            return req_id_response

        req_id = req_id_response["message"].get("data", {}).get("reqId")

        if not req_id:
            return {
                "status": False,
                "message": req_id_response["message"]
            }

        source_token_params = {
            "pwd": self.api_secret,
        }

        source_token_response = await self._send_request(
            method="POST",
            full_url=f"https://nc.nuvamawealth.com/edelmw-login/login/accounts/loginvendor/{self.api_key}/",
            params=source_token_params
        )

        if source_token_response["status"] == False:
            return source_token_response

        source_token = source_token_response["message"].get("msg")

        if not source_token:
            return {
                "status": False,
                "message": source_token_response["message"]
            }

        self.headers["SourceToken"] = source_token

        login_data_response = await self._send_request(
            method="POST",
            full_url="https://nc.nuvamawealth.com/edelmw-login/login/accounts/logindata/",
            params={"reqId": req_id},
        )

        if login_data_response["status"] == False:
            return login_data_response

        data = login_data_response["message"].get("data", {})
        access_token = data.get("auth")
        eq_acc_id = data.get("lgnData", {}).get("accs", {}).get("eqAccID")

        if not access_token:
            return {"status": False, "message": login_data_response["message"]}

        # Token saved into DB

        broker_extra_fields = self.client.broker_details_extra_fields
        broker_extra_fields["access_token"] = access_token
        broker_extra_fields["source_token"] = source_token
        broker_extra_fields["eq_acc_id"] = eq_acc_id
        self.client.broker_details_extra_fields = broker_extra_fields
        await self.client.asave()

        return {"status": True, "message": "TOKEN GENERATED SUCCESSFULLY"}

    @retry(total_attempts=5)
    async def order_book(self):
        return await self._send_request("GET", f"/eq/order/book/{self.eq_acc_id}/v1")

    @retry(total_attempts=5)
    async def trade_book(self):
        return await self._send_request("GET", f"/eq/tradebook/v1/{self.eq_acc_id}")

    @retry(total_attempts=5)
    async def position_book(self):
        return await self._send_request("GET", f"/eq/positions/net/{self.eq_acc_id}")

    @retry(total_attempts=5)
    async def holding_book(self):
        return await self._send_request("GET", f"/eq/holdings/v1/rmsholdings/{self.eq_acc_id}")

    @retry(total_attempts=5)
    async def margin_statement(self):
        return await self._send_request("GET", f"/eq/limits/rmssublimits/{self.eq_acc_id}")

    async def place_order(self, pre_processing_response):

        if not pre_processing_response["status"]:
            return pre_processing_response

        if pre_processing_response.get("is_amo"):
            endpoint = f"/eq/trade/amo/placetrade/v1/{self.eq_acc_id}"

        else:
            endpoint = f"/eq/trade/placetrade/v1/{self.eq_acc_id}"

        return await self._send_request("POST", endpoint, params=pre_processing_response["params"])

    async def place_order_pre_processing(self, order):

        self.logger.info(f"Place {order}", extra=self.extra_log_details)

        if "status" in order and order["status"].upper() == "Order Not Placed".upper():
            self.logger.exception(f"{order}", extra=self.extra_log_details)
            return {
                "status": False,
                "message": order["message"]
            }

        symbol_token = order["exchange_token"]
        exchange = order["exchange"]

        try:
            instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                exchange=exchange,
                exchange_token=symbol_token,
            )
        except Exception as e:
            self.logger.exception(f"Instrument not found | {symbol_token} | {exchange}", extra=self.extra_log_details)
            return {'status': False,
                    'message': f"Instrument not found in DB | {symbol_token} | {exchange}"
                    }

        # NuvamaWealth expects trading symbol ISIN in case of equity(NSE/BSE), exchange trading symbol for F&O.

        if exchange in ("NSE", "BSE"):
            trading_symbol = instrument_master_entry.eq_isin

        else:
            trading_symbol = instrument_master_entry.exchange_trading_symbol

        # Action (Transaction type)

        if order["transaction_type"].upper() in ["B", "BUY"]:
            action = self.ACTION_BUY

        elif order["transaction_type"].upper() in ["S", "SELL"]:
            action = self.ACTION_SELL

        else:
            self.logger.error(f"transaction_type {order['transaction_type']} not in [B, BUY, S, SELL]",
                              extra=self.extra_log_details)
            return {'status': False,
                    'message': f"transaction_type not in correct format: {order['transaction_type'].upper()}, Required : [B, BUY, S, SELL]"}

        # Order type

        if order["order_type"].upper() == "LIMIT":
            order_type = self.ORDER_TYPE_LIMIT
        elif order["order_type"].upper() == "STOPLOSS_LIMIT":
            order_type = self.ORDER_TYPE_STOP_LIMIT

        else:
            self.logger.error(f"order_type{order['order_type']} not in [LIMIT, STOPLOSS_LIMIT]",
                              extra=self.extra_log_details)
            return {
                "status": False,
                "message": f"order type not in correct format: {order['order_type'].upper()}, Required : [LIMIT, STOPLOSS_LIMIT]"
            }

        # Product type

        if order["product_type"].upper() == "DELIVERY" and exchange in ["NSE", "BSE"]:
            product_type = self.PRODUCT_CNC

        elif order["product_type"].upper() == "MARGIN" and exchange in ["NSE", "BSE"]:
            product_type = self.PRODUCT_MTF

        elif order["product_type"].upper() == "DELIVERY" and exchange == "NFO":
            product_type = self.PRODUCT_NRML

        elif order["product_type"].upper() == "INTRADAY":
            product_type = self.PRODUCT_MIS

        else:
            self.logger.error(f"product type ({order['product_type'].upper()}) / exchange ({exchange}) invalid",
                              extra=self.extra_log_details)
            return {
                "status": False,
                "message": f'product_type and exchange not in correct format: ({order["product_type"]}, {order["exchange"]}), Required : [(DELIVERY, INTRADAY, MARGIN), (NSE, BSE, NFO)]'
            }

        # Quantity

        try:
            qty = int(float(order["order_quantity"]))
        except Exception as e:
            self.logger.exception(f"order_quantity ({order['order_quantity']}) not Integer",
                                  extra=self.extra_log_details)
            return {'status': False,
                    'message': f'order_quantity not in correct format: {order["order_quantity"]}, Required : 0'
                    }

        # Price

        try:
            price = float(order['order_price'])
        except Exception as e:
            self.logger.exception(f"order_price ({order['order_price']}) not Float", extra=self.extra_log_details)
            return {'status': False,
                    'message': f'order_price not in correct format: {order["order_price"]}, Required : 0'
                    }

        # Trigger Price

        try:
            trigger_price = float(order['trigger_price'])
        except Exception as e:
            self.logger.exception(f"trigger_price ({order['trigger_price']}) not Float", extra=self.extra_log_details)
            return {'status': False,
                    'message': f'trigger_price not in correct format: {order["trigger_price"]}, Required : 0'
                    }

        # Disclosed Quantity

        try:
            disclosed_quantity = int(float(order["disclosed_quantity"]))
        except Exception as e:
            self.logger.exception(f"disclosed_quantity ({order['disclosed_quantity']}) not Integer",
                                  extra=self.extra_log_details)
            return {'status': False,
                    'message': f'disclosed_quantity not in correct format: {order["disclosed_quantity"]}, Required : 0'
                    }

        # Validity

        if order['validity'].upper() == 'DAY':
            dur = self.DURATION_DAY
        elif order['validity'].upper() == 'IOC':
            dur = self.DURATION_IOC
        else:
            self.logger.error(f"validity ({order['validity'].upper()}) not in [DAY, IOC]", extra=self.extra_log_details)
            return {'status': False,
                    'message': f'validity not in correct format: {order["validity"]}, Required : [DAY, IOC]'}

        params = {
            'trdSym': trading_symbol,
            'sym': f"{symbol_token}_{exchange}",
            'exc': exchange,
            'action': action,
            'ordTyp': order_type,
            'qty': qty,
            'prdCode': product_type,
            'lmPrc': price,
            'trgPrc': trigger_price,
            'dscQty': disclosed_quantity,
            'dur': dur,
            'flQty': 0,
            'mktPro': None,
            'posSqr': self.POSITION_SQUARE_OFF,
            'minQty': 0,
            'ordSrc': "API",
            'vnCode': None,
            'rmk': None,
            'dtDays': None,
        }

        # For AMO case.

        is_amo = order.get("is_amo", False)
        if is_amo:
            params["amoFlg"] = "YES"

        return {
            'status': True,
            'is_amo': is_amo,
            'params': params,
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

            self.logger.info(f"Placement Input - {order}", extra=self.extra_log_details)
            self.logger.info(f"Placement Output - {response}", extra=self.extra_log_details)

            try:

                if not response["status"]:
                    final_response_list.append(response)

                else:
                    if order_book_attempt == False:
                        order_book_attempt = True
                        order_book_response = await self.order_book()

                        if order_book_response["status"] == True:
                            message = order_book_response["message"]
                            ord_list = message.get("data", {}).get("ord") or []
                            order_book_df = pd.DataFrame(ord_list) if ord_list else None
                        else:
                            order_book_df = None

                    broker_response = response["message"]
                    data = broker_response.get("data", {})
                    oid = data.get("oid")
                    if not oid and data.get("ord"):
                        oid = data["ord"][0].get("oid")

                    if not oid:
                        final_response_list.append({"status": False, "message": broker_response})
                        continue

                    order_book_row = None
                    if order_book_df is not None and not order_book_df.empty and "ordID" in order_book_df.columns:
                        matched = order_book_df[order_book_df["ordID"] == str(oid)]
                        if not matched.empty:
                            order_book_row = matched.iloc[0]

                    if order_book_row is None:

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
                        order_price = order_book_row.get("prc")
                        trigger_price = order_book_row.get("trgPrc")
                        order_quantity = order_book_row.get("ntQty")
                        disclosed_quantity = order_book_row.get("dsQty")
                        average_traded_price = order_book_row.get("avgPrc")
                        traded_quantity = order_book_row.get("flQty")

                        try:
                            order_timestamp = datetime.strptime(f"{order_book_row.get('ordTim')}+0530",
                                                                "%d/%m/%Y %H:%M:%S%z")
                        except Exception:
                            order_timestamp = datetime.now()

                        _order_status = (order_book_row.get("sts") or "").upper()
                        order_status = self.get_order_status(_order_status)

                        remarks = order_book_row.get("rjRsn") or order_book_row.get("rmk") or ""

                    final_response_list.append({
                        "status": True,
                        "details": {
                            "broker_order_id": str(oid),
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

            except Exception as e:

                self.logger.exception("Exception in Post Order Placement Processing", extra=self.extra_log_details)

                final_response_list.append({
                    "status": False,
                    "message": {"input_parameters": order, "response": response, "error": str(e)}
                })

        return {
            "client_username": self.client.user.username,
            "response_list": final_response_list,
        }

    async def modify_order(self, pre_processing_response):

        if pre_processing_response["status"] == False:
            return pre_processing_response

        if pre_processing_response.get("is_amo"):
            endpoint = f"/eq/trade/amo/modifytrade/v1/{self.eq_acc_id}"

        else:
            endpoint = f"/eq/trade/modifytrade/v1/{self.eq_acc_id}"

        return await self._send_request("PUT", endpoint, params=pre_processing_response["params"])

    async def modify_order_pre_processing(self, order, order_book_df):

        self.logger.info(f"Modify {order}", extra=self.extra_log_details)

        if "status" in order and order["status"].upper() == "Order Not Modified".upper():
            self.logger.exception(f"{order}", extra=self.extra_log_details)

            return {
                "status": False,
                "message": order["message"]
            }

        try:
            order_book_row = order_book_df[order_book_df["ordID"] == str(order["broker_order_id"])].iloc[0]
        except Exception as e:

            self.logger.exception(f"broker_order_id not found in order book: {order['broker_order_id']}",
                                  extra=self.extra_log_details)

            return {
                "status": False,
                "message": f"broker_order_id not found in order_book: {order['broker_order_id']}"

            }

        symbol_token = order["exchange_token"]
        exchange = order["exchange"]

        try:
            instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                exchange=exchange,
                exchange_token=symbol_token
            )
        except Exception as e:
            self.logger.exception(f"Instrument not found in DB | {symbol_token} | {exchange}",
                                  extra=self.extra_log_details)
            return {
                "status": False,
                "message": f"Instrument not found in DB | {symbol_token} | {exchange}"
            }

        if exchange in ("NSE", "BSE"):
            trading_symbol = instrument_master_entry.eq_isin
        else:
            trading_symbol = instrument_master_entry.exchange_trading_symbol

        # Action (Transaction type)

        transaction_type = order_book_row.get("trsTyp").upper()
        if transaction_type in ["B", "BUY"]:
            action = self.ACTION_BUY
        elif transaction_type in ["S", "SELL"]:
            action = self.ACTION_SELL
        else:
            self.logger.error(f"trsTyp ({transaction_type}) not in [B, BUY, S, SELL]", extra=self.extra_log_details)

            return {
                "status": False,
                "message": f"transaction_type not in correct format: {transaction_type}, Required : [B, BUY, S, SELL]"
            }

        # Order Type

        if order["order_type"].upper() == "LIMIT":
            order_type = self.ORDER_TYPE_LIMIT

        elif order["order_type"].upper() == "STOPLOSS_LIMIT":
            order_type = self.ORDER_TYPE_STOP_LIMIT

        else:
            self.logger.error(f"order_type {order['order_type']} not in ['LIMIT', 'STOPLOSS_LIMIT']",
                              extra=self.extra_log_details)
            return {
                "status": False,
                "message": f"order_type not in correct format: {order['order_type'].upper()}, Required : [LIMIT, STOPLOSS_LIMIT]"
            }

        # Product Type

        if order["product_type"].upper() == "DELIVERY" and exchange in ["NSE", "BSE"]:
            product_type = self.PRODUCT_CNC

        elif order["product_type"].upper() == "MARGIN" and exchange in ["NSE", "BSE"]:
            product_type = self.PRODUCT_MTF

        elif order["product_type"].upper() == "DELIVERY" and exchange == "NFO":
            product_type = self.PRODUCT_NRML

        elif order["product_type"].upper() == "INTRADAY":
            product_type = self.PRODUCT_MIS

        else:
            self.logger.error(f"product type ({order['product_type'].upper()}) / exchange ({exchange}) invalid",
                              extra=self.extra_log_details)
            return {"status": False,
                    "message": f'product_type and exchange not in correct format: ({order["product_type"]}, {order["exchange"]}), Required : [(DELIVERY, INTRADAY, MARGIN), (NSE, BSE, NFO)]'
                    }

        # Quantity

        try:
            quantity = int(float(order["order_quantity"]))
        except Exception as e:
            self.logger.exception(f"order_quantity ({order['order_quantity']}) not Integer",
                                  extra=self.extra_log_details)
            return {"status": False,
                    "message": f'order_quantity not in correct format: {order["order_quantity"]}, Required : 0'
                    }

        # Price

        try:
            price = float(order["order_price"])
        except Exception as e:
            self.logger.exception(f"order_price ({order['order_price']}) not Float", extra=self.extra_log_details)
            return {"status": False,
                    "message": f'order_price not in correct format: {order["order_price"]}, Required : 0'
                    }

        # Trigger Price

        try:
            trigger_price = float(order["trigger_price"])
        except Exception as e:
            self.logger.exception(f"trigger_price ({order['trigger_price']}) not Float", extra=self.extra_log_details)
            return {"status": False,
                    "message": f'trigger_price not in correct format: {order["trigger_price"]}, Required : 0'
                    }

        # Disclosed Quantity

        try:
            disclosed_quantity = int(float(order["disclosed_quantity"]))
        except Exception as e:
            self.logger.exception(f"disclosed_quantity ({order['disclosed_quantity']}) not Integer",
                                  extra=self.extra_log_details)
            return {"status": False,
                    "message": f'disclosed_quantity not in correct format: {order["disclosed_quantity"]}, Required : 0'
                    }

        # validity

        if order["validity"].upper() == "DAY":
            dur = self.DURATION_DAY
        elif order["validity"].upper() == "IOC":
            dur = self.DURATION_IOC
        else:
            self.logger.error(f"validity ({order['validity'].upper()}) not in [DAY, IOC]", extra=self.extra_log_details)
            return {"status": False,
                    "message": f'validity not in correct format: {order["validity"]}, Required : [DAY, IOC]'
                    }

        # Current Quantity

        try:
            current_qty = int(float(order_book_row.get("ntQty") or 0))
        except Exception:
            current_qty = 0

        # AMO
        is_amo = (order_book_row.get("ogt") or "").upper() == "AMO"

        params = {
            "trdSym": trading_symbol,
            "exc": exchange,
            "action": action,
            "dur": dur,
            "flQty": 0,
            "ordTyp": order_type,
            "qty": quantity,
            "curQty": current_qty,
            "dscQty": disclosed_quantity,
            "sym": f"{symbol_token}_{exchange}",
            "mktPro": "",
            "lmPrc": price,
            "trgPrc": trigger_price,
            "prdCode": product_type,
            "dtDays": "",
            "nstOID": str(order["broker_order_id"]),
        }

        return {
            "status": True,
            "is_amo": is_amo,
            "params": params,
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

                    message = order_book_response["message"]

                    order_list = message.get("resp", message).get("data", {}).get("ord") or []

                    order_book_df = pd.DataFrame(order_list) if order_list else None

                else:
                    order_book_df = None

            response = await self.modify_order_pre_processing(order, order_book_df)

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

                if response["status"] == False:

                    final_response_list.append(response)

                else:

                    if order_book_attempt == False:

                        order_book_attempt = True

                        order_book_response = await self.order_book()

                        if order_book_response["status"] == True:

                            message = order_book_response["message"]

                            order_list = message.get("resp", message).get("data", {}).get("ord") or []

                            order_book_df = pd.DataFrame(order_list) if order_list else None
                        else:
                            order_book_df = None

                    broker_response = response["message"]
                    data = broker_response.get("resp", broker_response).get("data", {})

                    oid = data.get("oid")
                    if not oid and data.get("ord"):
                        oid = data["ord"][0].get("oid")

                    if oid:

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

                            order_book_row = order_book_df[
                                order_book_df["ordID"] == str(order["broker_order_id"])
                                ].iloc[0]

                            order_price = order_book_row["prc"]
                            trigger_price = order_book_row["trgPrc"]
                            order_quantity = order_book_row["ntQty"]
                            disclosed_quantity = order_book_row["dsQty"]
                            average_traded_price = order_book_row["avgPrc"]
                            traded_quantity = order_book_row["flQty"]

                            try:
                                order_timestamp = datetime.strptime(
                                    f"{order_book_row['ordTim']}+0530", "%d/%m/%Y %H:%M:%S%z"
                                )
                            except Exception:
                                order_timestamp = datetime.now()

                            _order_status = (order_book_row.get("sts") or "").upper()
                            order_status = self.get_order_status(_order_status)

                            remarks = order_book_row.get("rjRsn") or ""

                            _product_type = (order_book_row.get("prdCode") or "").upper()
                            product_type = self.get_product_type(_product_type)

                        final_response_list.append({
                            "status": True,
                            "details": {
                                "broker_order_id": str(order["broker_order_id"]),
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
                                "remarks": remarks,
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
                        "error": str(e),
                    }
                })

        return {
            "client_username": self.client.user.username,
            "response_list": final_response_list,
        }

    async def cancel_order(self, pre_processing_response):

        if pre_processing_response["status"] == False:
            return pre_processing_response

        if pre_processing_response.get("is_amo"):
            endpoint = f"/eq/trade/amo/canceltrade/v1/{self.eq_acc_id}"
        else:
            endpoint = f"/eq/trade/canceltrade/v1/{self.eq_acc_id}"

        return await self._send_request("PUT", endpoint, params=pre_processing_response["params"])

    async def cancel_order_pre_processing(self, order, order_book_df):

        self.logger.info(f"Cancel {order}", extra=self.extra_log_details)

        if "status" in order and order["status"].upper() == "Order Not Cancelled".upper():
            self.logger.exception(f"{order}", extra=self.extra_log_details)
            return {"status": False, "message": order["message"]}

        try:

            order_book_row = order_book_df[order_book_df["ordID"] == str(order["broker_order_id"])].iloc[0]

        except Exception as e:

            self.logger.exception(f"broker_order_id not found in order book -> {order['broker_order_id']}",
                                  extra=self.extra_log_details)
            return {"status": False,
                    "message": f"broker_order_id not found in order book: {order['broker_order_id']}"}

        is_amo = (order_book_row.get("ogt") or "").upper() == "AMO"

        try:

            qty = int(float(order_book_row.get("ntQty") or 0))

        except Exception:
            qty = 0

        params = {
            "nstOID": str(order["broker_order_id"]),
            "trdSym": order_book_row.get("trdSym"),
            "sym": order_book_row.get("sym"),
            "exc": order_book_row.get("exc"),
            "action": order_book_row.get("trsTyp"),
            "ordTyp": order_book_row.get("ordTyp"),
            "qty": qty,
            "prdCode": order_book_row.get("prdCode"),
            "dur": order_book_row.get("dur"),
        }

        return {
            "status": True,
            "is_amo": is_amo,
            "params": params,
        }

    async def order_cancellation_request(self, cancel_list):

        request_list = []
        response_list = []

        order_book_attempt = False
        order_book_df = None

        for order in cancel_list:

            if order_book_attempt == False:

                order_book_attempt = True

                order_book_response = await self.order_book()

                if order_book_response["status"] == True:

                    message = order_book_response["message"]

                    ord_list = message.get("resp", message).get("data", {}).get("ord") or []

                    order_book_df = pd.DataFrame(ord_list) if ord_list else None
                else:
                    order_book_df = None

            response = await self.cancel_order_pre_processing(order, order_book_df)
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

                if not response["status"]:
                    final_response_list.append(response)

                else:

                    broker_response = response["message"]

                    data = broker_response.get("data", {})

                    if data.get("oid"):

                        final_response_list.append({
                            "status": True,
                            "details": {
                                "broker_order_id": str(order["broker_order_id"]),
                                "broker": self.client.broker_name,
                                "order_status": "CANCELLED",
                            }
                        })

                    else:
                        final_response_list.append({"status": False, "message": broker_response})

            except Exception as e:
                self.logger.exception("Exception in Post Order Cancellation Processing", extra=self.extra_log_details)
                final_response_list.append({
                    "status": False,
                    "message": {"input_parameters": order, "response": response, "error": str(e)}
                })

        return {
            "client_username": self.client.user.username,
            "response_list": final_response_list,
        }

    async def common_format_order_book(self):
        self.logger.info(f"Order Book", extra=self.extra_log_details)

        order_book_response = await self.order_book()

        self.logger.info(f"Order Book Response - {order_book_response}", extra=self.extra_log_details)

        if order_book_response["status"] == False:

            empty_response = order_book_response.get("message", "")

            if "ETRD0007" in empty_response or "no orders in your order book" in empty_response.lower():
                return {
                    "status": True,
                    "data": []
                }
            return {
                "status": False,
                "message": empty_response
            }
        broker_response = order_book_response.get("message", {})

        broker_data = broker_response.get("data", {}).get("ord", []) or []

        common_format_list = []

        for row in broker_data:

            symbol_parts = str(row.get("sym")).split("_")

            exchange_token, exchange = symbol_parts[0], symbol_parts[1]

            try:
                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    exchange=exchange,
                    exchange_token=exchange_token,
                )

            except Exception as e:
                self.logger.error(f"{row.get('exc')} and {row.get('sym')} Not Found", extra=self.extra_log_details)
                continue

            _order_status = row.get("sts", "").upper()
            order_status = self.get_order_status(_order_status)

            _product_type = row.get("prdCode", "").upper()
            product_type = self.get_product_type(_product_type)

            _order_type = row.get("ordTyp", "").upper()
            order_type = self.get_order_type(_order_type)

            # AMO flag
            amo = row.get("ogt", "").upper() == self.AMO_FLAG

            # timestamp parse

            entry_time = row.get("ordTim")
            if entry_time and entry_time != "0":
                dt = datetime.strptime(f"{entry_time}+0530", "%d/%m/%Y %H:%M:%S%z")
                order_timestamp = dt.strftime("%Y-%m-%dT%H:%M:%S%z")
            else:
                order_timestamp = ""

            common_format_list.append({
                "order_id": row.get("ordID"),
                "exchange_order_id": row.get("exONo"),
                "status": order_status,
                "remarks": row.get("rjRsn"),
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
                "transaction_type": row.get("trsTyp"),
                "validity": row.get("dur").upper(),
                "product_type": product_type,
                "quantity": str(row.get("ntQty", 0)),
                "disclosed_quantity": str(row.get("dsQty", 0)),
                "order_price": str(row.get("prc", 0)),
                "trigger_price": str(row.get("trgPrc", 0)),
                "average_traded_price": str(row.get("avgPrc", 0)),
                "traded_quantity": str(row.get("flQty", 0)),
            })

        return {
            "status": True,
            "data": common_format_list
        }

    async def common_format_trade_book(self):

        self.logger.info(f"Trade Book", extra=self.extra_log_details)

        trade_book_response = await self.trade_book()

        self.logger.info(f"Trade Book Response - {trade_book_response}", extra=self.extra_log_details)

        if trade_book_response["status"] == False:

            empty_response = trade_book_response.get("message", "")

            if "ETRD0002" in empty_response or "no trades in your trade book" in empty_response.lower():
                return {
                    "status": True,
                    "data": []
                }
            return {
                "status": False,
                "message": empty_response
            }

        broker_response = trade_book_response.get("message", {})

        broker_data = broker_response.get("data", {}).get("trade", []) or []

        common_format_list = []

        for row in broker_data:

            symbol_parts = str(row.get("sym")).split("_")

            exchange_token, exchange = symbol_parts[0], symbol_parts[1]

            try:
                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    exchange=exchange,
                    exchange_token=exchange_token
                )
            except Exception as e:
                self.logger.error(f"{row.get('exc')} and {row.get('sym')} Not Found", extra=self.extra_log_details)
                continue

            _product_type = row.get("prdCode", "").upper()
            product_type = self.get_product_type(_product_type)

            # Parsing Trade Time

            trade_time = f"{row.get('flDt', '')} {row.get('flTim', '')}".strip()
            print("TRADETIME", trade_time)

            if trade_time and trade_time != "0":
                dt = datetime.strptime(f"{trade_time}+0530", "%d-%b-%Y %H:%M:%S%z")
                completed_timestamp = dt.strftime("%Y-%m-%dT%H:%M:%S%z")

            else:
                completed_timestamp = ""

            common_format_list.append({
                "order_id": row.get("ordID"),
                "exchange_order_id": row.get("exONo"),
                "trade_id": row.get("trdID"),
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
                "transaction_type": row.get("trsTyp", "").upper(),
                "product_type": product_type,
                "traded_price": str(row.get("flPrc", 0)),
                "traded_quantity": str(row.get("flQty", 0)),
            })

        return {
            "status": True,
            "data": common_format_list
        }

    async def common_format_position_book(self):

        self.logger.info(f"Position Book", extra=self.extra_log_details)

        position_book_response = await self.position_book()

        self.logger.info(f"Position Book Response- {position_book_response}", extra=self.extra_log_details)

        if position_book_response["status"] == False:

            empty_response = position_book_response.get("message", "")
            if "ETRD0004" in empty_response or "no positions in your account currently" in empty_response.lower():
                return {
                    "status": True,
                    "data": []
                }

            return {
                "status": False,
                "message": empty_response
            }

        broker_response = position_book_response.get("message", {})

        broker_data = broker_response.get("data", {}).get("pos", []) or []

        common_format_list = []

        for row in broker_data:

            symbol_parts = str(row.get("sym")).split("_")
            exchange_token, exchange = symbol_parts[0], symbol_parts[1]

            try:
                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    exchange=exchange,
                    exchange_token=exchange_token
                )

            except Exception as e:
                self.logger.error(f"{row.get('exc')} and {row.get('sym')} Not Found", extra=self.extra_log_details)
                continue

            _product_type = row.get("prdCode", "").upper()
            product_type = self.get_product_type(_product_type)

            buy_quantity = int(row.get("byQty") or 0) + int(row.get("cfByQty") or 0)
            buy_value = float(row.get("byAmt") or 0) + float(row.get("cfByAmt") or 0)
            buy_price = row.get("avgByPrc")

            sell_quantity = int(row.get("slQty") or 0) + int(row.get("cfSlQty") or 0)
            sell_value = float(row.get("slAmt") or 0) + float(row.get("cfSlAmt") or 0)
            sell_price = row.get("avgSlPrc")

            ltp = row.get("ltp", 0)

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

        holding_book_response = await self.holding_book()

        self.logger.info(f"Holding Book Response - {holding_book_response}", extra=self.extra_log_details)

        if holding_book_response["status"] == False:

            empty_response = holding_book_response.get("message", "")

            if "no holdings" in empty_response.lower():
                return {
                    "status": True,
                    "data": []
                }
            return {
                "status": False,
                "message": empty_response
            }

        broker_response = holding_book_response.get("message", {})

        broker_data = broker_response.get("data", {}).get("rmsHdg", []) or []

        common_format_list = []

        # NuvamaWealth broker gives two product blocks(key, product_type).
        product_block = [("cncRmsHdg", "CNC"), ("mtfRmsHdg", "MTF")]

        for row in broker_data:

            try:
                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    exchange=row.get("exc"),
                    eq_isin=row.get("isin")
                )

            except Exception as e:
                self.logger.error(f"{row.get('exc')} | {row.get('isin')} Not Found", extra=self.extra_log_details)
                continue

            last_price = float(row.get("ltp") or 0)
            haircut = int(float(row.get("hairCut") or 0))

            for block_key, product_type in product_block:
                if block_key not in row:
                    continue

                block = row[block_key]

                total_quantity = int(float(block.get("totQty") or 0))

                product_type = self.get_product_type(product_type)

                t1_quantity = int(float(block.get("t1HQty") or 0))
                collateral_quantity = int(float(block.get("clQty") or 0))

                common_format_list.append({
                    "exchange": instrument_master_entry.exchange,
                    "exchange_token": instrument_master_entry.exchange_token,
                    "trading_symbol": instrument_master_entry.exchange_trading_symbol,
                    "isin": instrument_master_entry.eq_isin,
                    "product_type": product_type,
                    "total_quantity": str(total_quantity),
                    "t1_quantity": str(t1_quantity),
                    "collateral_quantity": str(collateral_quantity),
                    "buy_price": "0",
                    "last_price": str(last_price),
                    "haircut": str(haircut)
                })
        return {
            "status": True,
            "data": common_format_list
        }

    async def common_format_margin_statement(self):

        self.logger.info(f"Margin Statement", extra=self.extra_log_details)

        margin_statement_response = await self.margin_statement()

        self.logger.info(f"Margin Statement Response - {margin_statement_response}", extra=self.extra_log_details)

        if margin_statement_response["status"] == False:
            return margin_statement_response

        broker_response = margin_statement_response.get("message", {})
        broker_data = broker_response.get("data", {}) or {}

        if not broker_data:
            return {
                "status": False,
                "message": broker_response
            }

        margin_available = broker_data.get("mrgAvl", {})
        margin_utilised = broker_data.get("mrgUtd", {})

        cash_margin = float(margin_available.get("mrgAvl", 0))
        collateral_value = float(margin_available.get("stkColVal", 0))
        notional_cash = 0
        margin_used = float(margin_utilised.get("mrgUtd", 0))

        total_margin = cash_margin + collateral_value
        available_margin = total_margin - margin_used

        common_format_list = {
            "cash_margin": str(cash_margin),
            "collateral_value": str(collateral_value),
            "notional_cash": str(notional_cash),
            "margin_used": str(margin_used),
            "available_margin": str(available_margin),
            "total_margin": str(total_margin)
        }

        return {
            "status": True,
            "data": common_format_list
        }

    def get_order_status(self, _order_status):
        if "COMPLETE" in _order_status:
            return "COMPLETED"
        elif "CANCEL" in _order_status:
            return "CANCELLED"
        elif "REJECT" in _order_status:
            return "REJECTED"

        return "OPEN"

    def get_product_type(self, _product_type):
        if _product_type == "MIS":
            return "INTRADAY"
        elif _product_type == "MTF":
            return "MARGIN"

        return "DELIVERY"

    def get_order_type(self, _order_type):
        if _order_type == "MARKET":
            return "MARKET"
        elif _order_type == "STOP_LIMIT":
            return "STOPLOSS_LIMIT"
        elif _order_type == "STOP_MARKET":
            return "STOPLOSS_MARKET"

        return "LIMIT"
