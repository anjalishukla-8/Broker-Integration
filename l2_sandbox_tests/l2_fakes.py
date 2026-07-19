from datetime import date


class FakeUser:
    username = "testuser"


class FakeClient:
    broker_name = "TestBroker"
    broker_client_code = "TEST123"
    user = FakeUser()

    broker_details_extra_fields = {
        "client_id": "TEST123",
        "api_key": "DUMMY_KEY",
        "api_secret": "DUMMY_SECRET",
        "password": "DUMMY_PASS",
        "totp_key": "JBSWY3DPEHPK3PXP",
        "proxy_ip": "",
        "access_token": "DUMMY_ACCESS",
        # For Motilal
        "tfa": "DUMMY_TFA",
        "auth_token": "DUMMY_AUTH",
    }

    async def asave(self):
        pass

class FakeInstrument:
    def __init__(self, data=None):
        data = data or {}
        self.exchange = data.get("exchange", "NSE")
        self.exchange_token = data.get("exchange_token", "3045")
        self.exchange_trading_symbol = data.get("exchange_trading_symbol", "SBIN-EQ")
        self.symbol = data.get("symbol", "SBIN")
        self.instrument_type = data.get("instrument_type", "EQ")
        self.strike_price = data.get("strike_price", 0)
        self.option_type = data.get("option_type", "")
        self.expiry_date = data.get("expiry_date", date(2020, 1, 1))
        self.lot_size = data.get("lot_size", 1)
        self.eq_isin = data.get("eq_isin", "INE062A01020")