from apps.broker_gateway.broker_constants import register_redirect_url
from urllib.parse import urlencode


def get_redirect_url( broker_name, broker_client_code, master_username ):
    params = urlencode({"broker":broker_name, "client_code": broker_client_code, "mname": master_username})
    return f"{register_redirect_url}?{params}"
