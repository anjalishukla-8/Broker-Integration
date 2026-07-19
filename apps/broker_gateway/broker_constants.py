instrument_file_parent_path = 'apps/media/instrument_master'

# NSE Bhav Copy
nse_bhav_copy_file_path = f'{instrument_file_parent_path}/nse_bhav_copy.csv'

# BSE Bhav Copy
bse_bhav_copy_file_path = f'{instrument_file_parent_path}/bse_bhav_copy.csv'

# NFO Bhav Copy
nfo_bhav_copy_file_path = f'{instrument_file_parent_path}/nfo_bhav_copy.csv'

# Angel One
angel_one_instrument_master_file_path = f'{instrument_file_parent_path}/angel_one_instrument_master.csv'

# # MotilalOswal
# MotilalOswalInstrumentFilePath = f'{instrument_file_parent_path}/MotilalOswalInstruments.csv'

# NuvamWealth
nuvama_wealth_instrument_master_file_path = f'{instrument_file_parent_path}/nuvama_wealth_instrument_master.csv'

# # Progressive
# ProgressiveInstrumentFilePath = f'{instrument_file_parent_path}/ProgressiveInstruments.csv'

# Zerodha
zerodha_instrument_master_file_path = f'{instrument_file_parent_path}/zerodha_instrument_master.csv'

infinn_instrument_master_file_path = f'{instrument_file_parent_path}/ProgressiveInstruments.csv'

# --------------------------------------------------------------------------------------------------
# - - REDIRECT URLS - -
# --------------------------------------------------------------------------------------------------
angelone_register_redirect_url = "https://backend.wealthtech.testing.kniwealth.com/api/broker-gateway/broker/callback/"
# zerodha_register_redirect_url = "http://127.0.0.1:9000/api/broker-gateway/broker/callback/zerodha/?client_code=ISS257"

# register_redirect_url = "http://127.0.0.1:9000/api/broker-gateway/broker/callback/"
register_redirect_url = "https://backend.wealthtech.testing.kniwealth.com/api/broker-gateway/broker/callback/"



# ---------------------------------------------------------------------------------------------------
# -- BROKER LOGIN URLS --
# ---------------------------------------------------------------------------------------------------

# https://smartapi.angelone.in/publisher-login?api_key=bcr2TjkO&state=statevariable

angelone_login_url = "https://smartapi.angelone.in/publisher-login?api_key={api_key}&state=statevariable"
zerodha_login_url = "https://kite.zerodha.com/connect/login?v=3&api_key={api_key}"


# ---------------------------------------------------------------------------------------------------
# -- VAR CONSTANTS --
# ---------------------------------------------------------------------------------------------------

VALIDITY_DAY='DAY'
VALIDITY_IOC='IOC'
BUY = "BUY"
SELL = "SELL"
DELIVERY = "DELIVERY"
INTRADAY = "INTRADAY"