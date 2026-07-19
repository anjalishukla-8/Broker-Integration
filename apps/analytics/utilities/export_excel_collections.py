import pandas as pd
from apps.broker_gateway.models import BrokerHoldingBookModel, BrokerPositionBookModel, BrokerOrderBookModel, \
    BulkOrderModel, BrokerMarginStatementModel
from datetime import datetime
from zoneinfo import ZoneInfo
from apps.broker_gateway.utilities.trading_holidays import check_prev_trading_day
from datetime import datetime, time
from django.utils import timezone

def export_holding_book_df(request):
    # print("in export holding book df")

    filtered_holdings = BrokerHoldingBookModel.objects.filter(
        client__master=request.user.trader_profile.master).select_related('client').values(
        "client__broker_client_code",
        "exchange",
        "exchange_trading_symbol",
        "eq_isin",
        "haircut",
        "total_quantity",
        "t1_quantity",
        "collateral_quantity",
        "buy_price",
        "buy_value",
        "last_price",
        "current_value",
        "pnl",
        "pnl_pct"
    )

    df = pd.DataFrame(list(filtered_holdings))

    # rename column
    df.rename(columns={"client__broker_client_code": "Broker Client Code",
                       "exchange": "Exchange",
                       "exchange_trading_symbol": "Trading Symbol",
                       "eq_isin": "EQ_ISIN",
                       "haircut": 'Haircut',
                       "total_quantity": "Total Quantity",
                       "t1_quantity": "T1 Quantity",
                       "collateral_quantity": "Collateral Quantity",
                       "buy_price": "Buy Price",
                       "buy_value": "Buy Value",
                       "last_price": "Last Price",
                       "current_value": "Current Value",
                       "pnl": "Pnl",
                       "pnl_pct": "Pnl %"
                       }, inplace=True)

    # print(df.head(10))
    return df


def export_order_book_df(request, order_status):
    # print("in export order book df")
    if order_status == "ALL":
        filtered_orders = BrokerOrderBookModel.objects.filter(
            client__master=request.user.trader_profile.master).select_related('client').values(
            "broker_order_id",
            "client__broker_client_code",
            "exchange",
            "exchange_trading_symbol",
            "transaction_type",
            "order_type",
            "order_price",
            "trigger_price",
            "order_quantity",
            "disclosed_quantity",
            "average_traded_price",
            "traded_quantity",
            "product_type",
            "order_timestamp",
            "status",
            "remarks"
        ).order_by("order_timestamp")

    elif order_status == "OPEN":
        prev_date = check_prev_trading_day()
        prev_datetime = datetime.combine(prev_date, time(16, 0, 0))
        filtered_orders = BrokerOrderBookModel.objects.filter(
            client__master=request.user.trader_profile.master,
            status=order_status,
            order_timestamp__gte=timezone.make_aware(prev_datetime)).select_related('client').values(
            "broker_order_id",
            "client__broker_client_code",
            "exchange",
            "exchange_trading_symbol",
            "transaction_type",
            "order_type",
            "order_price",
            "trigger_price",
            "order_quantity",
            "disclosed_quantity",
            "average_traded_price",
            "traded_quantity",
            "product_type",
            "order_timestamp",
            "status",
            "remarks"
        ).order_by("order_timestamp")

    else:
        filtered_orders = BrokerOrderBookModel.objects.filter(
            client__master=request.user.trader_profile.master, status=order_status, order_timestamp__date = timezone.localdate()).select_related('client').values(
            "broker_order_id",
            "client__broker_client_code",
            "exchange",
            "exchange_trading_symbol",
            "transaction_type",
            "order_type",
            "order_price",
            "trigger_price",
            "order_quantity",
            "disclosed_quantity",
            "average_traded_price",
            "traded_quantity",
            "product_type",
            "order_timestamp",
            "status",
            "remarks"
        ).order_by("order_timestamp")
    df = pd.DataFrame(list(filtered_orders))

    if not df.empty:
        # df["order_timestamp"] = df["order_timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
        df["order_timestamp"] = (
            pd.to_datetime(df["order_timestamp"], utc=True)
            .dt.tz_convert("Asia/Kolkata")
            .dt.strftime("%Y-%m-%d %H:%M:%S")
        )
        # df["order_timestamp"] = df["order_timestamp"].apply(lambda x: x.astimezone(ZoneInfo("Asia/Kolkata")).strftime("%Y-%m-%d %H:%M:%S"))

    df.rename(columns={"client__broker_client_code": "Broker Client Code",
                       "broker_order_id": "Broker Order Id",
                       "exchange": "Exchange",
                       "exchange_trading_symbol": "Trading Symbol",
                       "transaction_type": "Transaction Type",
                       "order_type": "Order Type",
                       "order_price": "Order Price",
                       "trigger_price": "Trigger Price",
                       "order_quantity": "Order Quantity",
                       "disclosed_quantity": "Disclosed Quantity",
                       "average_traded_price": "Average Traded Price",
                       "traded_quantity": "Traded Quantity",
                       "product_type": "Product Type",
                       "order_timestamp": "Order Timestamp",
                       "status": "Status",
                       "remarks": "Remarks"
                       }, inplace=True)

    print(f" order status = {order_status}")
    print(f"df = {df}")
    return df


