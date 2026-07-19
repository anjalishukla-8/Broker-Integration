import aiohttp
import asyncio
from asgiref.sync import sync_to_async
from datetime import datetime
import logging
import pandas as pd
import pyotp

from apps.broker_gateway.models import InstrumentMasterModel
from apps.users.models import ClientProfile

from ..utilities.check_ip_v4_address import check_ip_v4_address

# order_type : MARKET | LIMIT | STOPLOSS_LIMIT | STOPLOSS_MARKET

class AngelOneGateway:
    
    base_url = "https://apiconnect.angelone.in/rest"

    # TRANSACTION_TYPE
    TRANSACTION_TYPE_BUY = "BUY"
    TRANSACTION_TYPE_SELL = "SELL"

    # ORDER_TYPE
    ORDER_TYPE_MARKET = "MARKET"
    ORDER_TYPE_LIMIT = "LIMIT"
    ORDER_TYPE_STOPLOSS_MARKET = "STOPLOSS_MARKET"
    ORDER_TYPE_STOPLOSS_LIMIT = "STOPLOSS_LIMIT"

    # PRODUCT_TYPE
    PRODUCT_TYPE_DELIVERY = "DELIVERY"
    PRODUCT_TYPE_CARRYFORWARD = "CARRYFORWARD"
    PRODUCT_TYPE_INTRADAY = "INTRADAY"
    PRODUCT_TYPE_MARGIN = "MARGIN"

    # VALIDITY
    VALIDITY_DAY = 'DAY'
    VALIDITY_IOC = "IOC"

    # VARIETY
    VARIETY_NORMAL = "NORMAL"

    # RATE_LIMIT
    RATE_LIMIT = 10

    # log_type : "AuthenticationService | CommonFetchDataService | OrderPlacementService"
    def __init__(self, client:ClientProfile, log_type = "CommonFetchDataService", instrument_master = None):

        self.client = client
        self.broker_details_extra_fields = self.client.broker_details_extra_fields
        self.instrument_master = instrument_master

        self.proxy_ip = self.broker_details_extra_fields["proxy_ip"]

        if not check_ip_v4_address(self.proxy_ip):

            self.proxy_ip = ''

        else:

            self.proxy_ip = f'http://{self.proxy_ip}:3128'

        self.headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-UserType": "USER",
            "X-SourceID": "WEB",
            "X-ClientLocalIP": "CLIENT_LOCAL_IP",
            "X-ClientPublicIP": "CLIENT_PUBLIC_IP",
            "X-MACAddress": "MAC_ADDRESS",
            "X-PrivateKey": self.broker_details_extra_fields["api_key"]
        }

        if log_type == "AuthenticationService":
            pass

        elif log_type == "OrderPlacementService" or log_type == "CommonFetchDataService":
            self.headers["Authorization"] = f"Bearer {self.broker_details_extra_fields['access_token']}"

        self.extra_log_details = {'helper_name' : self.__class__.__name__, 'broker_client_code' : self.client.broker_client_code}

        self.logger = logging.getLogger(log_type)

        self.logger.info(f'headers - {self.headers}', extra = self.extra_log_details)

    async def _send_request(self, method, endpoint, params = {}):

        self.logger.info(f"{method} {endpoint}", extra = self.extra_log_details)
        self.logger.info(f"payload - {params}", extra = self.extra_log_details)

        try:
            async with aiohttp.request(method = method, headers = self.headers, url = f'{self.base_url}{endpoint}', json = params, proxy = self.proxy_ip) as response:

                self.logger.info(f"response {await response.text()}", extra = self.extra_log_details)

                if response.status == 200:
                    return {
                        'status' : True,
                        'message' : await response.json()
                    }
                
                else:
                    return {
                        'status' : False,
                        'message' : await response.text()
                    }

        except Exception as e:
            
            self.logger.exception(f"Request Exception: method - {method}, endpoint - {endpoint}, params - {params}. error - {e}", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f"Request Exception: method - {method}, endpoint - {endpoint}, params - {params}. error - {e}"
            }

    async def authenticate(self):

        params = {
            "clientcode" : self.client.broker_client_code,
            "password" : self.broker_details_extra_fields["trading_pin"],
            "totp" : pyotp.TOTP(self.broker_details_extra_fields["totp_key"]).now()
        }
        
        authentication_response = await self._send_request('POST', '/auth/angelbroking/user/v1/loginByPassword', params)

        self.logger.info(f"Authentication Response - {authentication_response}", extra = self.extra_log_details)

        if authentication_response["status"] == False:

            return authentication_response
        
        else:

            if not (authentication_response['message']['message'].upper() == 'SUCCESS'):

                return {
                    'status' : False,
                    'message' : authentication_response['message']
                }

            else:
                
                authentication_response = authentication_response['message']['data']

        broker_details_extra_fields = self.client.broker_details_extra_fields
        broker_details_extra_fields["access_token"] = authentication_response["jwtToken"]
        self.client.broker_details_extra_fields = broker_details_extra_fields
        await self.client.asave()

        return {
            "status" : True,
            "message" : "TOKEN GENERATED"
        }
    
    async def order_book(self, total_attempts = 30):

        attempt = 0

        while attempt < total_attempts:

            attempt += 1

            self.logger.info(f"Order Book Attempt - {attempt}", extra = self.extra_log_details)

            response = await self._send_request("GET", "/secure/angelbroking/order/v1/getOrderBook")

            if response["status"] == True:
                return response
            
            elif attempt >= total_attempts:
                return response
            
            else:
                await asyncio.sleep(2)
                continue

        return response
    
    async def trade_book(self, total_attempts = 15):

        attempt = 0

        while attempt < total_attempts:

            attempt += 1

            self.logger.info(f"Trade Book Attempt - {attempt}", extra = self.extra_log_details)

            response = await self._send_request("GET", "/secure/angelbroking/order/v1/getTradeBook")

            if response["status"] == True:
                return response
            
            elif attempt >= total_attempts:
                return response
            
            else:
                await asyncio.sleep(2)
                continue

        return response
    
    async def position_book(self, total_attempts = 15):

        attempt = 0

        while attempt < total_attempts:

            attempt += 1


            self.logger.info(f"Position Book Attempt - {attempt}", extra = self.extra_log_details)

            response = await self._send_request("GET", "/secure/angelbroking/order/v1/getPosition")

            if response["status"] == True:
                return response
            
            elif attempt >= total_attempts:
                return response
            
            else:
                await asyncio.sleep(2)
                continue

        return response

    async def holding_book(self, total_attempts = 15):

        attempt = 0

        while attempt < total_attempts:

            attempt += 1


            self.logger.info(f"Holding Book Attempt - {attempt}", extra = self.extra_log_details)

            response = await self._send_request("GET", "/secure/angelbroking/portfolio/v1/getAllHolding")

            if response["status"] == True:
                return response
            
            elif attempt >= total_attempts:
                return response
            
            else:
                await asyncio.sleep(2)
                continue

        return response

    async def margin_statement(self, total_attempts = 15):

        attempt = 0

        while attempt < total_attempts:

            attempt += 1


            self.logger.info(f"Margin Statement Attempt - {attempt}", extra = self.extra_log_details)

            response = await self._send_request("GET", "/secure/angelbroking/user/v1/getRMS")

            if response["status"] == True:
                return response
            
            elif attempt >= total_attempts:
                return response
            
            else:
                await asyncio.sleep(2)
                continue

        return response

    async def place_order(self, pre_processing_response):
        
        if pre_processing_response["status"] == True:

            params = pre_processing_response["params"]

            return await self._send_request("POST", "/secure/angelbroking/order/v1/placeOrder", params)
        
        else:
            return pre_processing_response

    async def place_order_pre_processing(self, order):
        
        self.logger.info(f"Place {order}", extra = self.extra_log_details)

        if 'status' in order and order['status'].upper() == 'Order Not Placed'.upper():

            self.logger.exception(f"{order}", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : order['message']
            }
        
        symboltoken = order["exchange_token"]
        exchange = order["exchange"]

        instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
            exchange = exchange, 
            exchange_token = symboltoken
        )

        if instrument_master_entry.angel_one_trading_symbol == "ANGELONE":

            self.logger.exception(f"Angel One Trading Symbol Not Found in DB | {symboltoken} | {exchange} | {order['exchange_trading_symbol']}")
            
            return {
                'status' : False,
                'message' : f"angel_one_trading_symbol Not Found in DB | {symboltoken} | {exchange} | {order['exchange_trading_symbol']}"
            }
        
        if order["transaction_type"].upper() in ["B", "BUY"]:
            transactiontype = self.TRANSACTION_TYPE_BUY

        elif order["transaction_type"].upper() in ["S", "SELL"]:
            transactiontype = self.TRANSACTION_TYPE_SELL

        else:

            self.logger.error(f"transaction_type {order['transaction_type']} not in [B, BUY, S, SELL]", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f"transaction_type not in correct format -> Passing : {order['transaction_type'].upper()},  Required : [B, BUY, S, SELL]"
            }
        
        if order["order_type"].upper() == "LIMIT":
            ordertype = self.ORDER_TYPE_LIMIT

        elif order["order_type"].upper() == "STOPLOSS_LIMIT":
            ordertype = self.ORDER_TYPE_STOPLOSS_LIMIT

        else:

            self.logger.error(f"order_type {order['order_type']} not in [LIMIT, STOPLOSS_LIMIT]", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f"order_type not in correct format -> Passing : {order['order_type'].upper()},  Required : [LIMIT, STOPLOSS_LIMIT]"
            }
        
        try:
            quantity = int(float(order['order_quantity']))

        except Exception as e:

            self.logger.exception(f"order_quantity ({order['order_quantity'].upper()}) not Integer", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'order_quantity not in correct format -> Passing : {order["order_quantity"]}, Required : 0'
            }
        
        if order['product_type'].upper() == 'DELIVERY' and order['exchange'].upper() in ['BSE', 'NSE']:
            producttype = self.PRODUCT_TYPE_DELIVERY

        elif order['product_type'].upper() == 'MARGIN' and order['exchange'].upper() in ['BSE', 'NSE']:
            producttype = self.PRODUCT_TYPE_MARGIN

        elif order['product_type'].upper() == 'DELIVERY' and order['exchange'].upper() == 'NFO':
            producttype = self.PRODUCT_TYPE_CARRYFORWARD

        elif order['product_type'].upper() == 'INTRADAY':
            producttype = self.PRODUCT_TYPE_INTRADAY

        else:

            self.logger.error(f"product_type ({order['product_type'].upper()}) not in [DELIVERY, INTRADAY] OR exchange ({order['exchange'].upper()}) not in [NSE, BSE, NFO]", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'product_type and exchange not in correct format -> Passing : ({order["product_type"]}, {order["exchange"]}, Required : [(DELIVERY, INTRADAY), (NSE, BSE, NFO)]'
            }
        
        try:
            price = float(order['order_price'])

        except Exception as e:

            self.logger.exception(f"order_price ({order['order_price'].upper()}) not Float", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'order_price not in correct format -> Passing : {order["order_price"]}, Required : 0'
            }

        try:
            triggerprice = float(order['trigger_price'])

        except Exception as e:

            self.logger.exception(f"trigger_price ({order['trigger_price'].upper()}) not Float", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'trigger_price not in correct format -> Passing : {order["trigger_price"]}, Required : 0'
            }

        try:

            disclosedquantity = int(float(order['disclosed_quantity']))

        except Exception as e:

            self.logger.exception(f"disclosed_quantity ({order['disclosed_quantity'].upper()}) not Integer", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'disclosed_quantity not in correct format -> Passing : {order["disclosed_quantity"]}, Required : 0'
            }

        if order['validity'].upper() == 'DAY':
            duration = self.VALIDITY_DAY

        elif order['validity'].upper() == 'IOC':
            duration = self.VALIDITY_IOC
        else:

            self.logger.error(f"validity ({order['validity'].upper()}) not in [DAY, IOC]", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'validity not in correct format -> Passing : {order["validity"]}, Required : [DAY, IOC]'
            }   

        variety = self.VARIETY_NORMAL

        return {
            'status' : True,
            'params' : {
                'tradingsymbol' : instrument_master_entry.angel_one_trading_symbol,
                'symboltoken' : symboltoken,
                'exchange' : exchange,
                'transactiontype' : transactiontype,
                'ordertype' : ordertype,
                'quantity' : quantity,
                'producttype' : producttype,
                'price' : price,
                'triggerprice' : triggerprice,
                'disclosedquantity' : disclosedquantity,
                'duration' : duration,
                'variety' : variety
            }
        }

    async def order_placement_request(self, order_list):

        request_list = []
        response_list = []

        for order in order_list:

            response = await self.place_order_pre_processing(order)

            request_list.append(self.place_order(response))

        for i in range(0, len(request_list), self.RATE_LIMIT):

            response_list += await(asyncio.gather(*request_list[i : i + self.RATE_LIMIT]))

            await asyncio.sleep(1)

        await asyncio.sleep(2)

        order_book_attempt = False

        final_response_list = []

        for order, response in zip(order_list, response_list):

            self.logger.info(f"Placement Input Parameters - {order}", extra = self.extra_log_details)
            self.logger.info(f"Placement Output Response - {response}", extra = self.extra_log_details)

            try:
                
                if response["status"] == False:
                    final_response_list.append(response)

                elif response["status"] == True:

                    if order_book_attempt == False:

                        order_book_attempt = True
                        
                        order_book_response = await self.order_book()

                        if order_book_response["status"] == True:
                            
                            if order_book_response['message']['message'].upper() == 'SUCCESS' and isinstance(order_book_response['message']['data'], list):
                                order_book_df = pd.DataFrame(order_book_response['message']['data'])

                            else:
                                order_book_df = None

                        else:
                            order_book_df = None

                    broker_response = response["message"]

                    if broker_response["message"].upper() == "SUCCESS":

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

                            order_book_row = order_book_df[(order_book_df["uniqueorderid"].str.fullmatch(f"{broker_response['data']['uniqueorderid']}|{broker_response['data']['orderid']}"))].iloc[0]

                            order_price = order_book_row["price"]
                            trigger_price = order_book_row["triggerprice"]

                            order_quantity = order_book_row["quantity"]
                            disclosed_quantity = order_book_row["disclosedquantity"]

                            average_traded_price = order_book_row["averageprice"]
                            traded_quantity = order_book_row["filledshares"]

                            order_timestamp = datetime.strptime(f"{order_book_row['updatetime']}+0530", '%d-%b-%Y %H:%M:%S%z')

                            order_status = order_book_row["status"].upper()
                            remarks = order_book_row["text"]

                        if 'COMPLETE' in order_status:
                            order_status = 'COMPLETED'

                        elif 'REJECTED' in order_status:
                            order_status = 'REJECTED'

                        elif 'CANCELLED' in order_status:
                            order_status = 'CANCELLED'

                        else:
                            order_status = 'OPEN'

                        final_response_list.append({
                            "status" : True,
                            "details" : {
                                "broker_order_id" : broker_response["data"]["uniqueorderid"],
                                "broker" : self.client.broker_name,
                                "order_price" : order_price,
                                "trigger_price" : trigger_price,
                                "order_quantity" : order_quantity,
                                "disclosed_quantity" : disclosed_quantity,
                                "average_traded_price" : average_traded_price,
                                "traded_quantity" : traded_quantity,
                                "order_timestamp" : order_timestamp,
                                "order_status" : order_status,
                                "remarks" : remarks
                            }
                        })

                    else:

                        final_response_list.append({
                            "status" : False,
                            "message" : broker_response
                        })

                else:

                    final_response_list.append({
                        "status" : False,
                        "message" : {
                            'input_parameters' : order,
                            'response' : response,
                        }
                    })

            except Exception as e:

                self.logger.exception("Exception in Post Order Placement Processing", extra = self.extra_log_details)

                final_response_list.append({
                    'status' : False,
                    'message' : {
                        'input_parameters' : order,
                        'response' : response,
                        'error' : e
                    }
                })

        return {
            "client_username" : self.client.user.username,
            "response_list" : final_response_list
        }

    async def modify_order(self, pre_processing_response):

        if pre_processing_response["status"] == True:
            
            params = pre_processing_response["params"]

            return await self._send_request("POST", "/secure/angelbroking/order/v1/modifyOrder", params)

        else:
            return pre_processing_response

    async def modify_order_pre_processing(self, order, order_book_df):

        self.logger.info(f"Modify {order}", extra = self.extra_log_details)

        if 'status' in order and order['status'].upper() == 'Order Not Modified'.upper():

            self.logger.exception(f"{order}", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : order['message']
            }

        try:
            order_book_row = order_book_df[order_book_df["uniqueorderid"] == order["broker_order_id"]].iloc[0]

        except Exception as e:

            self.logger.exception(f'broker_order_id not found in order_book -> Passing : {order_book_df["broker_order_id"]}', extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'broker_order_id not found in order_book -> Passing : {order["broker_order_id"]}'
            }

        symboltoken = order["exchange_token"]
        exchange = order["exchange"]

        instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
            exchange = exchange, 
            exchange_token = symboltoken
        )

        if instrument_master_entry.angel_one_trading_symbol == "ANGELONE":

            self.logger.exception(f"Angel One Trading Symbol Not Found in DB | {symboltoken} | {exchange} | {order['exchange_trading_symbol']}")
            
            return {
                'status' : False,
                'message' : f"angel_one_trading_symbol Not Found in DB | {symboltoken} | {exchange} | {order['exchange_trading_symbol']}"
            }

        if order["order_type"].upper() == "LIMIT":
            ordertype = self.ORDER_TYPE_LIMIT

        elif order["order_type"].upper() == "STOPLOSS_LIMIT":
            ordertype = self.ORDER_TYPE_STOPLOSS_LIMIT

        else:

            self.logger.error(f"order_type {order['order_type']} not in [LIMIT, STOPLOSS_LIMIT]", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f"order_type not in correct format -> Passing : {order['order_type'].upper()},  Required : [LIMIT, STOPLOSS_LIMIT]"
            }

        try:
            quantity = int(float(order['order_quantity']))

        except Exception as e:

            self.logger.exception(f"order_quantity ({order['order_quantity'].upper()}) not Integer", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'order_quantity not in correct format -> Passing : {order["order_quantity"]}, Required : 0'
            }

        if order['product_type'].upper() == 'DELIVERY' and order['exchange'].upper() in ['BSE', 'NSE']:
            producttype = self.PRODUCT_TYPE_DELIVERY

        elif order['product_type'].upper() == 'MARGIN' and order['exchange'].upper() in ['BSE', 'NSE']:
            producttype = self.PRODUCT_TYPE_MARGIN

        elif order['product_type'].upper() == 'DELIVERY' and order['exchange'].upper() == 'NFO':
            producttype = self.PRODUCT_TYPE_CARRYFORWARD

        elif order['product_type'].upper() == 'INTRADAY':
            producttype = self.PRODUCT_TYPE_INTRADAY

        else:

            self.logger.error(f"product_type ({order['product_type'].upper()}) not in [DELIVERY, INTRADAY] OR exchange ({order['exchange'].upper()}) not in [NSE, BSE, NFO]", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'product_type and exchange not in correct format -> Passing : ({order["product_type"]}, {order["exchange"]}, Required : [(DELIVERY, INTRADAY), (NSE, BSE, NFO)]'
            }

        try:
            price = float(order['order_price'])

        except Exception as e:

            self.logger.exception(f"order_price ({order['order_price'].upper()}) not Float", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'order_price not in correct format -> Passing : {order["order_price"]}, Required : 0'
            }

        try:
            triggerprice = float(order['trigger_price'])

        except Exception as e:

            self.logger.exception(f"trigger_price ({order['trigger_price'].upper()}) not Float", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'trigger_price not in correct format -> Passing : {order["trigger_price"]}, Required : 0'
            }

        try:

            disclosedquantity = int(float(order['disclosed_quantity']))

        except Exception as e:

            self.logger.exception(f"disclosed_quantity ({order['disclosed_quantity'].upper()}) not Integer", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'disclosed_quantity not in correct format -> Passing : {order["disclosed_quantity"]}, Required : 0'
            }

        if order['validity'].upper() == 'DAY':
            duration = self.VALIDITY_DAY
        elif order['validity'].upper() == 'IOC':
            duration = self.VALIDITY_IOC

        else:

            self.logger.error(f"validity ({order['validity'].upper()}) not in [DAY, IOC]", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'validity not in correct format -> Passing : {order["validity"]}, Required : [DAY, IOC]'
            }

        variety = self.VARIETY_NORMAL

        return {
            'status' : True,
            'params' : {
                'orderid' : order_book_row['orderid'],
                'tradingsymbol' : instrument_master_entry.angel_one_trading_symbol,
                'symboltoken' : symboltoken,
                'exchange' : exchange,
                'ordertype' : ordertype,
                'quantity' : quantity,
                'producttype' : producttype,
                'price' : price,
                'triggerprice' : triggerprice,
                'disclosedquantity' : disclosedquantity,
                'duration' : duration,
                'variety' : variety
            }
        }

    async def order_modification_request(self, modify_list):
        
        request_list = []
        response_list = []

        order_book_attempt = False

        for order in modify_list:

            if order_book_attempt == False:

                order_book_attempt = True

                order_book_response = await self.order_book()

                if order_book_response["status"] == True:

                    if order_book_response['message']['message'].upper() == 'SUCCESS' and isinstance(order_book_response['message']['data'], list):
                        order_book_df = pd.DataFrame(order_book_response['message']['data'])

                    else:
                        order_book_df = None

                else:

                    order_book_df = None

            response = await self.modify_order_pre_processing(order, order_book_df)

            request_list.append(self.modify_order(response))

        for i in range(0, len(request_list), self.RATE_LIMIT):

            response_list += await(asyncio.gather(*request_list[i : i + self.RATE_LIMIT]))

            await asyncio.sleep(1)

        await asyncio.sleep(2)

        order_book_attempt = False

        final_response_list = []

        for order, response in zip(modify_list, response_list):

            self.logger.info(f"Modification Input Parameters - {order}", extra = self.extra_log_details)
            self.logger.info(f"Modification Output Response - {response}", extra = self.extra_log_details)

            try:

                if response['status'] == False:
                    
                    final_response_list.append(response)

                elif response['status'] == True:

                    if order_book_attempt == False:

                        order_book_attempt = True
                        
                        order_book_response = await self.order_book()

                        if order_book_response["status"] == True:
                            
                            if order_book_response['message']['message'].upper() == 'SUCCESS' and isinstance(order_book_response['message']['data'], list):
                                order_book_df = pd.DataFrame(order_book_response['message']['data'])

                            else:
                                order_book_df = None

                        else:
                            order_book_df = None

                    broker_response = response["message"]

                    if broker_response["message"].upper() == "SUCCESS":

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

                            order_book_row = order_book_df[(order_book_df["uniqueorderid"] == order["broker_order_id"])].iloc[0]

                            order_price = order_book_row["price"]
                            trigger_price = order_book_row["triggerprice"]

                            order_quantity = order_book_row["quantity"]
                            disclosed_quantity = order_book_row["disclosedquantity"]

                            average_traded_price = order_book_row["averageprice"]
                            traded_quantity = order_book_row["filledshares"]

                            order_timestamp = datetime.strptime(f"{order_book_row['updatetime']}+0530", '%d-%b-%Y %H:%M:%S%z')

                            order_status = order_book_row["status"].upper()
                            remarks = order_book_row["text"]

                            product_type = order_book_row["producttype"].upper()

                            if order_book_row["producttype"].upper() == self.PRODUCT_TYPE_INTRADAY:
                                product_type = 'INTRADAY'

                            elif order_book_row["producttype"].upper() == self.PRODUCT_TYPE_MARGIN:
                                product_type = 'MARGIN'

                            else:
                                product_type = 'DELIVERY'

                        if 'COMPLETE' in order_status:
                            order_status = 'COMPLETED'

                        elif 'REJECTED' in order_status:
                            order_status = 'REJECTED'

                        elif 'CANCELLED' in order_status:
                            order_status = 'CANCELLED'

                        else:
                            order_status = 'OPEN'


                        if 'INTRADAY' in product_type:
                            product_type = 'INTRADAY'

                        elif 'MARGIN' in product_type:
                            product_type = 'MARGIN'

                        else:
                            product_type = 'DELIVERY'

                        final_response_list.append({
                            'status' : True,
                            'details' : {
                                "broker_order_id" : order["broker_order_id"],
                                "broker" : self.client.broker_name,
                                "order_price" : order_price,
                                "trigger_price" : trigger_price,
                                "order_quantity" : order_quantity,
                                "disclosed_quantity" : disclosed_quantity,
                                "average_traded_price" : average_traded_price,
                                "traded_quantity" : traded_quantity,
                                "product_type" : product_type,
                                "order_timestamp" : order_timestamp,
                                "order_status" : order_status,
                                "remarks" : remarks
                            }
                        })

                    else:

                        final_response_list.append({
                            "status" : False,
                            "message" : broker_response
                        })

                else:

                    final_response_list.append({
                        "status" : False,
                        "message" : {
                            'input_parameters' : order,
                            'response' : response,
                        }
                    })

            except Exception as e:

                self.logger.exception("Exception in Post Order Modification Processing", extra = self.extra_log_details)

                final_response_list.append({
                    'status' : False,
                    'message' : {
                        'input_parameters' : order,
                        'response' : response,
                        'error' : str(e)
                    }
                })  

        return {
            "client_username" : self.client.user.username,
            "response_list" : final_response_list
        }

    async def cancel_order(self, pre_processing_response):

        if pre_processing_response["status"] == True:
            
            params = pre_processing_response["params"]

            return await self._send_request("POST", "/secure/angelbroking/order/v1/cancelOrder", params)

        else:
            return pre_processing_response

    async def cancel_order_pre_processing(self, order, order_book_df):

        self.logger.info(f"Cancel {order}", extra = self.extra_log_details)

        if 'status' in order and order['status'].upper() == 'Order Not Cancelled'.upper():

            self.logger.exception(f"{order}", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : order['message']
            }

        if type(order_book_df) == type(None):

            return {
                'status' : False,
                'message' : f'broker_order_id not found in order_book -> Passing : {order["broker_order_id"]}'
            }

        try:
            order_book_row = order_book_df[order_book_df["uniqueorderid"] == order["broker_order_id"]].iloc[0]

        except Exception as e:

            self.logger.exception(f'broker_order_id not fournd in order_book -> Passing : {order["broker_order_id"]}', extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'broker_order_id not fournd in order_book -> Passing : {order["broker_order_id"]}'
            }

        variety = self.VARIETY_NORMAL

        return {
            'status' : True,
            'params' : {
                'orderid' : order_book_row['orderid'],
                'variety' : variety
            }
        }

    async def order_cancellation_request(self, cancel_list):

        request_list = []
        response_list = []

        order_book_attempt = False

        for order in cancel_list:

            if order_book_attempt == False:

                order_book_attempt = True

                order_book_response = await self.order_book()

                if order_book_response["status"] == True:

                    if order_book_response['message']['message'].upper() == 'SUCCESS' and isinstance(order_book_response['message']['data'], list):
                        order_book_df = pd.DataFrame(order_book_response['message']['data'])

                    else:
                        order_book_df = None

                else:

                    order_book_df = None

            response = await self.cancel_order_pre_processing(order, order_book_df)

            request_list.append(self.cancel_order(response))

        for i in range(0, len(request_list), self.RATE_LIMIT):

            response_list += await(asyncio.gather(*request_list[i : i + self.RATE_LIMIT]))

            await asyncio.sleep(1)

        await asyncio.sleep(2)

        final_response_list = []

        for order, response in zip(cancel_list, response_list):

            self.logger.info(f"Cancellation Input Parameters - {order}", extra = self.extra_log_details)
            self.logger.info(f"Cancellation Output Response - {response}", extra = self.extra_log_details)

            try:

                if response['status'] == False:
                    
                    final_response_list.append(response)

                elif response['status'] == True:

                    broker_response = response["message"]

                    if broker_response["message"].upper() == "SUCCESS":

                        final_response_list.append({
                            "status" : True,
                            "details" : {
                                "broker_order_id" : order["broker_order_id"],
                                "broker" : self.client.broker_name,
                                "order_status" : "CANCELLED"
                            }
                        })

                    else:

                        final_response_list.append({
                            "status" : False,
                            "message" : broker_response
                        })

                else:

                    final_response_list.append({
                        "status" : False,
                        "message" : {
                            'input_parameters' : order,
                            'response' : response,
                        }
                    })

            except Exception as e:

                self.logger.exception("Exception in Post Order Cancellation Processing", extra = self.extra_log_details)

                final_response_list.append({
                    'status' : False,
                    'message' : {
                        'input_parameters' : order,
                        'response' : response,
                        'error' : e
                    }
                })

        return {
            "client_username" : self.client.user.username,
            "response_list" : final_response_list
        }

    async def common_format_order_book(self):

        self.logger.info(f"Order Book", extra = self.extra_log_details)

        order_book_response = await self.order_book(total_attempts = 1)

        self.logger.info(f"Order Book Response - {order_book_response}", extra = self.extra_log_details)

        if order_book_response["status"] == False:
            return order_book_response
        
        else:

            if order_book_response['message']['message'].upper() == 'SUCCESS' and order_book_response['message']['data'] == None:

                order_book_list = []

            elif not (order_book_response['message']['message'].upper() == 'SUCCESS' and isinstance(order_book_response['message']['data'], list)):

                return {
                    'status' : False,
                    'message' : order_book_response['message']
                }

            else:

                order_book_list = order_book_response['message']['data']

        common_format_list = []

        for row in order_book_list:

            try:

                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    exchange = str(row['exchange']),
                    exchange_token = str(row['symboltoken'])
                )

            except Exception as e:

                self.logger.error(f'{row["exchange"]} - {row["symboltoken"]} Not Found', extra = self.extra_log_details)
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

           # Parsing Angel LastUpdateDateTime
            order_timestamp = datetime.strptime(f"{row['updatetime']}+0530", '%d-%b-%Y %H:%M:%S%z')

            if row["ordertype"] == self.ORDER_TYPE_MARKET:
                order_type = "MARKET"

            elif row["ordertype"] == self.ORDER_TYPE_LIMIT:
                order_type = "LIMIT"

            elif row["ordertype"] == self.ORDER_TYPE_STOPLOSS_MARKET:
                order_type = "STOPLOSS_MARKET"

            elif row["ordertype"] == self.ORDER_TYPE_STOPLOSS_LIMIT:
                order_type = "STOPLOSS_LIMIT"

            else:
                order_type = "LIMIT"

            if row['producttype'] == self.PRODUCT_TYPE_INTRADAY:
                product_type = 'INTRADAY'

            elif row['producttype'] == self.PRODUCT_TYPE_MARGIN:
                product_type = 'MARGIN'

            else:
                product_type = 'DELIVERY'

            common_format_list.append({
                "order_id": row['uniqueorderid'],
                "exchange_order_id": row['orderid'],
                "status": order_status,
                "remarks": row['text'].upper(),
                "order_timestamp": order_timestamp.strftime('%Y-%m-%dT%H:%M:%S%z'),
                "exchange_timestamp": order_timestamp.strftime('%Y-%m-%dT%H:%M:%S%z'),
                "amo": False,
                "exchange": instrument_master_entry.exchange,
                "exchange_token": instrument_master_entry.exchange_token,
                "trading_symbol": instrument_master_entry.exchange_trading_symbol,
                "symbol": instrument_master_entry.symbol,
                "instrument_type": instrument_master_entry.instrument_type,
                "strike_price": instrument_master_entry.strike_price,
                "option_type": instrument_master_entry.option_type,
                "expiry_date": instrument_master_entry.expiry_date.strftime("%Y-%m-%d"),
                "order_type": order_type,
                "transaction_type": row['transactiontype'].upper(),
                "validity": row['duration'].upper(),
                "product_type": product_type,
                "quantity": str(row['quantity']),
                "disclosed_quantity": str(row['disclosedquantity']),
                "order_price": str(row['price']),
                "trigger_price": str(row["triggerprice"]),
                "average_traded_price": str(row['averageprice']),
                "traded_quantity": str(row['filledshares']),
            })

        return {
            "status" : True,
            "data" : common_format_list
        }
    
    async def common_format_trade_book(self):

        self.logger.info(f"Trade Book", extra = self.extra_log_details)

        trade_book_response = await self.trade_book(total_attempts = 1)

        self.logger.info(f"Trade Book Response - {trade_book_response}", extra = self.extra_log_details)

        if trade_book_response["status"] == False:
            return trade_book_response
        
        else:

            if trade_book_response['message']['message'].upper() == 'SUCCESS' and trade_book_response['message']['data'] == None:

                trade_book_list = []

            elif not (trade_book_response['message']['message'].upper() == 'SUCCESS' and isinstance(trade_book_response['message']['data'], list)):

                return {
                    'status' : False,
                    'message' : trade_book_response['message']
                }

            else:

                trade_book_list = trade_book_response['message']['data']

        common_format_list = []

        for row in trade_book_list:

            try:

                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    exchange = str(row['exchange']),
                    angel_one_trading_symbol = str(row['tradingsymbol'])
                )

            except Exception as e:

                self.logger.error(f'{row["exchange"]} - {row["tradingsymbol"]} Not Found', extra = self.extra_log_details)
                continue

            if row['producttype'] == self.PRODUCT_TYPE_INTRADAY:
                product_type = 'INTRADAY'

            elif row['producttype'] == self.PRODUCT_TYPE_MARGIN:
                product_type = 'MARGIN'

            else:
                product_type = 'DELIVERY'

            completed_timestamp = datetime.strptime(f"{datetime.now().strftime('%d-%b-%Y')} {row['filltime']}+0530", '%d-%b-%Y %H:%M:%S%z')

            common_format_list.append({
                "order_id": row['orderid'],
                "exchange_order_id": row['orderid'],
                "trade_id": row['fillid'],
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
                "transaction_type": row['transactiontype'].upper(),
                "product_type": product_type,
                "traded_price": str(row['fillprice']),
                "traded_quantity": str(row['fillsize']),
            })

        return {
            'status' : True,
            'data' : common_format_list
        }

    async def common_format_position_book(self):

        self.logger.info(f"Position Book", extra = self.extra_log_details)

        position_book_response = await self.position_book(total_attempts = 1)

        self.logger.info(f"Position Book Response - {position_book_response}", extra = self.extra_log_details)

        if position_book_response["status"] == False:
            return position_book_response
        
        else:

            if position_book_response["message"]["message"].upper() == "SUCCESS" and position_book_response["message"]["data"] == None:

                position_book_list = []

            elif not (position_book_response["message"]["message"].upper() == "SUCCESS" and isinstance(position_book_response["message"]["data"], list)):

                return {
                    "status" : False,
                    "message" : position_book_response["message"]
                }

            else:

                position_book_list = position_book_response["message"]["data"]

        common_format_list = []

        for row in position_book_list:

            try:

                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    exchange = str(row["exchange"]),
                    angel_one_trading_symbol = str(row["tradingsymbol"])
                )

            except Exception as e:

                self.logger.error(f'{row["exchange"]} - {row["tradingsymbol"]} Not Found', extra = self.extra_log_details)
                continue

            if row["producttype"] == self.PRODUCT_TYPE_INTRADAY:
                product_type = "INTRADAY"

            elif row["producttype"] == self.PRODUCT_TYPE_MARGIN:
                product_type = "MARGIN"

            else:
                product_type = "DELIVERY"

            buy_quantity = int(row["cfbuyqty"]) + int(row["buyqty"])
            buy_price = float(row["totalbuyavgprice"])
            buy_value = float(row["totalbuyvalue"])

            sell_quantity = int(row["cfsellqty"]) + int(row["sellqty"])
            sell_price = float(row["totalsellavgprice"])
            sell_value = float(row["totalsellvalue"])

            last_price = float(row["ltp"])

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
            'status' : True,
            'data' : common_format_list
        }
    
    async def common_format_holding_book(self):

        self.logger.info(f"Holding Book", extra = self.extra_log_details)

        holding_book_response = await self.holding_book(total_attempts = 1)

        self.logger.info(f"Holding Book Response - {holding_book_response}", extra = self.extra_log_details)

        if holding_book_response["status"] == False:
            return holding_book_response
        
        else:

            if holding_book_response["message"]["message"].upper() == "SUCCESS" and holding_book_response["message"]["data"] == None:

                holding_book_list = []

            elif not (holding_book_response["message"]["message"].upper() == "SUCCESS" and isinstance(holding_book_response["message"]["data"]["holdings"], list)):

                return {
                    "status" : False,
                    "message" : holding_book_response["message"]
                }

            else:

                holding_book_list = holding_book_response["message"]["data"]["holdings"]

        common_format_list = []

        for row in holding_book_list:

            try:
                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    exchange = row["exchange"],
                    eq_isin = row["isin"]
                )

            except Exception as e:

                self.logger.error(f'{row["exchange"]} | {row["isin"]} - {row["tradingsymbol"]} Not Found', extra = self.extra_log_details)
                continue

            if row["product"] == self.PRODUCT_TYPE_INTRADAY:
                product_type = "INTRADAY"

            elif row["product"] == self.PRODUCT_TYPE_MARGIN:
                product_type = "MARGIN"

            else:
                product_type = "DELIVERY"

            total_quantity = int(row["quantity"])

            t1_quantity = int(row["t1quantity"])

            collateral_quantity = row["collateralquantity"]

            if collateral_quantity == None:
                collateral_quantity = 0

            else:
                collateral_quantity = int(collateral_quantity)

            buy_price = float(row["averageprice"])

            last_price = float(row["ltp"])

            haircut = int(row["haircut"])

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
            'status' : True,
            'data' : common_format_list
        }
    
    async def common_format_margin_statement(self):

        self.logger.info(f"Margin Statement", extra = self.extra_log_details)

        margin_statement_response = await self.margin_statement(total_attempts = 1)

        self.logger.info(f"Margin Statement Response - {margin_statement_response}", extra = self.extra_log_details)

        if margin_statement_response["status"] == False:
            return margin_statement_response
        
        else:

            if not (margin_statement_response["message"]["message"].upper() == "SUCCESS" ):

                return {
                    "status" : False,
                    "message" : margin_statement_response["message"]
                }

            else:

                margin_statement_response = margin_statement_response["message"]["data"]

        collateral_value = float(margin_statement_response['collateral'])
        notional_cash = 0
        margin_used = float(margin_statement_response['utiliseddebits']) + float(margin_statement_response['availablelimitmargin'])
        available_margin = float(margin_statement_response['net'])

        total_margin = available_margin + margin_used
        cash_margin = total_margin - collateral_value

        common_format = {
            'cash_margin' : str(cash_margin),
            'collateral_value' : str(collateral_value),
            'notional_cash' : str(notional_cash),
            'margin_used' : str(margin_used),
            'available_margin' : str(available_margin),
            'total_margin' : str(total_margin)
        }

        return {
            'status' : True,
            'data' : common_format
        }

    async def get_profile(self, access_token, total_attempts=5):
        if access_token:
            attempt = 0

            while attempt < total_attempts:
                attempt += 1
                self.headers["Authorization"] = f"Bearer {access_token}"
                # params = ''
                response = await self._send_request('GET', '/secure/angelbroking/user/v1/getProfile')

                if response["status"] == True:
                    return response

                elif attempt >= total_attempts:
                    return response

                else:
                    await asyncio.sleep(2)
                    continue
            return response
        else:
            return {
                'status': False,
                'message': "Please provide an access token"
            }

