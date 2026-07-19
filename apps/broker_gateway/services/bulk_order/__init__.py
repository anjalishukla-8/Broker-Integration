from .get import get_orders
from .place import place_orders
from .upload import upload_orders
from .modify import modify_orders
from .delete import delete_orders

bulk_order_action_handlers = {
    "get" : get_orders,
    "place" : place_orders,
    "upload" : upload_orders,
    "modify" : modify_orders,
    "delete" : delete_orders
}
