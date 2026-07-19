import aiohttp
import asyncio
from asgiref.sync import sync_to_async
from datetime import datetime
import logging
import pandas as pd

from apps.broker_gateway.models import InstrumentMasterModel
from apps.users.models import ClientProfile

from ..utilities.check_ip_v4_address import check_ip_v4_address

class SymphonyGateway:

    # EXCHANGE_SEGMENT
    EXCHANGE_SEGMENT_BSECM = "BSECM"
    EXCHANGE_SEGMENT_NSECM = "NSECM"
    EXCHANGE_SEGMENT_NSEFO = "NSEFO"

    # IS_AMO
    IS_AMO_TRUE = True
    IS_AMO_FALSE = False

    # ORDER_TYPE
    ORDER_TYPE_LIMIT = "Limit"
    ORDER_TYPE_STOP_LIMIT = "StopLimit"
    ORDER_TYPE_MARKET = "Market"
    ORDER_TYPE_STOP_MARKET = "StopMarket"

    # ProductType
    PRODUCT_TYPE_CNC = 'CNC'
    PRODUCT_TYPE_NRML = 'NRML'
    PRODUCT_TYPE_MIS = 'MIS'

    # TRANSACTION_TYPE
    TRANSACTION_TYPE_BUY = 'BUY'
    TRANSACTION_TYPE_SELL = 'SELL'
    
    # VALIDITY
    VALIDITY_DAY = "DAY"
    VALIDITY_IOC = "IOC"

    # RATE_LIMIT
    RATE_LIMIT = 10

    # log_type : "AuthenticationService | CommonFetchDataService | OrderPlacementService"
    def __init__(self, client:ClientProfile, log_type = "CommonFetchDataService", instrument_master = None):
        
        self.client = client
        self.broker_details_extra_fields = self.client.broker_details_extra_fields
        self.instrument_master = instrument_master

        self.base_url = self.broker_details_extra_fields["base_url"]

        self.proxy_ip = self.broker_details_extra_fields["proxy_ip"]

        if not check_ip_v4_address(self.proxy_ip):

            self.proxy_ip = ''

        else:

            self.proxy_ip = f'http://{self.proxy_ip}:3128'

        self.headers = {
            'Content-Type': 'application/json',
        }

        if log_type == "AuthenticationService":
            pass

        elif log_type == "OrderPlacementService" or log_type == "CommonFetchDataService":
            self.headers["authorization"] = self.broker_details_extra_fields['access_token']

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
            "appKey": self.broker_details_extra_fields["api_key"],
            "secretKey": self.broker_details_extra_fields["secret_key"],
            "source": "WebAPI"
        }

        authentication_response = await self._send_request("POST", "interactive/user/session", params)

        self.logger.info(f"Authentication Response - {authentication_response}", extra = self.extra_log_details)

        if authentication_response["status"] == False:

            return authentication_response
        
        else:

            if not (authentication_response["message"]["type"].upper() == "SUCCESS"):

                return {
                    'status' : False,
                    'message' : authentication_response['message']
                }
            
            else:

                authentication_response = authentication_response["message"]["result"]

        broker_details_extra_fields = self.client.broker_details_extra_fields
        broker_details_extra_fields["access_token"] = authentication_response["token"]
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

            response = await self._send_request('GET', f'interactive/orders')

            if response['status'] == True:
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

            response = await self._send_request('GET', f'interactive/orders/trades')

            if response['status'] == True:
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

            response = await self._send_request('GET', f'interactive/portfolio/positions?dayOrNet=NetWise')

            if response['status'] == True:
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

            response = await self._send_request('GET', f'interactive/portfolio/holdings')

            if response['status'] == True:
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

            response = await self._send_request('GET', f'interactive/user/balance')

            if response['status'] == True:
                return response

            elif attempt >= total_attempts:
                return response

            else:
                await asyncio.sleep(2)
                continue

        return response

    async def place_order(self, pre_processing_response):

        if pre_processing_response['status'] == True:

            params = pre_processing_response['params']

            return await self._send_request('POST', 'interactive/orders', params)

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

        exchangeInstrumentID = order["exchange_token"]
        exchangeSegment = order["exchange"]

        if exchangeSegment == 'NSE':
            
            exchangeSegment = self.EXCHANGE_SEGMENT_NSECM

        elif exchangeSegment == 'NFO':

            exchangeSegment = self.EXCHANGE_SEGMENT_NSEFO

        elif exchangeSegment == 'BSE':
            
            exchangeSegment = self.EXCHANGE_SEGMENT_BSECM

        else:
        
            self.logger.error(f"exchange ({exchangeSegment}) not in [NSE, NFO, BSE]", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'exchange not in correct format -> Passing : {exchangeSegment}, Required : [NSE, NFO, BSE]'
            }

        if order['product_type'].upper() == 'DELIVERY' and order['exchange'].upper() in ['BSE', 'NSE']:
            productType = self.PRODUCT_TYPE_CNC

        elif order['product_type'].upper() == 'DELIVERY' and order['exchange'].upper() == 'NFO':
            productType = self.PRODUCT_TYPE_NRML

        elif order['product_type'].upper() == 'INTRADAY':
            productType = self.PRODUCT_TYPE_MIS

        else:

            self.logger.error(f"product_type ({order['product_type'].upper()}) not in [DELIVERY, INTRADAY] OR exchange ({order['exchange'].upper()}) not in [NSE, NFO]", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'product_type and exchange not in correct format -> Passing : ({order["product_type"]}, {order["exchange"]}, Required : [(DELIVERY, INTRADAY), (NSE, NFO)]'
            }

        if order['order_type'].upper() == 'LIMIT':
            orderType = self.ORDER_TYPE_LIMIT

        elif order['order_type'].upper() == 'STOPLOSS_LIMIT':
            orderType = self.OrderType_LIMIT

        else:

            self.logger.error(f"order_type {order['order_type']} not in [LIMIT, STOPLOSS_LIMIT]", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f"order_type not in correct format -> Passing : {order['order_type'].upper()},  Required : [LIMIT, STOPLOSS_LIMIT]"
            }

        if order['transaction_type'].upper() in ['B', 'BUY']:
            orderSide = self.TRANSACTION_TYPE_BUY

        elif order['transaction_type'].upper() in ['S', 'SELL']:
            orderSide = self.TRANSACTION_TYPE_SELL

        else:

            self.logger.error(f"transaction_type {order['transaction_type']} not in [B, BUY, S, SELL]", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f"transaction_type not in correct format -> Passing : {order['transaction_type'].upper()},  Required : [B, BUY, S, SELL]"
            }

        if order['validity'].upper() == 'DAY':
            timeInForce = self.VALIDITY_DAY

        elif order['validity'].upper() == 'IOC':
            timeInForce = self.VALIDITY_IOC

        else:

            self.logger.error(f"validity ({order['validity'].upper()}) not in [DAY, IOC]", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'validity not in correct format -> Passing : {order["validity"]}, Required : [DAY, IOC]'
            }

        try:

            disclosedQuantity = int(float(order['disclosed_quantity']))

        except Exception as e:

            self.logger.exception(f"disclosed_quantity ({order['disclosed_quantity'].upper()}) not Integer", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'disclosed_quantity not in correct format -> Passing : {order["disclosed_quantity"]}, Required : 0'
            }

        try:
            orderQuantity = int(float(order['order_quantity']))

        except Exception as e:

            self.logger.exception(f"order_quantity ({order['order_quantity'].upper()}) not Integer", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'order_quantity not in correct format -> Passing : {order["order_quantity"]}, Required : 0'
            }

        try:
            limitPrice = float(order['order_price'])

        except Exception as e:

            self.logger.exception(f"order_price ({order['order_price'].upper()}) not Float", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'order_price not in correct format -> Passing : {order["order_price"]}, Required : 0'
            }

        try:
            stopPrice = float(order['trigger_price'])

        except Exception as e:

            self.logger.exception(f"trigger_price ({order['trigger_price'].upper()}) not Float", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'trigger_price not in correct format -> Passing : {order["trigger_price"]}, Required : 0'
            }

        if order['is_amo'] == True:
            isAMO = self.IS_AMO_TRUE

        elif order['is_amo'] == False:
            isAMO = self.IS_AMO_FALSE

        else:

            self.logger.error(f"is_amo ({order['is_amo'].upper()}) not in [True, False]", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'is_amo not in correct format -> Passing : {order["is_amo"]}, Required : [True, False]'
            }

        return {
            'status' : True,
            'params' : {
                'exchangeSegment' : exchangeSegment,
                'exchangeInstrumentID' : exchangeInstrumentID,
                'productType' : productType,
                'orderType' : orderType,
                'orderSide' : orderSide,
                'timeInForce' : timeInForce,
                'disclosedQuantity' : disclosedQuantity,
                'orderQuantity' : orderQuantity,
                'limitPrice' : limitPrice,
                'stopPrice' : stopPrice,
                'isAMO' : isAMO,
            }
        }

    async def order_placement_request(self, order_list):

        request_list = []
        response_list = []

        for order in order_list:

            response = await self.place_order_pre_processing(order)

            request_list.append(self.place_order(response))

        for i in range(0, len(request_list), self.RATE_LIMIT):
            response_list += await asyncio.gather(*request_list[i : i + self.RATE_LIMIT])
            
            await asyncio.sleep(1)

        await asyncio.sleep(2)

        order_book_attempt = False

        final_response_list = []

        for order, response in zip(order_list, response_list):

            self.logger.info(f"Placement Input Parameters - {order}", extra = self.extra_log_details)
            self.logger.info(f"Placement Output Response - {response}", extra = self.extra_log_details)

            try:

                if response['status'] == False:
                    final_response_list.append(response)

                elif response['status'] == True:

                    if order_book_attempt == False:

                        order_book_attempt = True

                        order_book_response = await self.order_book()

                        if order_book_response['status'] == True:

                            if order_book_response['message']['type'].upper() == 'SUCCESS' and  isinstance(order_book_response['message']['result'], list):
                                order_book_df = pd.DataFrame(order_book_response['message']['result'])

                        else:
                            
                            order_book_df = None

                    broker_response = response['message']

                    if broker_response['type'].upper() == 'SUCCESS':
                        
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

                            order_book_row = order_book_df[order_book_df['AppOrderID'] == broker_response['result']['AppOrderID']].iloc[0]

                            order_price = order_book_row['OrderPrice']
                            trigger_price = order_book_row['OrderStopPrice']

                            order_quantity = order_book_row['OrderQuantity']
                            disclosed_quantity = order_book_row['OrderDisclosedQuantity']

                            if order_book_row["OrderAverageTradedPrice"] == "":
                                average_traded_price = 0

                            else:
                                average_traded_price = order_book_row["OrderAverageTradedPrice"]

                            traded_quantity = max(0, int(order_quantity) - int(order_book_row['LeavesQuantity']))

                            order_timestamp = datetime.strptime(f"{order_book_row['LastUpdateDateTime']}+05:30", '%d-%m-%Y %H:%M:%S%z')

                            order_status = order_book_row["OrderStatus"].upper()
                            remarks = order_book_row["CancelRejectReason"]

                        if order_status == 'FILLED':
                            order_status = 'COMPLETE'

                        elif 'REJECTED' in order_status:
                            order_status = 'REJECTED'

                        elif 'CANCELLED' in order_status:
                            order_status = 'CANCELLED'

                        else:
                            order_status = 'OPEN'

                        final_response_list.append({
                            'status' : True,
                            'details' : {
                                'broker_order_id' : broker_response['result']['AppOrderID'],
                                'broker' : self.client.broker_name,
                                'order_price' : order_price,
                                'trigger_price' : trigger_price,
                                'order_quantity' : order_quantity,
                                'disclosed_quantity' : disclosed_quantity,
                                'average_traded_price' : average_traded_price,
                                'traded_quantity' : traded_quantity,
                                'order_timestamp' : order_timestamp,
                                'order_status' : order_status,
                                'remarks' : remarks
                            }
                        })

                    else: 
                        final_response_list.append({
                            'status' : False,
                            'message' : broker_response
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

        if pre_processing_response['status'] == True:
            params = pre_processing_response['params']

            return await self._send_request('PUT', f'interactive/orders', params)
        
        else:
            return pre_processing_response

    def modify_order_pre_processing(self, order):

        self.logger.info(f"Modify {order}", extra = self.extra_log_details)

        if 'status' in order and order['status'].upper() == 'Order Not Modified'.upper():

            self.logger.exception(f"{order}", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : order['message']
            }

        if order['product_type'].upper() == 'DELIVERY' and order['exchange'].upper() == 'NSE':
            modifiedProductType = self.PRODUCT_TYPE_CNC

        elif order['product_type'].upper() == 'DELIVERY' and order['exchange'].upper() == 'NFO':
            modifiedProductType = self.PRODUCT_TYPE_NRML

        elif order['product_type'].upper() == 'INTRADAY':
            modifiedProductType = self.PRODUCT_TYPE_MIS

        else:

            self.logger.error(f"product_type ({order['product_type'].upper()}) not in [DELIVERY, INTRADAY] OR exchange ({order['exchange'].upper()}) not in [NSE, NFO]", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'product_type and exchange not in correct format -> Passing : ({order["product_type"]}, {order["exchange"]}, Required : [(DELIVERY, INTRADAY), (NSE, NFO)]'
            }

        if order['order_type'].upper() == 'LIMIT':
            modifiedOrderType = self.ORDER_TYPE_LIMIT

        elif order["order_type"].upper() == "STOPLOSS_LIMIT":
            modifiedOrderType = self.ORDER_TYPE_STOP_LIMIT

        else:

            self.logger.error(f"order_type {order['order_type']} not in [LIMIT, STOPLOSS_LIMIT]", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f"order_type not in correct format -> Passing : {order['order_type'].upper()},  Required : [LIMIT, STOPLOSS_LIMIT]"
            }

        try:
            modifiedOrderQuantity = int(float(order['order_quantity']))

        except Exception as e:

            self.logger.exception(f"order_quantity ({order['order_quantity'].upper()}) not Integer", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'order_quantity not in correct format -> Passing : {order["order_quantity"]}, Required : 0'
            }

        try:

            modifiedDisclosedQuantity = int(float(order['disclosed_quantity']))

        except Exception as e:

            self.logger.exception(f"disclosed_quantity ({order['disclosed_quantity'].upper()}) not Integer", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'disclosed_quantity not in correct format -> Passing : {order["disclosed_quantity"]}, Required : 0'
            }

        try:
            modifiedLimitPrice = float(order['order_price'])

        except Exception as e:

            self.logger.exception(f"order_price ({order['order_price'].upper()}) not Float", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'order_price not in correct format -> Passing : {order["order_price"]}, Required : 0'
            }

        try:
            modifiedStopPrice = float(order['trigger_price'])

        except Exception as e:

            self.logger.exception(f"trigger_price ({order['trigger_price'].upper()}) not Float", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'trigger_price not in correct format -> Passing : {order["trigger_price"]}, Required : 0'
            }

        if order['validity'].upper() == 'DAY':
            modifiedTimeInForce = self.VALIDITY_DAY

        elif order['validity'].upper() == 'IOC':
            modifiedTimeInForce = self.VALIDITY_IOC

        else:

            self.logger.error(f"validity ({order['validity'].upper()}) not in [DAY, IOC]", extra = self.extra_log_details)

            return {
                'status' : False,
                'message' : f'validity not in correct format -> Passing : {order["validity"]}, Required : [DAY, IOC]'
            }

        return {
            'status' : True,
            'params' : {
                "appOrderID": order['broker_order_id'],
                "modifiedProductType": modifiedProductType,
                "modifiedOrderType": modifiedOrderType,
                "modifiedOrderQuantity": modifiedOrderQuantity,
                "modifiedDisclosedQuantity": modifiedDisclosedQuantity,
                "modifiedLimitPrice": modifiedLimitPrice,
                "modifiedStopPrice": modifiedStopPrice,
                "modifiedTimeInForce": modifiedTimeInForce,
            }
        }

    async def order_modification_request(self, modify_list):
        
        request_list = []
        response_list = []

        for order in modify_list:

            response = self.modify_order_pre_processing(order)

            request_list.append(self.modify_order(response))

        for i in range(0, len(request_list), self.RATE_LIMIT):
            response_list += await asyncio.gather(*request_list[i : i + self.RATE_LIMIT])
            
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

                        if order_book_response['status'] == True:

                            if order_book_response['message']['type'].upper() == 'SUCCESS' and  isinstance(order_book_response['message']['result'], list):
                                order_book_df = pd.DataFrame(order_book_response['message']['result'])

                        else:
                            
                            order_book_df = None

                    broker_response = response['message']

                    if broker_response['type'].upper() == 'SUCCESS':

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

                            order_book_row = order_book_df[order_book_df['AppOrderID'] == broker_response['result']['AppOrderID']].iloc[0]

                            order_price = order_book_row['OrderPrice']
                            trigger_price = order_book_row['OrderStopPrice']

                            order_quantity = order_book_row['OrderQuantity']
                            disclosed_quantity = order_book_row['OrderDisclosedQuantity']

                            if order_book_row["OrderAverageTradedPrice"] == "":
                                average_traded_price = 0

                            else:
                                average_traded_price = order_book_row["OrderAverageTradedPrice"]

                            traded_quantity = max(0, int(order_quantity) - int(order_book_row['LeavesQuantity']))

                            order_timestamp = datetime.strptime(f"{order_book_row['LastUpdateDateTime']}+05:30", '%d-%m-%Y %H:%M:%S%z')

                            order_status = order_book_row["OrderStatus"].upper()
                            remarks = order_book_row["CancelRejectReason"]

                            if order_book_row['ProductType'] == self.PRODUCT_TYPE_MIS:
                                product_type = 'INTRADAY'

                            else:
                                product_type = 'DELIVERY'

                        if order_status == 'FILLED':
                            order_status = 'COMPLETE'

                        elif 'REJECTED' in order_status:
                            order_status = 'REJECTED'

                        elif 'CANCELLED' in order_status:
                            order_status = 'CANCELLED'

                        else:
                            order_status = 'OPEN'

                        final_response_list.append({
                            'status' : True,
                            'details' : {
                                'broker_order_id' : order['broker_order_id'],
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
                            'status' : False,
                            'message' : broker_response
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

    async def cancel_order(self, broker_order_id):

        return await self._send_request('DELETE', f'interactive/orders?appOrderID={broker_order_id}')

    async def order_cancellation_request(self, cancel_list):

        request_list = []
        response_list = []

        for order in cancel_list:

            request_list.append(self.cancel_order(order['broker_order_id']))

        for i in range(0, len(request_list), self.RATE_LIMIT):
            response_list += await asyncio.gather(*request_list[i : i + self.RATE_LIMIT])
            
            await asyncio.sleep(1)

        final_response_list = []

        for inputParams, response in zip(cancel_list, response_list):

            self.logger.info(f"Cancellation Input Parameters - {inputParams}", extra = self.extra_log_details)
            self.logger.info(f"Cancellation Output Response - {response}", extra = self.extra_log_details)

            try:

                if response['status'] == False:
                    
                    final_response_list.append(response)

                elif response['status'] == True:

                    broker_response = response['message']

                    if broker_response['type'].upper() == 'SUCCESS':

                        final_response_list.append({
                            'status' : True,
                            "details" : {
                                "broker_order_id" : order["broker_order_id"],
                                "broker" : self.client.broker_name,
                                "order_status" : "CANCELLED"
                            }
                        })

                    else: 
                        final_response_list.append({
                            'status' : False,
                            'message' : broker_response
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

        if order_book_response['status'] == False:

            return order_book_response

        else:

            if not (order_book_response['message']['type'].upper() == 'SUCCESS' and isinstance(order_book_response['message']['result'], list)):

                return {
                    'status' : False,
                    'message' : order_book_response['message']
                }

            else:

                order_book_list = order_book_response['message']['result']

        common_format_list = []

        for row in order_book_list:

            if row['ExchangeSegment'] == self.EXCHANGE_SEGMENT_NSEFO:
                exchange = 'NFO'

            elif row['ExchangeSegment'] == self.EXCHANGE_SEGMENT_BSECM:
                exchange = 'BSE'

            elif row['ExchangeSegment'] == self.EXCHANGE_SEGMENT_NSECM:
                exchange = 'NSE'
            
            else:
                continue

            try:

                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    exchange = exchange,
                    exchange_token = str(row['ExchangeInstrumentID'])
                )

            except Exception as e:

                self.logger.error(f'{exchange} - {row["ExchangeInstrumentID"]} Not Found', extra = self.extra_log_details)
                continue

            if row['ExchangeOrderID'] in [None, '']:

                exchange_order_id = ''
            
            else:

                exchange_order_id = row['ExchangeOrderID']

            order_status = row['OrderStatus'].upper()

            if order_status == 'FILLED':
                order_status = 'COMPLETE'

            elif 'REJECTED' in order_status:
                order_status = 'REJECTED'

            elif 'CANCELLED' in order_status:
                order_status = 'CANCELLED'

            else:
                order_status = 'OPEN'

            if row['CancelRejectReason'] in [None, '']:
                
                remarks = ''

            else:
                remarks = row['CancelRejectReason']

           # Parsing Symphony LastUpdateDateTime
            order_timestamp = datetime.strptime(f"{row['LastUpdateDateTime']}+05:30", '%d-%m-%Y %H:%M:%S%z')

            # Parsing Symphony ExchangeTransactTime
            if row['ExchangeTransactTime'] in [None, '']:
                exchange_timestamp = order_timestamp
            
            else:
                exchange_timestamp = datetime.strptime(f"{row['ExchangeTransactTime']}+05:30", '%d-%m-%Y %H:%M:%S%z')

            if row["OrderType"] == self.ORDER_TYPE_MARKET:
                order_type = "MARKET"

            elif row["OrderType"] == self.ORDER_TYPE_LIMIT:
                order_type = "LIMIT"

            elif row["OrderType"] == self.ORDER_TYPE_STOP_MARKET:
                order_type = "STOPLOSS_MARKET"

            elif row["OrderType"] == self.ORDER_TYPE_STOP_LIMIT:
                order_type = "STOPLOSS_LIMIT"

            else:
                order_type = "LIMIT"

            if row['ProductType'] == self.PRODUCT_TYPE_MIS:
                product_type = 'INTRADAY'

            else:
                product_type = 'DELIVERY'

            traded_quantity = max(0, int(row['OrderQuantity']) - int(row['LeavesQuantity']))

            if row["OrderAverageTradedPrice"] == "":
                average_traded_price = 0

            else:
                average_traded_price = row["OrderAverageTradedPrice"]

            common_format_list.append({
                    "order_id": row['AppOrderID'],
                    "exchange_order_id": exchange_order_id,
                    "status": order_status,
                    "remarks": remarks,
                    "order_timestamp": order_timestamp.strftime('%Y-%m-%dT%H:%M:%S%z'),
                    "exchange_timestamp": exchange_timestamp.strftime('%Y-%m-%dT%H:%M:%S%z'),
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
                    "transaction_type": row['OrderSide'].upper(),
                    "validity": row['TimeInForce'].upper(),
                    "product_type": product_type,
                    "quantity": str(row['OrderQuantity']),
                    "disclosed_quantity": str(row['OrderDisclosedQuantity']),
                    "order_price": str(row['OrderPrice']),
                    "trigger_price": str(row["OrderStopPrice"]),
                    "average_traded_price": str(average_traded_price),
                    "traded_quantity": traded_quantity,
                })
            
        return {
            'status' : True,
            'data' : common_format_list
        }

    async def common_format_trade_book(self):

        self.logger.info(f"Trade Book", extra = self.extra_log_details)

        trade_book_response = await self.trade_book(total_attempts = 1)

        self.logger.info(f"Trade Book Response - {trade_book_response}", extra = self.extra_log_details)

        if trade_book_response['status'] == False:

            return trade_book_response

        else:

            if not (trade_book_response['message']['type'].upper() == 'SUCCESS' and isinstance(trade_book_response['message']['result'], list)):

                return {
                    'status' : False,
                    'message' : trade_book_response['message']
                }

            else:

                trade_book_list = trade_book_response['message']['result']

        common_format_list = []

        for row in trade_book_list:

            if row['ExchangeSegment'] == self.EXCHANGE_SEGMENT_NSEFO:
                exchange = 'NFO'

            elif row['ExchangeSegment'] == self.EXCHANGE_SEGMENT_BSECM:
                exchange = 'BSE'

            elif row['ExchangeSegment'] == self.EXCHANGE_SEGMENT_NSECM:
                exchange = 'NSE'
            
            else:
                continue

            try:

                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    exchange = exchange,
                    exchange_token = str(row['ExchangeInstrumentID'])
                )

            except Exception as e:

                self.logger.error(f'{exchange} - {row["ExchangeInstrumentID"]} Not Found', extra = self.extra_log_details)
                continue

           # Parsing Symphony_Pro LastExecutionTransactTime
            completed_timestamp = datetime.strptime(f"{row['LastExecutionTransactTime']}+05:30", '%d-%m-%Y %H:%M:%S%z')

           # Parsing Symphony_Pro ExchangeTransactTime
            exchange_timestamp = datetime.strptime(f"{row['ExchangeTransactTime']}+05:30", '%d-%m-%Y %H:%M:%S%z')

            if row['ProductType'] == self.PRODUCT_TYPE_MIS:
                product_type = 'INTRADAY'

            else:
                product_type = 'DELIVERY'

            common_format_list.append({
                "order_id": row['AppOrderID'],
                "exchange_order_id": row['ExchangeOrderID'],
                "trade_id": row['ExecutionID'],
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
                "transaction_type": row['OrderSide'].upper(),
                "product_type": product_type,
                "traded_price": str(row['LastTradedPrice']),
                "traded_quantity": str(row['LastTradedQuantity'])
            })

        return {
            'status' : True,
            'data' : common_format_list
        }

    async def common_format_position_book(self):

        self.logger.info(f"Position Book", extra = self.extra_log_details)

        position_book_response = await self.position_book(total_attempts = 1)

        self.logger.info(f"Position Book Response - {position_book_response}", extra = self.extra_log_details)

        if position_book_response['status'] == False:

            return position_book_response

        else:

            if not (position_book_response['message']['type'].upper() == 'SUCCESS' and isinstance(position_book_response['message']['result']['positionList'], list)):

                return {
                    'status' : False,
                    'message' : position_book_response['message']
                }

            else:

                position_book_list = position_book_response['message']['result']['positionList']

        common_format_list = []

        for row in position_book_list:

            if row['ExchangeSegment'] == self.EXCHANGE_SEGMENT_NSEFO:
                exchange = 'NFO'

            elif row['ExchangeSegment'] == self.EXCHANGE_SEGMENT_BSECM:
                exchange = 'BSE'

            elif row['ExchangeSegment'] == self.EXCHANGE_SEGMENT_NSECM:
                exchange = 'NSE'
            
            else:
                continue

            try:

                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    exchange = exchange,
                    exchange_token = str(row['ExchangeInstrumentId'])
                )

            except Exception as e:

                self.logger.error(f'{exchange} - {row["ExchangeInstrumentId"]} Not Found', extra = self.extra_log_details)
                continue

            if row['ProductType'] == self.PRODUCT_TYPE_MIS:
                product_type = 'INTRADAY'

            else:
                product_type = 'DELIVERY'

            buy_quantity = int(row['OpenBuyQuantity'])
            buy_value = float(row['BuyAmount'])
            buy_price = float(row['BuyAveragePrice'])

            sell_quantity = int(row['OpenSellQuantity'])
            sell_value = float(row['SellAmount'])
            sell_price = float(row['SellAveragePrice'])

            last_price = 0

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

        self.logger.info(f"Holding Book", extra=self.extra_log_details)

        holding_book_response = await self.holding_book(total_attempts = 1)

        self.logger.info(f"Holding Book Response - {holding_book_response}", extra = self.extra_log_details)

        if holding_book_response['status'] == False:

            return holding_book_response

        else:

            if not (holding_book_response['message']['type'].upper() == 'SUCCESS' and isinstance(holding_book_response['message']['result']['RMSHoldings'], dict)):

                return {
                    'status' : False,
                    'message' : holding_book_response['message']
                }

            else:
                
                holding_book_list = []

                if ('T1_Holdings' in holding_book_response['message']['result']['RMSHoldings']):

                    holding_book_list += list(holding_book_response['message']['result']['RMSHoldings']['T1_Holdings'].values())

                if ('Holdings' in holding_book_response['message']['result']['RMSHoldings']):

                    holding_book_list += list(holding_book_response['message']['result']['RMSHoldings']['Holdings'].values())

        common_format_list = []

        combinedHoldingBookDict = {}

        for row in holding_book_list:

            if str(row["HoldingType"]) == "1":

                total_quantity = 0
                t1_quantity = int(row["HoldingQuantity"])

            elif str(row["HoldingType"]) == "2":

                total_quantity = int(row["HoldingQuantity"])
                t1_quantity = 0

            else:
                continue

            current_total_quantity = total_quantity + t1_quantity

            collateral_quantity = int(row["CollateralQuantity"])

            buy_price = float(row["BuyAvgPrice"])

            last_price = 0

            haircut = int(row["Haircut"])

            if row['ISIN'] in combinedHoldingBookDict:

                try:
                    avg_buy_price = ((combinedHoldingBookDict[row["ISIN"]]["total_quantity"] * combinedHoldingBookDict[row["ISIN"]]["buy_price"]) + (current_total_quantity * buy_price)) / (combinedHoldingBookDict[row["ISIN"]]["total_quantity"] + total_quantity)

                except:
                    avg_buy_price = 0

                combinedHoldingBookDict[row["ISIN"]]["total_quantity"] += current_total_quantity

                combinedHoldingBookDict[row["ISIN"]]["t1_quantity"] += t1_quantity

                combinedHoldingBookDict[row["ISIN"]]["collateral_quantity"] += collateral_quantity

                combinedHoldingBookDict[row["ISIN"]]["buy_price"] = avg_buy_price

                combinedHoldingBookDict[row["ISIN"]]["last_price"] = last_price

                combinedHoldingBookDict[row["ISIN"]]["haircut"] = haircut

            else:

                combinedHoldingBookDict[row["ISIN"]] = {
                    'total_quantity' : current_total_quantity,
                    't1_quantity' : t1_quantity,
                    'collateral_quantity' : collateral_quantity,
                    'buy_price' : buy_price,
                    'last_price' : last_price,
                    'haircut' : haircut
                }

        for eq_isin, row in combinedHoldingBookDict.items():

            try:
                instrument_master_entry = await sync_to_async(InstrumentMasterModel.objects.get)(
                    exchange = "NSE",
                    eq_isin = str(eq_isin)
                )

            except Exception as e:

                self.logger.error(f'NSE | {eq_isin} Not Found', extra = self.extra_log_details)
                continue

            common_format_list.append({
                "exchange": instrument_master_entry.exchange,
                "exchange_token": instrument_master_entry.exchange_token,
                "trading_symbol": instrument_master_entry.exchange_trading_symbol,
                "isin": instrument_master_entry.eq_isin,
                "product_type": "DELIVERY",
                "total_quantity": str(row["total_quantity"]),
                "t1_quantity": str(row["t1_quantity"]),
                "collateral_quantity": str(row["collateral_quantity"]),
                "buy_price": str(row["buy_price"]),
                "last_price": str(row["last_price"]),
                "haircut": str(row["haircut"])
            })

        return {
            'status' : True,
            'data' : common_format_list
        }

    async def common_format_margin_statement(self):

        self.logger.info(f"Margin Statement", extra = self.extra_log_details)

        margin_statement_response = await self.margin_statement(total_attempts = 1)

        self.logger.info(f"Margin Statement Response - {margin_statement_response}", extra = self.extra_log_details)

        if margin_statement_response['status'] == False:

            return margin_statement_response

        else:

            if not (margin_statement_response['message']['type'].upper() == 'SUCCESS'):

                return {
                    'status' : False,
                    'message' : margin_statement_response['message']
                }

            else:
                
                margin_statement_response = margin_statement_response['message']['result']['BalanceList'][0]['limitObject']

        cash_margin = float(margin_statement_response['RMSSubLimits']['cashAvailable'])
        collateral_value = float(margin_statement_response['RMSSubLimits']['collateral'])
        notional_cash = float(margin_statement_response['marginAvailable']['NotinalCash'])
        margin_used = float(margin_statement_response['RMSSubLimits']['marginUtilized'])

        total_margin = float(margin_statement_response['RMSSubLimits']['marginUtilized']) + float(margin_statement_response['RMSSubLimits']['netMarginAvailable'])
        available_margin = float(margin_statement_response['RMSSubLimits']['netMarginAvailable'])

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
