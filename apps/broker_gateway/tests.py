import aiohttp
import hashlib
import urllib3
import logging
import asyncio

from asgiref.sync import sync_to_async

from apps.broker_gateway.models import InstrumentMasterModel
from apps.users.models import ClientProfile


class NirmalBangGateway:
    # BROKER_NAME = "NIRMALBANG"

    BASE_URL = "https://app.nirmalbang.trade"

    def __init__(self, client: ClientProfile, log_type="CommonFetchDataService"):
        self.client = client
        self.client_code = self.client.broker_client_code
        self.broker_details_extra_fields = self.client.broker_details_extra_fields

        self.api_secret = self.broker_details_extra_fields.get("api_secret")
        print("API SECRET", self.api_secret)
        self.api_key = self.broker_details_extra_fields.get("api_key")
        print("API KEY", self.api_key)

        # Nirmal Bang uses JSON request/response bodies.

        self.headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        print("HEADERS", self.headers)

        access_token = self.broker_details_extra_fields.get("access_token", "")
        print("ACCESS TOKEN", access_token)

        if access_token:
            self.headers["Authorization"] = f"Bearer {access_token}"

        self.extra_log_details = {
            "helper_name": self.__class__.__name__,
            "broker_client_code": self.client_code,
        }

        self.logger = logging.getLogger(log_type)
        self.logger.info(f"headers - {self.headers}", extra=self.extra_log_details)

    async def _send_request(self, method, endpoint, payload=None, params=None):
        if payload is None:
            payload = {}
        if params is None:
            params = {}

        self.logger.info(f"{method} {endpoint}", extra=self.extra_log_details)
        self.logger.info(f"payload - {payload}", extra=self.extra_log_details)
        self.logger.info(f"params - {params}", extra=self.extra_log_details)

        try:
            async with aiohttp.request(
                    method=method,
                    headers=self.headers,
                    url=f"{self.BASE_URL}{endpoint}",
                    json=payload if method != "GET" else None,
                    params=params if method == "GET" else None,
            ) as response:

                response_text = await response.text()
                print("RESPONSE", response_text)
                self.logger.info(f"response {response_text}", extra=self.extra_log_details)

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
                f"Request Exception: method - {method}, endpoint - {endpoint}, params - {params}, payload - {payload}, error - {e}",
                extra=self.extra_log_details
            )

            return {
                "status": False,
                "message": f"Request Exception: method - {method}, endpoint - {endpoint}, params - {params}, payload - {payload}, error -{e}"

            }

    async def authenticate(self, auth_code, user_id):

        if not self.api_key or not self.client_code or not self.api_secret:
            return {
                "status": False,
                "message": f"API credentials missing for the client {self.client_code}"
            }
        print("CLIENT CODE", self.client_code)
        print("AUTH CODE", auth_code)
        print("API SECRET", self.api_secret)

        checksum = hashlib.sha256(
            f"{user_id}{auth_code}{self.api_secret}".encode("utf-8")
        ).hexdigest()

        print("CHECKSUM", checksum)

        payload = {
            "checkSum": checksum
        }

        response = await self._send_request(method="POST", endpoint="/open-api/od/v1/vendor/getUserDetails",
                                            payload=payload)

        self.logger.info(f"Authentication Response - {response}", extra=self.extra_log_details)

        if response['status'] == False:
            return response

        if response['message'].get("stat") != "Ok":
            return {
                "status": False,
                "message": response["message"]
            }

        # According to NirmalBang official docs, access token is referred to as userSession.

        access_token = response['message'].get("userSession")

        if not access_token:
            return {
                "status": False,
                "message": "userSession not found",
            }

        broker_details = self.broker_details_extra_fields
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

            self.logger.info(f"Order Book Attempt - {attempt}", extra=self.extra_log_details)

            response = await self._send_request("GET", "/open-api/od/v1/orders/book/")

            if response['status'] == True:
                return response
            elif attempt >= total_attempts:
                return response
            else:
                await asyncio.sleep(2)
                continue

        return response

    async def trade_book(self, total_attempts=15):

        attempt = 0

        while attempt < total_attempts:

            attempt += 1

            self.logger.info(f"Trade Book Attempt - {attempt}", extra=self.extra_log_details)

            response = await self._send_request("GET", "/open-api/od/v1/orders/trades/")

            if response["status"] == True:
                return response
            elif attempt >= total_attempts:
                return response
            else:
                await asyncio.sleep(2)
                continue

        return response

    async def position_book(self, total_attempts=15):

        attempt = 0

        while attempt < total_attempts:

            attempt += 1

            self.logger.info(f"Position Book Attempt - {attempt}", extra=self.extra_log_details)

            response = await self._send_request("GET", "")

            if response["status"] == True:
                return response
            elif attempt >= total_attempts:
                return response
            else:
                await asyncio.sleep(2)
                continue

        return response

    async def holding_book(self, total_attempts=15):

        attempt = 0

        while attempt < total_attempts:

            attempt += 1

            self.logger.info(f"Holding Book Attempt - {attempt}", extra=self.extra_log_details)

            response = await self._send_request("GET", "")

            if response["status"] == True:
                return response
            elif attempt >= total_attempts:
                return response
            else:
                await asyncio.sleep(2)
                continue

        return response

    async def margin_statement(self, total_attempts=15):

        attempt = 0

        while attempt < total_attempts:

            attempt += 1

            self.logger.info(f"Margin Statement Attempt - {attempt}", extra=self.extra_log_details)

            response = await self._send_request("GET", "/open-api/od/v1/limits/")

            if response["status"] == True:
                return response
            elif attempt >= total_attempts:
                return response
            else:
                await asyncio.sleep(2)
                continue

        return response

    async def place_order(self):
        pass

    async def place_order_pre_processing(self):
        pass

    async def order_placement_request(self):
        pass

    async def modify_order(self):
        pass

    async def modify_order_pre_processing(self):
        pass

    async def order_modification_request(self):
        pass

    async def cancel_order(self):
        pass

    async def cancel_order_pre_processing(self):
        pass

    async def order_cancellation_request(self):
        pass

    async def common_format_order_book(self):

        self.logger.info(f"Order Book", extra=self.extra_log_details)

        order_book_response = await self.order_book(total_attempts=1)

        self.logger.info(f"Order Book Response - {order_book_response}", extra=self.extra_log_details)

        if order_book_response["status"] == False:
            return order_book_response

        broker_response = order_book_response["message"]

        if not isinstance(broker_response, dict):
            return {
                "status": False,
                "message": "Invalid broker response"
            }
        if broker_response.get("status", "").upper() != "OK":
            return {
                "status": False,
                "message": broker_response.get("message", "Broker API Failed")
            }
        if (broker_response.get("message", "").upper() == "SUCCESS" and broker_response.get("result") is None):

            order_book_list = []

        elif not isinstance(broker_response.get("result"), list):
            return {
                "status": False,
                "message": "Invalid order book data format"
            }
        else:
            order_book_list = broker_response.get("result")

        common_format_list = []

        for row in order_book_list:

            try:

                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    exchange=str(row["exchange"]),
                    symbol=str(row["tradingSymbol"])
                )
            except Exception as e:
                self.logger.error(f"{row['exchange']} - {row['tradingSymbol']} Not Found", extra=self.extra_log_details)
                continue

            order_status = row['status'].upper()

            if 'COMPLETE' in order_status:
                order_status = 'COMPLETED'

            elif 'REJECTED' in order_status:
                order_status = 'REJECTED'

            elif 'CANCELLED' in order_status:
                order_status = 'CANCELLED'

            else:
                order_status = 'OPEN'

    async def common_format_trade_book(self):

        # self.logger.info(f"Order Book", extra=self.extra_log_details)
        #
        # order_book_response = await self.order_book(total_attempts=1)
        #
        # self.logger.info(f"Order Book Response - {order_book_response}", extra=self.extra_log_details)
        #
        # if order_book_response["status"] == False:
        #     return order_book_response
        #
        # else:
        pass

    async def common_format_position_book(self):

        # self.logger.info(f"Order Book", extra=self.extra_log_details)
        #
        # order_book_response = await self.order_book(total_attempts=1)
        #
        # self.logger.info(f"Order Book Response - {order_book_response}", extra=self.extra_log_details)
        #
        # if order_book_response["status"] == False:
        #     return order_book_response
        #
        # else:
        pass

    async def common_format_holding_book(self):

        # self.logger.info(f"Order Book", extra=self.extra_log_details)
        #
        # order_book_response = await self.order_book(total_attempts=1)
        #
        # self.logger.info(f"Order Book Response - {order_book_response}", extra=self.extra_log_details)
        #
        # if order_book_response["status"] == False:
        #     return order_book_response
        #
        # else:
        pass

    async def common_format_margin_statement(self):

        # self.logger.info(f"Order Book", extra=self.extra_log_details)
        #
        # order_book_response = await self.order_book(total_attempts=1)
        #
        # self.logger.info(f"Order Book Response - {order_book_response}", extra=self.extra_log_details)
        #
        # if order_book_response["status"] == False:
        #     return order_book_response
        #
        # else:
        pass

    async def get_profile(self, access_token, total_attempts=3):

        if access_token:

            attempt = 0

            while attempt < total_attempts:
                attempt += 1

                self.headers["Authorization"] = f"Bearer {access_token}"
                response = await self._send_request("GET", "/open-api/od/v1/profile/")




