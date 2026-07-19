import math
import pandas as pd

from rest_framework.response import Response
from rest_framework import status

from apps.broker_gateway.models import BulkOrderModel, InstrumentMasterModel
from apps.users.models import ClientProfile

def upload_orders(request):
    
    file_obj = request.FILES.get("bulk_order_file")

    if not file_obj:

        return Response({"detail" : "No File Provided"}, status=status.HTTP_400_BAD_REQUEST)
    
    try:
        
        bulk_order_df = pd.read_excel(file_obj)

        print(bulk_order_df)

        error_rows = []
        success_count  = 0

        for i, row in bulk_order_df.iterrows():

            i += 1

            broker_client_code = str(row["Broker Client Code"]).strip().upper()

            exchange = str(row["Exchange"]).strip().upper()
            exchange_trading_symbol = str(row["Trading Symbol"]).strip().upper()

            transaction_type = str(row["Transaction Type"]).strip().upper()

            order_type = str(row["Order Type"]).strip().upper()

            product_type = str(row["Product Type"]).strip().upper()

            order_price = row["Order Price"]
            trigger_price = row.get("Trigger Price", 0)
            order_lot = row['Lot \ Quantity']
            disclosed_quantity = row["Disclosed Quantity %"]
            validity = str(row["Validity"]).strip().upper()

            try:
                client = ClientProfile.objects.get(broker_client_code = broker_client_code, master = request.user.trader_profile.master)

            except:
                error_rows.append({
                    "detail" : f"Row {i} | Client ({broker_client_code}) Not Found under your master"
                })

                continue

            try:

                instrument_master_entry = InstrumentMasterModel.objects.exclude(zerodha_instrument_token = '00000').get(
                    exchange = exchange,
                    exchange_trading_symbol = exchange_trading_symbol
                )

            except:

                error_rows.append({
                    "detail" : f"Row {i} | Exchange ({exchange}) Trading Symbol ({exchange_trading_symbol}) Not Found"
                })

                continue

            if transaction_type not in ["BUY", "SELL"]:

                error_rows.append({
                    "detail" : f"Row {i} | Transaction Type {transaction_type} Not [BUY, SELL]"
                })

                continue

            if order_type not in ["BID ASK", "MARKET", "LIMIT", "STOPLOSS MARKET", "STOPLOSS LIMIT"]:

                error_rows.append({
                    "detail" : f"Row {i} | Order Type {order_type} Not [LIMIT, MARKET, BID ASK]"
                })

                continue

            elif order_type == "BID ASK":
                order_type = "BID_ASK"

            elif order_type == "MARKET":
                order_type = "MARKET"

            elif order_type == "LIMIT":
                order_type = "LIMIT"

            elif order_type == "STOPLOSS MARKET":
                order_type = "STOPLOSS_MARKET"

            elif order_type == "STOPLOSS LIMIT":
                order_type = "STOPLOSS_LIMIT"

            if product_type not in ["DELIVERY", "INTRADAY", "MARGIN"]:

                error_rows.append({
                    "detail" : f"Row {i} | Product Type {product_type} Not [DELIVERY, INTRADAY, MARGIN]"
                })

                continue


            try:
                
                order_price = float(order_price)

            except:

                error_rows.append({
                    "detail" : f"Row {i} | Order Price ({order_price}) not a Number"
                })

                continue

            if order_price < 0:

                error_rows.append({
                    "detail" : f"Row {i} | Order Price ({order_price}) Less Than 0"
                })

                continue

            try:
                
                trigger_price = float(row["Trigger Price"])

            except:

                error_rows.append({
                    "detail" : f"Row {i} | Trigger Price ({trigger_price}) not a Number"
                })

                continue

            if trigger_price < 0:

                error_rows.append({
                    "detail" : f"Row {i} | Trigger Price ({trigger_price}) Less Than 0"
                })

                continue

            try:
                
                order_lot = int(order_lot)

            except:

                error_rows.append({
                    "detail" : f"Row {i} | Lot Quantity ({order_lot}) not a Number"
                })

                continue

            if order_lot < 0:

                error_rows.append({
                    "detail" : f"Row {i} | Order Lot ({order_lot}) Less Than 0"
                })

                continue

            order_quantity = order_lot * instrument_master_entry.lot_size

            try:
                
                disclosed_quantity = int(disclosed_quantity)

            except:

                error_rows.append({
                    "detail" : f"Row {i} | Trigger Price ({disclosed_quantity}) not a Number"
                })

                continue

            disclosed_quantity = min(max(10, disclosed_quantity), 100)

            if instrument_master_entry.exchange not in ["NSE", "BSE"] or instrument_master_entry.lot_size != 1:
                disclosed_quantity = 0

            disclosed_quantity = math.ceil(order_quantity * (disclosed_quantity / 100))

            if validity not in ['DAY', 'IOC']:
                
                error_rows.append({
                    "detail" : f"Row {i} | Validity Type {validity} Not ['DAY', 'IOC']"
                })

                continue
            
            bulk_order_model_entry = BulkOrderModel.objects.create(
                client = client,

                exchange = instrument_master_entry.exchange,
                exchange_trading_symbol = instrument_master_entry.exchange_trading_symbol,

                transaction_type = transaction_type,

                order_type = order_type,
                order_price = order_price,
                trigger_price = trigger_price,
                order_lot = order_lot,
                order_quantity = order_quantity,
                disclosed_quantity = disclosed_quantity,

                product_type = product_type,
                validity = validity
            )

            bulk_order_model_entry.save()

            success_count += 1

        return Response({"error_rows" : error_rows, "success_count" : success_count}, status=status.HTTP_200_OK)

    except Exception as e:
        return Response({"detail" : str(e)}, status=status.HTTP_400_BAD_REQUEST)
