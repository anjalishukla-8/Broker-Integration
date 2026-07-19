from .order_book import get_order_book
from .trade_book import get_trade_book
from .position_book import get_position_book
from .holding_book import get_holding_book
from .margin_statement import get_margin_statement

broker_book_handlers = {
    "order_book" : get_order_book,
    "trade_book" : get_trade_book,
    "position_book" : get_position_book,
    "holding_book" : get_holding_book,
    "margin_statement" : get_margin_statement
}
