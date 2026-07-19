from apps.broker_gateway.broker_constants import angelone_login_url, zerodha_login_url
from urllib.parse import urlencode

def angelone_url(api_key):
    client_url = angelone_login_url
    print(f"BROKER_LOGIN_URL: {client_url}")
    return client_url.format(api_key=api_key)

def zerodha_url( api_key):
    client_url = zerodha_login_url
    print(f"BROKER_LOGIN_URL: {client_url}")
    return client_url.format(api_key=api_key)

BROKER_LOGIN_URL = {
        "ANGELONE":  angelone_url,
        "ZERODHA": zerodha_url
    }