from rest_framework.response import Response
from rest_framework import status
import math
from apps.broker_gateway.models import BulkOrderModel, InstrumentMasterModel
from apps.users.models import ClientProfile
from apps.broker_gateway.serializers import BulkOrderSerializer

def modify_orders(request):
    
    order_list = request.data["order_list"]

    error_rows = []
    bulk_orders = []
    for order in order_list:

        print("order in modifty")
        print(f"order is : {order}")
        
        upd_bulk_order_id = order["bulk_order_id"]

        print("upd_bulk_order_id")
        print(upd_bulk_order_id)
        print(type(upd_bulk_order_id)) 

        print(order["broker_client_code"])

        try:
            bulk_order_object = BulkOrderModel.objects.get(id=upd_bulk_order_id)
            print(bulk_order_object)
        except Exception as e:
            print({
                    "detail" : f"( order id {upd_bulk_order_id} | Client { order['broker_client_code'] } | Order {order} ) ORDER NOT FOUND IN BULK ORDER MODEL" 
                    })
            error_rows.append({
                    "detail" : f"( order id {upd_bulk_order_id} | Client { order['broker_client_code'] } | Order {order} ) ORDER NOT FOUND IN BULK ORDER MODEL" 
                    })
            continue

        updated_exchange = str(order["exchange"]).upper()
        updated_symbol = str(order["exchange_trading_symbol"]).upper()
        updated_transaction_type = str(order["transaction_type"]).upper()
        updated_order_type = str(order["order_type"]).upper()
        updated_product_type = str(order["product_type"]).upper()
        updated_order_price = order["order_price"]
        updated_trigger_price = order["trigger_price"]
        updated_order_lot = order["lot_size"]
        updated_disclosed_quantity = order["disclosed_quantity"]
        updated_validity = order["validity"]

        try:
            client = ClientProfile.objects.get(broker_client_code = str(order["broker_client_code"]), master = request.user.trader_profile.master)

        except:
            print({
                "detail" : f" Client ({order['broker_client_code'] }) Not Found under your master"
            })

            error_rows.append({
                    "detail" : f"( order id {upd_bulk_order_id} | Client { order['broker_client_code'] } Not Found under your master)" })
            continue

        try:

            instrument_master_entry = InstrumentMasterModel.objects.exclude(zerodha_instrument_token = '00000').get(
                exchange = updated_exchange,
                exchange_trading_symbol = updated_symbol
            )

        except:

            print({
                    "detail" : f"order id {upd_bulk_order_id} | Exchange ({updated_exchange}) Trading Symbol ({updated_symbol}) Not Found"
                })

            error_rows.append({
                    "detail" : f"order id {upd_bulk_order_id} | Exchange ({updated_exchange}) Trading Symbol ({updated_symbol}) Not Found"
                })

            continue

        if updated_transaction_type not in ["BUY", "SELL"]:
            error_rows.append({
                "detail" : f"order id {upd_bulk_order_id} | Transaction Type {updated_transaction_type} Not [BUY, SELL]"
            })

            continue

        if updated_order_type not in ["BID ASK", "MARKET", "LIMIT", "STOPLOSS MARKET", "STOPLOSS LIMIT"]:

                error_rows.append({
                    "detail" : f"order id {upd_bulk_order_id} | Order Type {updated_order_type} Not [LIMIT, MARKET, BID ASK]"
                })

                continue
        elif updated_order_type == "BID ASK":
                updated_order_type = "BID_ASK"

        elif updated_order_type == "MARKET":
            updated_order_type = "MARKET"

        elif updated_order_type == "LIMIT":
            updated_order_type = "LIMIT"

        elif updated_order_type == "STOPLOSS MARKET":
            updated_order_type = "STOPLOSS_MARKET"

        elif updated_order_type == "STOPLOSS LIMIT":
            updated_order_type = "STOPLOSS_LIMIT"


        if updated_product_type not in ["DELIVERY", "INTRADAY", "MARGIN"]:

            error_rows.append({
                "detail" : f"order id {upd_bulk_order_id} | Product Type {updated_product_type} Not [DELIVERY, INTRADAY, MARGIN]"
            })

            continue

        try:
                
            order_price = float(updated_order_price)

        except:

            error_rows.append({
                "detail" : f"order id {upd_bulk_order_id} | Order Price ({updated_order_price}) not a Number"
            })

            continue


        if order_price < 0:

                error_rows.append({
                    "detail" : f"order id {upd_bulk_order_id} | Order Price ({order_price}) Less Than 0"
                })

                continue
        
        try:
                
            trigger_price = float(updated_trigger_price)

        except:

            error_rows.append({
                "detail" : f"order id {upd_bulk_order_id} | Trigger Price ({updated_trigger_price}) not a Number"
            })

            continue

        if trigger_price < 0:

            error_rows.append({
                "detail" : f"order id {upd_bulk_order_id} | Trigger Price ({updated_trigger_price}) Less Than 0"
            })

            continue


        try:
                
            order_lot = int(updated_order_lot)

        except:

            error_rows.append({
                "detail" : f"order id {upd_bulk_order_id} | Lot Quantity ({updated_order_lot}) not a Number"
            })

            continue

        if order_lot < 0:

            error_rows.append({
                "detail" : f"order id {upd_bulk_order_id} | Order Lot ({order_lot}) Less Than 0"
            })

            continue

        order_qty = order_lot * instrument_master_entry.lot_size

        try:
                
            disclosed_qty = int(updated_disclosed_quantity)

        except:

            error_rows.append({
                "detail" : f"order id {upd_bulk_order_id} | Trigger Price ({updated_disclosed_quantity}) not a Number"
            })

            continue

        disclosed_qty = min(max(10, disclosed_qty), 100)

        if instrument_master_entry.exchange not in ["NSE", "BSE"] or instrument_master_entry.lot_size != 1:
                disclosed_qty = 0

        disclosed_qty = math.ceil(order_qty * (disclosed_qty / 100))

        if updated_validity not in ['DAY', 'IOC']:
                
            error_rows.append({
                "detail" : f"order id {upd_bulk_order_id} | Validity Type {updated_validity} Not ['DAY', 'IOC']"
            })

            continue

        bulk_order_object.exchange = instrument_master_entry.exchange
        bulk_order_object.exchange_trading_symbol = instrument_master_entry.exchange_trading_symbol
        bulk_order_object.transaction_type = updated_transaction_type
        bulk_order_object.order_type = updated_order_type
        bulk_order_object.order_price = order_price
        bulk_order_object.trigger_price = trigger_price
        bulk_order_object.order_lot = order_lot
        bulk_order_object.order_quantity = order_qty
        bulk_order_object.disclosed_quantity = disclosed_qty
        bulk_order_object.product_type = updated_product_type
        bulk_order_object.validity = updated_validity
        bulk_order_object.save()

        print(f"bulk_order_object : {bulk_order_object}")
        
        data = BulkOrderSerializer(bulk_order_object).data
        bulk_orders.append(data)
    
    final_response = {   
        "error_rows": error_rows,
        "bulk_orders": bulk_orders
    }

    return Response(final_response, status=status.HTTP_200_OK)