def all_order(request):
    all_order_df = export_order_book_df(request, "ALL")
    return all_order_df


def open_order(request):
    open_order_df = export_order_book_df(request, "OPEN")
    return open_order_df


def completed_orders(request):
    completed_orders_df = export_order_book_df(request, "COMPLETED")
    return completed_orders_df

def cancelled_orders(request):
    cancelled_orders_df = export_order_book_df(request, "CANCELLED")
    return cancelled_orders_df

def rejected_orders(request):
    rejected_orders_df = export_order_book_df(request, "REJECTED")
    return rejected_orders_df

def export_bulk_orders_df(request):
    filtered_bulk_order = BulkOrderModel.objects.filter(client__master=request.user.trader_profile.master).select_related('client').values(
        "client__broker_client_code",
        "exchange_trading_symbol",
        "exchange",
        "transaction_type",
        "order_type",
        "order_price",
        "trigger_price",
        "order_quantity",
        "disclosed_quantity",
        "product_type",
        "validity"
    )
    df = pd.DataFrame(list(filtered_bulk_order))
    df.rename(columns={"client__broker_client_code": "Broker Client Code",
                       "exchange": "Exchange",
                       "exchange_trading_symbol": "Trading Symbol",
                       "transaction_type": "Transaction Type",
                       "order_type": "Order Type",
                       "order_price": "Order Price",
                       "trigger_price": "Trigger Price",
                       "order_quantity": "Order Quantity",
                       "disclosed_quantity": "Disclosed Quantity",
                       "product_type": "Product Type",
                       "validity": "Validity"
                       }, inplace=True)
    return df


def export_position_book_df(request):
    filtered_positions = BrokerPositionBookModel.objects.filter(
        client__master=request.user.trader_profile.master).select_related('client').values(
        "client__broker_client_code",
        "exchange",
        "exchange_trading_symbol",
        "product_type",
        "buy_quantity",
        "buy_price",
        # "buy_value",
        "sell_quantity",
        "sell_price",
        # "sell_value",
        "net_quantity",
        "net_value",
        "last_price",
        "pnl"
    )
    # print(filtered_positions)
    df = pd.DataFrame(list(filtered_positions))
    # rename column
    df.rename(columns={"client__broker_client_code": "client_code"}, inplace=True)
    # print(df.head(10))
    return df


def export_margin_df(request):
    filtered_margin = BrokerMarginStatementModel.objects.filter(
        client__master=request.user.trader_profile.master, statement_date = datetime.today().date()).select_related('client').values(
        "client__broker_client_code",
        "client__user__full_name",
        "client__broker_name",
        "initial_margin",
        "cash_margin",
        "collateral_value",
        "notional_cash",
        "margin_used",
        "available_margin",
        "total_margin"
    )
    # print(filtered_positions)
    df = pd.DataFrame(list(filtered_margin))
    # rename column
    df.rename(columns={"client__broker_client_code": "Broker Client Code",
                       "client__user__full_name": "Client Name",
                       "client__broker_name": "Broker Name",
                       "statement_date": "Statement Date",
                       "initial_margin": "Initial Margin",
                       "cash_margin": "Cash Margin",
                       "collateral_value": "Collateral Value",
                       "notional_cash": "Notional Cash",
                       "margin_used": "Margin Used",
                       "available_margin": "Available Margin",
                       "total_margin": "Total Margin"
                       }, inplace=True)
    return df



EXPORT_HANDLERS = {
    "Holdings": export_holding_book_df,
    "Positions": export_position_book_df,
    "Orders": all_order,
    "OpenOrders" : open_order,
    "CompletedOrders": completed_orders,
    "CanceledOrders": cancelled_orders,
    "RejectedOrders": rejected_orders,
    "BulkOrders": export_bulk_orders_df,
    "Margin": export_margin_df
}