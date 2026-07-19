import asyncio
import hashlib
import logging
from datetime import datetime

import aiohttp
from apps.broker_gateway.broker_constants import instrument_file_parent_path, zerodha_instrument_master_file_path
from asgiref.sync import sync_to_async

from apps.broker_gateway.models import InstrumentMasterModel
from apps.users.models import ClientProfile



class ZerodhaGateway:
    BROKER_NAME = "ZERODHA"
    REQUEST_TIMEOUT = 10
    RATE_LIMIT = 10

    # Zerodha product types (KiteConnect naming)
    PRODUCT_CNC = "CNC"  # Equity delivery
    PRODUCT_MIS = "MIS"  # Intraday
    PRODUCT_NRML = "NRML"  # F&O carryforward
    PRODUCT_MTF = "MTF"  # Margin Trading Facility

    # Zerodha order types (KiteConnect naming)
    ORDER_MARKET = "MARKET"
    ORDER_LIMIT = "LIMIT"
    ORDER_SL = "SL"  # Stoploss limit
    ORDER_SL_M = "SL-M"  # Stoploss market

    # Zerodha order statuses
    STATUS_COMPLETE = "COMPLETE"
    STATUS_CANCELLED = "CANCELLED"
    STATUS_REJECTED = "REJECTED"
    STATUS_OPEN = "OPEN"

    PRODUCT_TYPE_MAP = {
        "MIS": "INTRADAY",
        "CNC": "DELIVERY",
        "NRML": "DELIVERY",
        "MTF": "MARGIN",
    }
    ORDER_TYPE_MAP = {
        "MARKET": "MARKET",
        "LIMIT": "LIMIT",
        "SL": "STOPLOSS_LIMIT",
        "SL-M": "STOPLOSS_MARKET",
    }

    def __init__(self, client: ClientProfile, log_type="CommonFetchDataService", instrument_master=None):

        self.client = client
        self.broker_details_extra_fields = self.client.broker_details_extra_fields
        self.client_code = self.client.broker_client_code
        self.instrument_master = instrument_master

        api_key = self.broker_details_extra_fields.get("api_key", "")

        # Zerodha uses form-encoded bodies, not JSON
        self.headers = {
            "X-Kite-Version": "3",
            "Content-Type": "application/x-www-form-urlencoded",
        }

        if log_type == "AuthenticationService":
            self.headers["Authorization"] = f"token {api_key}:"
        else:
            access_token = self.broker_details_extra_fields.get("access_token", "")
            self.headers["Authorization"] = f"token {api_key}:{access_token}"

        self.extra_log_details = {
            "helper_name": self.__class__.__name__,
            "broker_client_code": self.client_code
        }

        self.logger = logging.getLogger(log_type)
        self.logger.info(f"headers - {self.headers}", extra=self.extra_log_details)

    async def _send_request(self, method, endpoint, params=None):

        if params is None:
            params = {}

        self.logger.info(f"{method} {endpoint}", extra=self.extra_log_details)
        self.logger.info(f"payload - {params}", extra=self.extra_log_details)

        try:
            async with aiohttp.request(
                    method=method,
                    headers=self.headers,
                    url=f"https://api.kite.trade{endpoint}",
                    data=params if method != "GET" else None,
                    params=params if method == "GET" else None
            ) as response:

                response_text = await response.text()
                self.logger.info(f"response {response_text}", extra=self.extra_log_details)
                print("GETTING RESPONSE", response.status)
                if response.status == 200:
                    return {
                        "status": True,
                        "message": await response.json()
                    }
                else:
                    return {
                        "status": False,
                        "message": response_text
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

    async def authenticate(self, request_token):
        api_key = self.broker_details_extra_fields.get("api_key")
        api_secret = self.broker_details_extra_fields.get("api_secret")

        if not api_key or not api_secret:
            return {
                "status": False,
                "message": f"API credentials missing for client {self.client_code}"
            }

        # Zerodha checksum: sha256(api_key + request_token + api_secret)
        checksum = hashlib.sha256(
            f"{api_key}{request_token}{api_secret}".encode("utf-8")
        ).hexdigest()

        params = {
            "api_key": api_key,
            "request_token": request_token,
            "checksum": checksum
        }

        response = await self._send_request("POST", "/session/token", params)

        self.logger.info(f"Authentication Response - {response}", extra=self.extra_log_details)

        if response["status"] == False:
            return response

        if response["message"].get("status") != "success":
            return {
                "status": False,
                "message": response["message"]
            }

        access_token = response["message"].get("data", {}).get("access_token")
        print("Access Token", access_token)
        if not access_token:
            return {
                "status": False,
                "message": response["message"]
            }

        broker_details = self.client.broker_details_extra_fields
        broker_details["access_token"] = access_token
        self.client.broker_details_extra_fields = broker_details
        await self.client.asave()

        return {
            "status": True,
            "message": "TOKEN GENERATED"
        }

    async def order_book(self, total_attempts=15):
        attempt = 0
        while attempt < total_attempts:
            attempt += 1
            self.logger.info(f"Order Book Attempt {attempt}", extra=self.extra_log_details)
            order_book_response = await self._send_request("GET", "/orders")

            if order_book_response['status'] == True:
                return order_book_response
            elif attempt >= total_attempts:
                return order_book_response
            else:
                await asyncio.sleep(2)

        return {'status': False, "message": "Something went wrong in Order Book Api Call"}

    async def trade_book(self, total_attempts=15):
        attempt = 0
        while attempt < total_attempts:
            attempt += 1
            self.logger.info(f"Trade Book Attempt {attempt}", extra=self.extra_log_details)
            trade_book_response = await self._send_request("GET", "/trades")

            if trade_book_response['status'] == True:
                return trade_book_response
            elif attempt >= total_attempts:
                return trade_book_response
            else:
                await asyncio.sleep(2)

        return {"status": False, "message": "Something went wrong in Trade Book"}

    async def position_book(self, total_attempts=15):
        attempt = 0
        while attempt < total_attempts:
            attempt += 1
            self.logger.info(f"Position Book Attempt {attempt}", extra=self.extra_log_details)
            position_book_response = await self._send_request("GET", "/portfolio/positions")

            if position_book_response['status'] == True:
                return position_book_response
            elif attempt >= total_attempts:
                return position_book_response
            else:
                await asyncio.sleep(2)

        return {"status": False, "message": "Something went wrong in Position Book"}

    async def holding_book(self, total_attempts=15):
        attempt = 0
        while attempt < total_attempts:
            attempt += 1
            self.logger.info(f"Holding Book Attempt {attempt}", extra=self.extra_log_details)
            holding_book_response = await self._send_request("GET", "/portfolio/holdings")

            if holding_book_response['status'] == True:
                return holding_book_response
            elif attempt >= total_attempts:
                return holding_book_response
            else:
                await asyncio.sleep(2)

        return {"status": False, "message": "Something went wrong in Holding Book"}

    async def margin_statement(self, total_attempts=15):
        attempt = 0
        while attempt < total_attempts:
            attempt += 1
            self.logger.info(f"Margin Statement Attempt {attempt}", extra=self.extra_log_details)
            margin_statement_book_response = await self._send_request("GET", "/user/margins")

            if margin_statement_book_response['status'] == True:
                return margin_statement_book_response
            elif attempt >= total_attempts:
                return margin_statement_book_response
            else:
                await asyncio.sleep(2)

        return {"status": False, "message": "Something went wrong in Margin Statement"}

    async def common_format_order_book(self):

        self.logger.info("Order Book", extra=self.extra_log_details)

        formatted_order_book = await self.order_book(total_attempts=1)

        self.logger.info(f"Formatted Order Book {formatted_order_book}", extra=self.extra_log_details)

        print("FORMATTED ORDER BOOK", formatted_order_book)

        if formatted_order_book['status'] == False:
            return formatted_order_book

        kite_data = formatted_order_book['message']

        print("KITE DATA IN ORDER BOOK", kite_data)

        if not (kite_data.get('status') == 'success' and isinstance(kite_data.get('data'), list)):
            return {"status": False, "message": kite_data}

        common_format_list = []

        for row in kite_data.get("data", []):

            try:
                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    zerodha_instrument_token=str(row["instrument_token"]), exchange=str(row["exchange"])
                )

            except Exception as e:
                self.logger.error(
                    f"{row['exchange']} - {row['instrument_token']} Not Found",
                    extra=self.extra_log_details
                )
                continue

            raw_status = row["status"].upper()

            if raw_status == self.STATUS_COMPLETE:
                order_status = "COMPLETED"
            elif raw_status == self.STATUS_REJECTED:
                order_status = "REJECTED"
            elif raw_status == self.STATUS_CANCELLED:
                order_status = "CANCELLED"
            else:
                order_status = "OPEN"

            print("RAW STATUS IN ORDER BOOK", raw_status)

            order_timestamp = datetime.strptime(
                f"{row['order_timestamp']}+0530", '%Y-%m-%d %H:%M:%S%z')

            print("ORDER TIMESTAMP IN ORDER BOOK", order_timestamp)

            if row.get("exchange_update_timestamp"):
                exchange_timestamp = datetime.strptime(
                    f"{row['exchange_update_timestamp']}+0530", '%Y-%m-%d %H:%M:%S%z'
                )
                print("EXCHANGE TIMESTAMP IN ORDER BOOK", exchange_timestamp)

            else:
                exchange_timestamp = order_timestamp

                print(" ELSE BLOCK EXCHANGE TIMESTAMP IN ORDER BOOK", exchange_timestamp)

            order_type = self.order_type(row["order_type"])

            print("ORDER TYPE IN ORDER BOOK", order_type)

            product_type = self.product_type(row["product"])

            print("PRODUCT TYPE IN ORDER BOOK", product_type)

            common_format_list.append({
                "order_id": row["order_id"],
                "exchange_order_id": row.get("exchange_order_id") or "",
                "status": order_status,
                "remarks": row.get("status_message") or "",
                "order_timestamp": order_timestamp.strftime('%Y-%m-%dT%H:%M:%S%z'),
                "exchange_timestamp": exchange_timestamp.strftime('%Y-%m-%dT%H:%M:%S%z'),
                "amo": row.get("variety") == "amo",
                "exchange": instrument_master_entry.exchange,
                "exchange_token": instrument_master_entry.exchange_token,
                "trading_symbol": instrument_master_entry.exchange_trading_symbol,
                "symbol": instrument_master_entry.symbol,
                "instrument_type": instrument_master_entry.instrument_type,
                "strike_price": instrument_master_entry.strike_price,
                "option_type": instrument_master_entry.option_type,
                "expiry_date": instrument_master_entry.expiry_date.strftime("%Y-%m-%d"),
                "order_type": order_type,
                "transaction_type": row["transaction_type"].upper(),
                "validity": row["validity"].upper(),
                "product_type": product_type,
                "quantity": str(row["quantity"]),
                "disclosed_quantity": str(row["disclosed_quantity"]),
                "order_price": str(row["price"]),
                "trigger_price": str(row["trigger_price"]),
                "average_traded_price": str(row["average_price"]),
                "traded_quantity": str(row["filled_quantity"]),
            })

        print("COMMON FORMAT ORDER LIST", common_format_list)

        return {
            "status": True,
            "data": common_format_list
        }

    async def common_format_trade_book(self):

        self.logger.info("Trade Book", extra=self.extra_log_details)

        formatted_trade_book = await self.trade_book(total_attempts=1)
        self.logger.info(f"Formatted Trade Book {formatted_trade_book}", extra=self.extra_log_details)

        print("FORMATTED TRADE BOOK", formatted_trade_book)

        if formatted_trade_book['status'] == False:
            return formatted_trade_book

        kite_data = formatted_trade_book['message']

        print("KITE DATA IN TRADE BOOK", kite_data)

        if not (kite_data.get('status') == 'success' and isinstance(kite_data.get('data'), list)):
            return {"status": False, "message": kite_data}

        common_format_list = []

        for row in kite_data["data"]:

            try:
                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    zerodha_instrument_token=str(row["instrument_token"]), exchange=row['exchange']
                )

            except Exception as e:
                self.logger.error(
                    f"{row['exchange']} - {row['instrument_token']} Not Found",
                    extra=self.extra_log_details
                )
                continue

            completed_timestamp = datetime.strptime(
                f"{row['fill_timestamp']}+0530", '%Y-%m-%d %H:%M:%S%z'
            )

            exchange_timestamp = datetime.strptime(
                f"{row['exchange_timestamp']}+0530", '%Y-%m-%d %H:%M:%S%z'
            )

            product_type = self.product_type(row["product"])

            common_format_list.append({
                "order_id": row["order_id"],
                "exchange_order_id": row["exchange_order_id"],
                "trade_id": row["trade_id"],
                "completed_timestamp": completed_timestamp.strftime('%Y-%m-%dT%H:%M:%S%z'),
                "exchange_timestamp": exchange_timestamp.strftime('%Y-%m-%dT%H:%M:%S%z'),
                "exchange": instrument_master_entry.exchange,
                "exchange_token": instrument_master_entry.exchange_token,
                "trading_symbol": instrument_master_entry.exchange_trading_symbol,
                "symbol": instrument_master_entry.symbol,
                "instrument_type": instrument_master_entry.instrument_type,
                "strike_price": instrument_master_entry.strike_price,
                "option_type": instrument_master_entry.option_type,
                "expiry_date": instrument_master_entry.expiry_date.strftime("%Y-%m-%d"),
                "transaction_type": row["transaction_type"].upper(),
                "product_type": product_type,
                "traded_price": str(row["average_price"]),
                "traded_quantity": str(row["quantity"]),
            })

        print("COMMON FORMAT TRADE LIST", common_format_list)

        return {
            "status": True,
            "data": common_format_list
        }

    async def common_format_position_book(self):

        self.logger.info("Position Book", extra=self.extra_log_details)

        formatted_position_book = await self.position_book(total_attempts=1)
        self.logger.info(f"Formatted Position Book {formatted_position_book}", extra=self.extra_log_details)

        print("FORMATTED POSITION BOOK", formatted_position_book)

        if formatted_position_book['status'] == False:
            return formatted_position_book

        kite_data = formatted_position_book['message']

        print("KITE DATA IN POSITION BOOK", kite_data)

        if kite_data.get("status") == "success" and kite_data.get("data", {}).get("net") is None:
            return {
                "status": True,
                "data": []
            }

        if not (kite_data.get("status") == "success" and isinstance(kite_data.get("data", {}).get("net"), list)):
            return {
                "status": False,
                "message": kite_data
            }

        common_format_list = []

        for row in kite_data["data"]['net']:
            try:
                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    zerodha_instrument_token=str(row["instrument_token"]), exchange=row['exchange']
                )
            except Exception as e:
                self.logger.error(
                    f"{row['exchange']} - {row['instrument_token']} Not Found",
                    extra=self.extra_log_details
                )
                continue

            product_type = self.product_type(row["product"])

            buy_quantity = int(row["buy_quantity"])
            buy_price = float(row["buy_price"])
            buy_value = float(row["buy_value"])

            sell_quantity = int(row["sell_quantity"])
            sell_price = float(row["sell_price"])
            sell_value = float(row["sell_value"])

            last_price = float(row["last_price"])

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

        print("COMMON FORMAT POSITION LIST", common_format_list)

        return {
            "status": True,
            "data": common_format_list
        }

    async def common_format_holding_book(self):

        self.logger.info("Holding Book", extra=self.extra_log_details)

        formatted_holding_book = await self.holding_book(total_attempts=1)
        self.logger.info(f"Formatted Holding Book {formatted_holding_book}", extra=self.extra_log_details)

        print("FORMATTED HOLDING BOOK", formatted_holding_book)

        if formatted_holding_book['status'] == False:
            return formatted_holding_book

        kite_data = formatted_holding_book['message']

        print("KITE DATA IN HOLDING BOOK", kite_data)

        if kite_data.get("status") == "success" and kite_data.get("data") is None:
            return {
                "status": True,
                "data": []
            }
        if not (kite_data.get("status") == "success" and isinstance(kite_data.get("data"), list)):
            return {
                "status": False,
                "message": kite_data
            }

        common_format_list = []

        for row in kite_data["data"]:

            try:
                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    exchange=row['exchange'],
                    zerodha_instrument_token=str(row['instrument_token'])
                )
            except Exception as e:
                self.logger.error(
                    f'{row["exchange"]} - {row["instrument_token"]} Not Found',
                    extra=self.extra_log_details
                )
                continue

            total_quantity = int(row['quantity'])
            t1_quantity = int(row['t1_quantity'])

            collateral_quantity = int(row.get("collateral_quantity") or 0)

            buy_price = float(row['average_price'])
            last_price = float(row['last_price'])

            product_type = self.product_type(row["product"])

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
                "haircut": "0"
            })
        print("COMMON FORMAT HOLDING LIST", common_format_list)

        return {
            "status": True,
            "data": common_format_list
        }

    async def common_format_margin_statement(self):

        self.logger.info("Margin Book", extra=self.extra_log_details)

        formatted_margin_statement = await self.margin_statement(total_attempts=1)

        self.logger.info(f"Formatted Margin Statement {formatted_margin_statement}", extra=self.extra_log_details)

        print("FORMATTED MARGIN BOOK", formatted_margin_statement)

        if formatted_margin_statement['status'] == False:
            return formatted_margin_statement

        else:
            kite_data = formatted_margin_statement['message']

            print("KITE DATA IN MARGIN BOOK", kite_data)

        if kite_data.get("status", "").lower() != "success":
            return {
                "status": False,
                "message": kite_data
            }

        margin_data = kite_data.get("data", {})
        equity_data = margin_data.get("equity", {})

        available_margin_data = equity_data.get("available", {})
        utilised_margin_data = equity_data.get("utilised", {})

        collateral_value = float(available_margin_data.get("collateral", 0))
        notional_cash = float(available_margin_data.get("opening_balance", 0))

        margin_used = float(utilised_margin_data.get("debits", 0))

        available_margin = float(equity_data.get("net", 0))

        total_margin = available_margin + margin_used
        cash_margin = total_margin - collateral_value

        common_format_margin = {
            'cash_margin': str(cash_margin),
            'collateral_value': str(collateral_value),
            'notional_cash': str(notional_cash),
            'margin_used': str(margin_used),
            'available_margin': str(available_margin),
            'total_margin': str(total_margin)
        }

        print("COMMON FORMAT MARGIN STATEMENT", common_format_margin)

        return {
            "status": True,
            "data": common_format_margin
        }

    def product_type(self, kite_product):
        return self.PRODUCT_TYPE_MAP.get(kite_product, "DELIVERY")

    def order_type(self, kite_order_type):
        return self.ORDER_TYPE_MAP.get(kite_order_type, "LIMIT")

    async def get_user_profile(self,  total_attempts=5):
        attempt = 0

        while attempt < total_attempts:
            attempt += 1

            response = await self._send_request('GET', "/user/profile")

            if response["status"] == True:
                return response
            elif attempt >= total_attempts:
                return response
            else:
                await asyncio.sleep(1)

        return None
