from datetime import datetime, date
import uuid
from django.db import models
from django.core.exceptions import ValidationError
from apps.users.models import ClientProfile, CustomUser

# Create your models here.

class InstrumentMasterModel(models.Model):

    exchange = models.CharField(max_length = 10, default = 'NSE')
    exchange_token = models.CharField(max_length = 20, default = '00000')
    exchange_trading_symbol = models.CharField(max_length = 50, default = 'exchange_trading_symbol')

    symbol = models.CharField(max_length = 50, default = 'symbol')
    instrument_type = models.CharField(max_length = 50, default = 'instrument_type')    # EQ | FO
    strike_price = models.FloatField(default=0)
    option_type = models.CharField(max_length = 50, default = 'option_type')    # EQ | FUT | CE | PE
    expiry_date = models.DateField(default = date(2020,1,1))

    lot_size = models.PositiveIntegerField(default=1)

    zerodha_instrument_token = models.CharField(max_length = 30, default = '00000')
    zerodha_trading_symbol = models.CharField(max_length = 50, default = 'ZERODHA')
    zerodha_segment = models.CharField(max_length = 30, default="NSE")

    angel_one_trading_symbol = models.CharField(max_length = 50, default = 'ANGELONE')

    progressive_trading_symbol = models.CharField(max_length=50, default='PROGRESSIVE')

    eq_isin = models.CharField(max_length=50, default='ISIN')

    nfo_freeze_quantity = models.IntegerField(default=1)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['exchange','exchange_token','zerodha_segment'], name='unique_instrument_entry')]

    @property
    def price_data_redis_key(self):
        if self.zerodha_segment == "INDICES":
            return f"{self.exchange_token}_INDICES_{self.exchange}"
        else:
            return f"{self.exchange_token}_{self.exchange}"

    def __str__(self):
        return f'{self.exchange} {self.exchange_token} {self.zerodha_segment} {self.exchange_trading_symbol}'
    
class BrokerOrderBookModel(models.Model):
    
    broker_order_id = models.CharField(max_length=100, default='101')
    exchange_order_id = models.BigIntegerField(default=1)
    
    client = models.ForeignKey(ClientProfile, on_delete=models.CASCADE)
    exchange = models.CharField(max_length = 10, default = 'NSE')
    exchange_token = models.CharField(max_length = 20, default = '00000')
    exchange_trading_symbol = models.CharField(max_length = 50, default = 'exchange_trading_symbol')

    symbol = models.CharField(max_length = 50, default = 'symbol')
    instrument_type = models.CharField(max_length = 50, default = 'instrument_type')    # EQ | FO
    strike_price = models.FloatField(default=0)
    option_type = models.CharField(max_length = 50, default = 'option_type')    # EQ | FUT | CE | PE
    expiry_date = models.DateField(default = date(2020,1,1))

    transaction_type = models.CharField(max_length = 20, default = "BUY | SELL")

    is_amo = models.BooleanField(default=False)

    order_type = models.CharField(max_length = 20, default="LIMIT")
    order_price = models.FloatField(default=0)
    trigger_price = models.FloatField(default=0)
    order_quantity = models.PositiveIntegerField(default=0)
    disclosed_quantity = models.PositiveIntegerField(default=0)

    average_traded_price = models.FloatField(default=0)
    traded_quantity = models.PositiveIntegerField(default=0)

    product_type = models.CharField(max_length=20, default='DELIVERY')

    validity = models.CharField(max_length=20, default="DAY")

    order_timestamp = models.DateTimeField(default=datetime(2020, 1, 1, 12, 0, 0))

    status = models.CharField(max_length=50, default='OPEN')
    remarks = models.CharField(max_length=1000, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['broker_order_id','client'], name='unique_broker_order_book_entry')]

    def __str__(self):
        return f"{self.broker_order_id} | {self.client} | {self.exchange_trading_symbol} | {self.order_timestamp.strftime('%d-%b-%Y %H:%M:%S%z')}"

