from apps.broker_gateway.models import BrokerOrderBookModel
from celery import shared_task
from django.utils import timezone
from datetime import datetime
from apps.broker_gateway.utilities.trading_holidays import skip_if_holiday


@shared_task
@skip_if_holiday
def cancel_all_open_orders():
    # This Task Will run at 4 PM Every Working Day
    print(f"cancel_all_open_orders task started at {datetime.now()} ...!")
    result = BrokerOrderBookModel.objects.filter(status="OPEN", order_timestamp__date = timezone.localdate()).update(status="CANCELLED")
    print(f"TOTAL CANCELLED OPEN ORDERS ARE : {result}")
    print(f"cancel_all_open_orders task end at {datetime.now()} ...!")

# cancel_all_open_orders.delay()

