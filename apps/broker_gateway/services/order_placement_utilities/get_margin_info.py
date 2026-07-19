import json
import redis
import requests
from django.conf import settings

def get_margin_info(scrip_list):

    price_data_redis = redis.Redis.from_url(settings.PRICE_DATA_REDIS_URL)

    zerodha_creds = json.loads(price_data_redis.get('ZerodhaCreds'))

    zerodha_api_key = zerodha_creds[0]["API_Key"]
    zerodha_access_token = zerodha_creds[0]["AccessToken"]

    headers = {
        'X-Kite-Version' : '3',
        'Authorization': f'token {zerodha_api_key}:{zerodha_access_token}',
        'Content-Type': 'application/json'
    }

    margin_scrip_list = []

    for scrip in scrip_list:

        if scrip["product_type"].upper() == "DELIVERY" and scrip["exchange"] in ["BSE", "NSE"]:
            product = 'CNC'

        elif scrip['product_type'].upper() == 'MARGIN' and scrip['exchange'] in ["BSE", "NSE"]:
            product = 'MTF'

        elif scrip['product_type'].upper() == 'DELIVERY' and scrip['exchange'] == 'NFO':
            product = 'NRML'

        elif scrip['product_type'].upper() == 'INTRADAY':
            product = 'MIS'

        margin_scrip_list.append({
            'exchange' : scrip['exchange'],
            "tradingsymbol": scrip['trading_symbol'],
            "transaction_type": scrip['transaction_type'],
            "variety": "regular",
            "product": product,
            "order_type": "LIMIT",
            "quantity": int(scrip['input_quantity']) * int(scrip['lot_size']),
            "price": float(scrip['order_price']),
            "trigger_price": 0
        })

    response = requests.request("POST", "https://api.kite.trade/margins/basket", headers=headers, data=json.dumps(margin_scrip_list))

    initial_margin_required = response.json()['data']['initial']

    return {
        'initial_margin_required' : round(initial_margin_required['total'])
    }


    print(request.POST)

    TradeList = json.loads(request.POST['TradeList'])

    UnderlyingInstrumentToken = int(request.POST['UnderlyingInstrumentToken']) if request.POST['UnderlyingInstrumentToken'] != '' else ''

    try:
        StrategyInfo = CalculateStrategyBuilder(TradeList, UnderlyingInstrumentToken)

    except:

        traceback.print_exc()

        StrategyInfo = False

    try:
        
        MarginInfo = GetMarginInfo(TradeList)

    except:

        traceback.print_exc()

        MarginInfo = False

    return JsonResponse({'Status' : True, 'StrategyInfo' : StrategyInfo, 'MarginInfo' : MarginInfo})
