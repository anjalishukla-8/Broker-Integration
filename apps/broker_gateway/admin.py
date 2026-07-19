from django.contrib import admin

# Register your models here.
from .models import BrokerOrderBookModel, ArchivedBrokerOrderBookModel, BrokerTradeBookModel, BrokerPositionBookModel, BrokerHoldingBookModel, BrokerMarginStatementModel, BulkOrderModel, BasketCollectionsModel, BasketClientModel, InstrumentMasterModel

# Register your models here.

class BrokerOrderBookModelAdmin(admin.ModelAdmin):
    list_display = ["broker_order_id", "client", "exchange_trading_symbol", "exchange", "status", "order_timestamp"]
    search_fields = ["broker_order_id", "exchange_trading_symbol", "exchange", "status", "order_timestamp"]
admin.site.register(BrokerOrderBookModel, BrokerOrderBookModelAdmin)

admin.site.register(ArchivedBrokerOrderBookModel)

class BrokerTradeBookModelAdmin(admin.ModelAdmin):
    list_display = ["broker_order_id","broker_trade_id", "client", "exchange_trading_symbol", "trade_timestamp"]
    search_fields = ["broker_order_id","broker_trade_id", "exchange_trading_symbol", "trade_timestamp"]
admin.site.register(BrokerTradeBookModel, BrokerTradeBookModelAdmin)

class BrokerPositionBookModelAdmin(admin.ModelAdmin):
    list_display = ["client", "exchange_trading_symbol", "net_quantity", "pnl"]
    search_fields = [ "exchange_trading_symbol", "net_quantity", "pnl"]
admin.site.register(BrokerPositionBookModel, BrokerPositionBookModelAdmin)

class BrokerHoldingBookModelAdmin(admin.ModelAdmin):
    list_display = ["client", "exchange_trading_symbol", "eq_isin", "pnl"]
    search_fields = ["exchange_trading_symbol", "eq_isin", "pnl"]
admin.site.register(BrokerHoldingBookModel, BrokerHoldingBookModelAdmin)

admin.site.register(BrokerMarginStatementModel)

class BulkOrderModelAdmin(admin.ModelAdmin):
    list_display = ['id', 'client', 'exchange_trading_symbol', 'transaction_type', 'order_quantity', 'created_at']
    search_fields = ['id', 'exchange_trading_symbol', 'transaction_type', 'order_quantity', 'created_at' ]

admin.site.register(BulkOrderModel, BulkOrderModelAdmin)

class BasketCollectionsModelAdmin(admin.ModelAdmin):
    list_display = ["id", "basket_name", "master", "master_id" , "created_at"]
    search_fields = ["id", "basket_name", "created_at"]
    readonly_fields = ("master_id",)
    def master_id(self, obj):
        return obj.master.id
admin.site.register(BasketCollectionsModel, BasketCollectionsModelAdmin)

class BasketClientsModelAdmin(admin.ModelAdmin):
    list_display = ["id", "basket_id", "basket_name", "client_id", "client_id_id", "created_at"]
    search_fields = ["id","created_at"]
    readonly_fields = ("basket_name", "client_id_id")

    def basket_name(self, obj):
        return obj.basket_id.basket_name

    def client_id_id(self, obj):
        return obj.client_id.id

admin.site.register(BasketClientModel, BasketClientsModelAdmin)

class InstrumentMasterModelAdmin(admin.ModelAdmin):
    list_display = ["id", "exchange", "exchange_token", "zerodha_segment", "exchange_trading_symbol"]
    search_fields = ["exchange", "exchange_token", "zerodha_segment", "exchange_trading_symbol", "option_type"]

admin.site.register(InstrumentMasterModel, InstrumentMasterModelAdmin)