import json
import pandas as pd
from datetime import datetime, date, timedelta
from functools import wraps
from celery.exceptions import Ignore
from dateutil.utils import today

from apps.broker_gateway.utilities.redis_connection import get_redis_client


def _check_holiday():
    return False
    # Get Holiday Info
    redis_client = get_redis_client()
    market_holiday_list = json.loads(redis_client.get("market_holiday_list"))
    market_holiday_df = pd.DataFrame(market_holiday_list)

    market_holiday_df["CalendarDate"] = pd.to_datetime(market_holiday_df["CalendarDate"], format="%Y-%m-%d").dt.date

    market_holiday_df = market_holiday_df.sort_values(by=["CalendarDate"], ascending=[True])

    curr_date = date.today()

    curr_date_entry = market_holiday_df[(market_holiday_df["CalendarDate"] == curr_date)].iloc[0]

    # logger.info(f"Curr Date Holiday Info: {curr_date_entry.to_dict()}", extra={"FunctionName": "MainFunction"})
    print(f"Curr Date Holiday Info: {curr_date_entry.to_dict()}")

    return curr_date_entry["IsHoliday"]

def _check_holiday_by_date(date_obj):

    # Get Holiday Info
    redis_client = get_redis_client()
    market_holiday_list = json.loads(redis_client.get("market_holiday_list"))
    market_holiday_df = pd.DataFrame(market_holiday_list)

    market_holiday_df["CalendarDate"] = pd.to_datetime(market_holiday_df["CalendarDate"], format="%Y-%m-%d").dt.date

    market_holiday_df = market_holiday_df.sort_values(by=["CalendarDate"], ascending=[True])

    curr_date_entry = market_holiday_df[(market_holiday_df["CalendarDate"] == date_obj)].iloc[0]

    print(f"This Date is Holiday : {curr_date_entry.to_dict()}")

    return curr_date_entry["IsHoliday"]


def check_prev_trading_day():
    prev_date = datetime.today().date()
    while True:
        prev_date -= timedelta(days=1)

        if not _check_holiday_by_date(prev_date):
            return prev_date



def skip_if_holiday(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if _check_holiday():
            print("Skipping Celery Task Due To Holiday..!")
            raise Ignore()
        return func(*args, **kwargs)
    return wrapper