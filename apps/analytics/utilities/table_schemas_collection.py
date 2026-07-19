
order_book_columns = [
    { "key": "broker_client_code", "label": "Client Code", "sortable": True },
    { "key": "exchange_trading_symbol", "label": "Trading Symbol", "sortable": True },
    { "key": "order_price", "label": "Order Price", "sortable": True },
    {"key": "transaction_type", "label": "Transaction", "sortable": True},
    { "key": "order_quantity", "label": "Order QTY", "sortable": True },
    { "key": "traded_quantity", "label": "Traded QTY", "sortable": True },
    { "key": "disclosed_quantity", "label": "Disclosed QTY", "sortable": True },
    { "key": "status", "label": "Status", "sortable": True},
    { "key": "order_type", "label": "Order Type", "sortable": True },
    { "key": "product_type", "label": "Product", "sortable": True },
    { "key": "exchange", "label": "Exchange", "sortable": True },
    { "key": "order_timestamp", "label": "TimeStamp", "sortable": True},
    { "key": "remarks", "label": "Remarks", "sortable": True, "styles": { "fontWeight": "600" }}
]

trade_book_columns = [
    { "key": "broker_client_code", "label": "Client Code", "sortable": True },
    { "key": "exchange_trading_symbol", "label": "Trading Symbol", "sortable": True },
    { "key": "exchange", "label": "Exchange", "sortable": True },
    { "key": "transaction_type", "label": "Transaction", "sortable": True },
    { "key": "product_type", "label": "Product Type", "sortable": True },
    { "key": "traded_price", "label": "Traded Price", "sortable": True },
    { "key": "traded_quantity", "label": "Traded Qty", "sortable": True },
    { "key": "lot_size", "label": "Lot Size", "sortable": True },
    { "key": "trade_timestamp", "label": "Trade Time", "sortable": True, "styles": { "fontWeight": "600" }}
]

position_book_columns = [
    { "key": "broker_client_code", "label": "Client Code", "sortable": True },
    { "key": "exchange_trading_symbol", "label": "Trading Symbol", "sortable": True },
    { "key": "last_price", "label": "Search LTP", "sortable": True },
    {"key": "buy_price", "label": "Buy Price", "sortable": True},
    { "key": "buy_quantity", "label": "Buy QTY", "sortable": True },
    { "key": "sell_price", "label": "Sell Price", "sortable": True },
    { "key": "sell_quantity", "label": "Sell QTY", "sortable": True },
    { "key": "net_quantity", "label": "Net QTY", "sortable": True },
    { "key": "net_value", "label": "Net Value", "sortable": True },
    {"key": "pnl", "label": "PnL", "sortable": True},
    { "key": "product_type", "label": "Product Type", "sortable": True, "styles": { "fontWeight": "600" } }
]

holding_book_columns = [
    { "key": "broker_client_code", "label": "Client Code", "sortable": True },
    { "key": "exchange_trading_symbol", "label": "Trading Symbol", "sortable": True },
    { "key": "exchange", "label": "Exchange", "sortable": True },
    { "key": "eq_isin", "label": "ISIN", "sortable": True },
    { "key": "total_quantity", "label": "Total Qty", "sortable": True },
    { "key": "t1_quantity", "label": "T1 Qty", "sortable": True },
    { "key": "collateral_quantity", "label": "Collateral Qty", "sortable": True },
    { "key": "buy_price", "label": "Buy Price", "sortable": True },
    { "key": "buy_value", "label": "Buy Value", "sortable": True },
    { "key": "last_price", "label": "Search LTP", "sortable": True },
    { "key": "current_value", "label": "Current Value", "sortable": True },
    { "key": "pnl", "label": "PnL", "sortable": True },
    { "key": "pnl_pct", "label": "PnL %", "sortable": True},
    { "key": "haircut", "label": "Haircut", "sortable": True, "styles": { "fontWeight": "600" } }
]

bulk_order_columns = [
    { "key": "broker_client_code", "label": "Client Code", "sortable": True },
    { "key": "exchange_trading_symbol", "label": "Trading Symbol", "sortable": True },
    { "key": "exchange", "label": "Exchange", "sortable": True },
    {"key": "transaction_type", "label": "Transaction", "sortable": True },
    { "key": "order_type", "label": "Order Type", "sortable": True },
    { "key": "order_price", "label": "Order Price", "sortable": True },
    { "key": "trigger_price", "label": "Trigger Price", "sortable": True },
    { "key": "order_quantity", "label": "Order QTY", "sortable": True },
    { "key": "order_lot", "label": "Order QTY", "sortable": True },
    { "key": "disclosed_quantity", "label": "Disclosed QTY", "sortable": True },
    { "key": "product_type", "label": "Product", "sortable": True },
    { "key": "created_at", "label": "TimeStamp", "sortable": True},
    { "key": "validity", "label": "Validity", "sortable": True, "styles": { "fontWeight": "600" } },
]



TABLE_MAP = {
    "order_book_columns": order_book_columns,
    "trade_book_columns": trade_book_columns,
    "position_book_columns" : position_book_columns,
    "holding_book_columns" : holding_book_columns,
    "bulk_order_columns": bulk_order_columns
}