class ArchivedBrokerOrderBookModel(models.Model):
    
    broker_order_id = models.CharField(max_length=100, default='101')
    exchange_order_id = models.BigIntegerField(default=1)
    
    client = models.ForeignKey(ClientProfile, on_delete=models.CASCADE)
    
    exchange = models.CharField(max_length = 10, default = 'NSE')
    exchange_token = models.CharField(max_length = 20, default = '00000')
    exchange_trading_symbol = models.CharField(max_length = 50, default = 'exchange_trading_symbol')

    symbol = models.CharField(max_length = 50, default = 'symbol')
    instrument_type = models.CharField(max_length = 50, default = 'instrument_type')    # EQ | FO
    strike_price = models.FloatField(default=0)
    option_type = models.CharField(max_length = 50, default = 'option_type')    # EQ | FUT | CE | PE
    expiry_date = models.DateField(default = date(2020,1,1))

    transaction_type = models.CharField(max_length = 20, default = "BUY | SELL")

    order_type = models.CharField(max_length = 20, default="LIMIT")
    order_price = models.FloatField(default=0)
    trigger_price = models.FloatField(default=0)
    order_quantity = models.PositiveIntegerField(default=0)
    disclosed_quantity = models.PositiveIntegerField(default=0)

    average_traded_price = models.FloatField(default=0)
    traded_quantity = models.PositiveIntegerField(default=0)

    product_type = models.CharField(max_length=20, default='DELIVERY')

    order_timestamp = models.DateTimeField(default=datetime(2020, 1, 1, 12, 0, 0))

    status = models.CharField(max_length=50, default='OPEN')
    remarks = models.CharField(max_length=1000, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['broker_order_id','client','order_timestamp'], name='unique_archived_broker_order_book_entry')]

    def __str__(self):
        return f"{self.broker_order_id} | {self.client} | {self.exchange_trading_symbol} | {self.order_timestamp.strftime('%d-%b-%Y %H:%M:%S%z')}"

class BrokerTradeBookModel(models.Model):

    broker_order_id = models.CharField(max_length=100, default='101')
    exchange_order_id = models.BigIntegerField(default=1)
    broker_trade_id = models.BigIntegerField(default=1)
    
    client = models.ForeignKey(ClientProfile, on_delete=models.CASCADE)
    exchange = models.CharField(max_length = 10, default = 'NSE')
    exchange_token = models.CharField(max_length = 20, default = '00000')
    exchange_trading_symbol = models.CharField(max_length = 50, default = 'exchange_trading_symbol')

    symbol = models.CharField(max_length = 50, default = 'symbol')
    instrument_type = models.CharField(max_length = 50, default = 'instrument_type')    # EQ | FO
    strike_price = models.FloatField(default=0)
    option_type = models.CharField(max_length = 50, default = 'option_type')    # EQ | FUT | CE | PE
    expiry_date = models.DateField(default = date(2020,1,1))

    transaction_type = models.CharField(max_length = 20, default = "BUY | SELL")

    traded_price = models.FloatField(default=0)
    traded_quantity = models.PositiveIntegerField(default=0)

    product_type = models.CharField(max_length=20, default='DELIVERY')

    trade_timestamp = models.DateTimeField(default=datetime(2020, 1, 1, 12, 0, 0))

    class Meta:
        constraints = [models.UniqueConstraint(fields=['broker_order_id','broker_trade_id','client','trade_timestamp'], name='unique_broker_trade_book_entry')]

    def __str__(self):
        return f"{self.broker_order_id} | {self.broker_trade_id} | {self.client} | {self.exchange_trading_symbol} | {self.trade_timestamp.strftime('%d-%b-%Y %H:%M:%S%z')}"

class BrokerPositionBookModel(models.Model):
    
    client = models.ForeignKey(ClientProfile, on_delete=models.CASCADE)

    exchange = models.CharField(max_length = 10, default = 'NSE')
    exchange_token = models.CharField(max_length = 20, default = '00000')
    exchange_trading_symbol = models.CharField(max_length = 50, default = 'exchange_trading_symbol')

    symbol = models.CharField(max_length = 50, default = 'symbol')
    instrument_type = models.CharField(max_length = 50, default = 'instrument_type')    # EQ | FO
    strike_price = models.FloatField(default=0)
    option_type = models.CharField(max_length = 50, default = 'option_type')    # EQ | FUT | CE | PE
    expiry_date = models.DateField(default = date(2020,1,1))

    product_type = models.CharField(max_length=20, default='DELIVERY')

    buy_quantity = models.IntegerField(default=0)
    buy_price = models.FloatField(default=0)
    buy_value = models.FloatField(default=0)

    sell_quantity = models.IntegerField(default=0)
    sell_price = models.FloatField(default=0)
    sell_value = models.FloatField(default=0)

    net_quantity = models.IntegerField(default=0)
    net_value = models.FloatField(default=0)

    last_price = models.FloatField(default=0)

    pnl = models.FloatField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['client','exchange', 'exchange_token','product_type'], name='unique_broker_position_book_entry')]

    def __str__(self):
        return f"{self.client} | {self.exchange_trading_symbol} | {self.net_quantity} | {self.pnl}"

