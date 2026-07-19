from adapter_test_case import AdapterTestCase

from apps.broker_gateway.gateways.motilal_oswal_gateway import MotilalOswalGateway


ORDER_BOOK_ROW = {
    "uniqueorderid": "1100000012345678",
    "price": 100.0, "triggerprice": 0.0, "orderqty": 10, "disclosedqty": 0,
    "averageprice": 0.0, "qtytradedtoday": 0, "lastmodifiedtime": "0",
    "error": "", "producttype": "NORMAL", "orderstatus": "CONFIRM",
}


TEST_CASES = [

    # PLACE ORDER (SUCCESSFUL CASE)

    AdapterTestCase(
            adapter_class = MotilalOswalGateway,
            method = "order_placement_request",
            mock_input = [{
                "exchange_token": "3045", "exchange": "NSE", "transaction_type": "BUY",
                "order_type": "LIMIT", "order_quantity": "10", "product_type": "DELIVERY",
                "order_price": "100", "trigger_price": "0", "disclosed_quantity": "0",
                "validity": "DAY",
            }],
            mock_response = {
                "placeorder": {"status": True, "message": {"status": "SUCCESS", "uniqueorderid": "1100000012345678"}},
                "getorderbook": {"status": True, "message": {"status": "NODATA"}},
            },
            intent = "Successful order placement confirmation",
            required_fields = ["unique order identifier", "indication that order was accepted"],
            mock_instrument = {"exchange": "NSE", "exchange_token": "3045", "symbol": "SBIN"},
        ),

    # PLACE ORDER (FAILURE CASE)

    AdapterTestCase(
            adapter_class = MotilalOswalGateway,
            method = "order_placement_request",
            mock_input = [{
                "exchange_token": "3045", "exchange": "NSE", "transaction_type": "BUY",
                "order_type": "LIMIT", "order_quantity": "10", "product_type": "DELIVERY",
                "order_price": "100", "trigger_price": "0", "disclosed_quantity": "0",
                "validity": "DAY",
            }],
            mock_response = {
                "placeorder": {"status": False, "message": "Invalid Token"},
            },
            intent = "Authentication failure on order placement",
            required_fields = ["error indication", "description of failure reason"],
            mock_instrument = {"exchange": "NSE", "exchange_token": "3045", "symbol": "SBIN"},
        ),

    # MODIFY ORDER

    AdapterTestCase(
            adapter_class = MotilalOswalGateway,
            method = "order_modification_request",
            mock_input = [{
                "broker_order_id": "1100000012345678", "exchange_token": "3045", "exchange": "NSE",
                "order_type": "LIMIT", "order_quantity": "10", "order_price": "105",
                "trigger_price": "0", "disclosed_quantity": "0", "validity": "DAY",
            }],
            mock_response = {
                "getorderbook": {"status": True, "message": {"status": "SUCCESS", "data": [ORDER_BOOK_ROW]}},
                "modifyorder": {"status": True, "message": {"status": "SUCCESS", "uniqueorderid": "1100000012345678"}},
            },
            intent = "Successful order modification confirmation",
            required_fields = ["order identifier", "indication that modification succeeded"],
            mock_instrument = {"exchange": "NSE", "exchange_token": "3045", "symbol": "SBIN"},
        ),

    # CANCEL ORDER

    AdapterTestCase(
            adapter_class = MotilalOswalGateway,
            method = "order_cancellation_request",
            mock_input = [{"broker_order_id": "1100000012345678", "exchange_token": "3045", "exchange": "NSE"}],
            mock_response = {
                "getorderbook": {"status": True, "message": {"status": "SUCCESS", "data": [ORDER_BOOK_ROW]}},
                "cancelorder": {"status": True, "message": {"status": "SUCCESS"}},
            },
            intent = "Successful order cancellation confirmation",
            required_fields = ["order identifier", "indication that order was cancelled"],
        ),

    # MARGIN STATEMENT

    AdapterTestCase(
        adapter_class = MotilalOswalGateway,
        method = "common_format_margin_statement",
        mock_input = {},
        mock_response= {
            "status": True,
            "message": {
                "status": "SUCCESS",
                "data": [
                    {"srno": 201, "amount": 38000},
                    {"srno": 102, "amount": 50000},
                    {"srno": 301, "amount": 12000},
                    {"srno": 220, "amount": 5000},
                ]
            }
        },
        intent = "Account balance with available funds and margin",
        required_fields= ["available funds or cash", "used or available margin"]
    ),

    # POSITION BOOK

    AdapterTestCase(
        adapter_class = MotilalOswalGateway,
        method = "common_format_position_book",
        mock_input = {},
        mock_response= {
            "status": True,
            "message": {
                "status": "SUCCESS",
                "data": [
                    {
                        "exchange": "NSE", "symboltoken": 3045, "productname": "NORMAL",
                        "buyquantity": 10, "buyamount": 8120.5, "sellquantity": 0,
                        "sellamount": 0, "LTP": 812.05
                    }
                ]
            }
        },
        intent = "List of open positions with quantity and valu",
        required_fields= ["instrument identifier", "quantity held", "current market price", "position buy/sell value"],
        mock_instrument= {"exchange": "NSE", "exchange_token": "3045", "symbol": "SBIN"},
    ),
]