class BrokerHoldingBookModel(models.Model):

    client = models.ForeignKey(ClientProfile, on_delete=models.CASCADE)

    exchange = models.CharField(max_length = 10, default = 'NSE')
    exchange_token = models.CharField(max_length = 20, default = '00000')
    exchange_trading_symbol = models.CharField(max_length = 50, default = 'exchange_trading_symbol')

    eq_isin = models.CharField(max_length=50, default='ISIN')
    haircut = models.IntegerField(default=0)

    total_quantity = models.IntegerField(default=0)
    t1_quantity = models.IntegerField(default=0)
    collateral_quantity = models.IntegerField(default=0)

    buy_price = models.FloatField(default=0)
    buy_value = models.FloatField(default=0)

    last_price = models.FloatField(default=0)

    current_value = models.FloatField(default=0)
    pnl = models.FloatField(default=0)
    pnl_pct = models.FloatField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['client','exchange','eq_isin'], name='unique_broker_holding_book_entry')]

    def __str__(self):
        return f"{self.client} | {self.exchange_trading_symbol} | {self.eq_isin} | {self.pnl}"

class BrokerMarginStatementModel(models.Model):

    client = models.ForeignKey(ClientProfile, on_delete=models.CASCADE)
    statement_date = models.DateField()

    initial_margin = models.IntegerField(default=0)
    cash_margin = models.IntegerField(default=0)
    collateral_value = models.IntegerField(default=0)
    notional_cash = models.IntegerField(default=0)
    margin_used = models.IntegerField(default=0)
    available_margin = models.IntegerField(default=0)
    total_margin = models.IntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['client','statement_date'], name='unique_broker_margin_statement_entry')]

    def __str__(self):
        return f"{self.client} | {self.statement_date} | {self.initial_margin}"

class BulkOrderModel(models.Model):
    ORDER_VALIDITY = (('DAY', 'DAY'), ('IOC', 'IOC'))

    client = models.ForeignKey(ClientProfile, on_delete=models.CASCADE)
    
    exchange = models.CharField(max_length = 10, default = 'NSE')
    exchange_trading_symbol = models.CharField(max_length = 50, default = 'exchange_trading_symbol')

    transaction_type = models.CharField(max_length = 20, default = "BUY | SELL")

    order_type = models.CharField(max_length = 20, default="LIMIT")
    order_price = models.FloatField(default=0)
    trigger_price = models.FloatField(default=0)
    order_lot = models.PositiveIntegerField(default=0)
    order_quantity = models.PositiveIntegerField(default=0)
    disclosed_quantity = models.PositiveIntegerField(default=0)

    product_type = models.CharField(max_length=20, default='DELIVERY')
    validity = models.CharField(choices=ORDER_VALIDITY, max_length=5, default="DAY")
    created_at = models.DateTimeField(auto_now_add=True, null=True, blank=True)


    def __str__(self):
        return f"{self.client} | {self.exchange_trading_symbol} | {self.transaction_type} | {self.order_quantity}"



class BasketCollectionsModel(models.Model):
    id=models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    basket_name = models.CharField(max_length=50)
    master = models.ForeignKey(CustomUser, on_delete=models.CASCADE, limit_choices_to={'role':'MASTER'}, related_name='baskets')
    client = models.ManyToManyField(ClientProfile, through="BasketClientModel", related_name='baskets')
    description = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['master', 'basket_name'],
                name='unique_master_basket_name',
            )
        ]
        ordering = ['-created_at']

    def __str__(self):
        return "%s" % self.id

class BasketClientModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    basket_id = models.ForeignKey(BasketCollectionsModel, on_delete=models.CASCADE, related_name="basket_clients")
    client_id = models.ForeignKey(ClientProfile, on_delete=models.CASCADE, related_name='client_basket_links')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['basket_id', 'client_id'],
                name="unique_client_per_basket")
        ]
    def __str__(self):
        return "%s" % self.id

    def clean(self):
        if self.basket_id.master_id != self.client_id.master_id:
            raise ValidationError(
                "Client does not belong to the same master as the basket."
            )

    def save(self, *args, **kwargs):
        self.full_clean()  # ensures clean() runs
        super().save(*args, **kwargs)
