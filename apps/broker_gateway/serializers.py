from click.core import batch
from rest_framework import serializers
from apps.broker_gateway.models import BulkOrderModel, BrokerTradeBookModel, BrokerMarginStatementModel, BasketCollectionsModel, BasketClientModel
from apps.users.models import CustomUser, ClientProfile
from datetime import datetime


class BulkOrderSerializer(serializers.ModelSerializer):
    class Meta:
        model = BulkOrderModel
        fields = "__all__"


class TradesSerializer(serializers.ModelSerializer):
    broker_client_code = serializers.CharField(source="client.broker_client_code")
    class Meta:
        model = BrokerTradeBookModel
        # fields = "__all__"
        fields = [
            "id",
            "broker_order_id",
            "exchange_order_id",
            "broker_trade_id",
            "exchange",
            "exchange_token",
            "exchange_trading_symbol",
            "symbol",
            "instrument_type",
            "strike_price",
            "option_type",
            "expiry_date",
            "transaction_type",
            "traded_price",
            "traded_quantity",
            "product_type",
            "trade_timestamp",
            "client",
            "broker_client_code"
    ]


class EmptyTradesSerializer(serializers.ModelSerializer):
    broker_client_code = serializers.CharField(source="client.broker_client_code")

    class Meta:
        model = BrokerTradeBookModel
        # fields = "__all__"
        fields = [
            "id",
            "broker_order_id",
            "exchange_order_id",
            "broker_trade_id",
            "exchange",
            "exchange_token",
            "exchange_trading_symbol",
            "symbol",
            "instrument_type",
            "strike_price",
            "option_type",
            "expiry_date",
            "transaction_type",
            "traded_price",
            "traded_quantity",
            "product_type",
            "trade_timestamp",
            "client",
            "broker_client_code"
    ]


class TradeBookUploadSerializer(serializers.Serializer):
    trades_file = serializers.FileField()

class ClientFundsSerializer(serializers.ModelSerializer):
    broker_client_code = serializers.CharField(source="client.broker_client_code")
    broker_name = serializers.CharField(source="client.broker_name")
    client_name = serializers.CharField(source="client.user.full_name")
    class Meta:
        model = BrokerMarginStatementModel
        fields = ['client','client_name', 'broker_client_code','broker_name', 'initial_margin', 'cash_margin', 'collateral_value', 'notional_cash','margin_used', 'available_margin', 'total_margin']
        read_only_fields = ['client','client_name', 'broker_client_code','broker_name', 'initial_margin', 'cash_margin', 'collateral_value', 'notional_cash','margin_used', 'available_margin', 'total_margin']


class BasketCreationSerializer(serializers.ModelSerializer):
    class Meta:
        model = BasketCollectionsModel
        fields = [
            'id',
            'basket_name',
            'description',
            'created_at'
        ]
        read_only_fields = ['id','created_at']
    def validate_basket_name(self, data):
        request = self.context.get('request')
        master_user = request.user.master_profile
        if BasketCollectionsModel.objects.filter(basket_name=data, master__username= master_user).exists():
            raise serializers.ValidationError("Basket Name Already Exists In This Master Account...! Please Use Another Basket Name.")
        return data

    def create(self, validated_data):
        request = self.context.get("request")
        master = request.user.master_profile
        master_obj = CustomUser.objects.get(username=master)
        basket = BasketCollectionsModel.objects.create(
            master=master_obj,
            **validated_data)
        basket.save()
        return basket


class AddClientsToBasketSerializer(serializers.Serializer):
    basket_id = serializers.UUIDField()

    client_ids = serializers.ListField(
        child=serializers.IntegerField(),
        allow_empty=False
    )

    def validate(self, data):
        request = self.context.get("request")
        master = request.user.master_profile
        # Get Master
        try:
            master_obj = CustomUser.objects.get(username=master)
        except CustomUser.DoesNotExist:
            raise serializers.ValidationError("Master Account Does Not Exist")

        # Validate is basket belong to same master
        try:
            basket = BasketCollectionsModel.objects.get(
                id=data["basket_id"],
                master=master_obj
            )
        except BasketCollectionsModel.DoesNotExist:
            raise serializers.ValidationError("Basket not found In This Master.")

        data["basket"] = basket

        # Validate clients belong to same master
        clients = ClientProfile.objects.filter(
            id__in=data["client_ids"],
            master=master_obj
        )

        if clients.count() != len(data["client_ids"]):
            raise serializers.ValidationError(
                "One or more clients do not belong to this master. No Client Added..!"
            )

        data["clients"] = clients
        return data

    def create(self, validated_data):
        basket = validated_data["basket"]
        clients = validated_data["clients"]

        BasketClientModel.objects.bulk_create(
            [
                BasketClientModel(
                    basket_id=basket,
                    client_id=client
                )
                for client in clients
            ],
            ignore_conflicts=True
        )
        return basket

class GetAllBasketsSerializer(serializers.ModelSerializer):
    broker_client_codes = serializers.SlugRelatedField(
        many=True,
        read_only=True,
        slug_field="broker_client_code",
        source="client"
    )

    class Meta:
        model = BasketCollectionsModel
        fields = [
            'id',
            'basket_name',
            'description',
            'broker_client_codes'
        ]

class GetAllBasketClientsSerializer(serializers.ModelSerializer):
    basket_name = serializers.CharField(source="basket_id.basket_name")
    broker_client_code = serializers.CharField(source="client_id.broker_client_code")
    available_margin = serializers.SerializerMethodField()
    class Meta:
        model = BasketClientModel
        fields =  [
            'id',
            'basket_id',
            'basket_name',
            'client_id',
            'broker_client_code',
            'created_at',
            'available_margin'
        ]

    def get_available_margin(self, obj):
        try:
            margin = BrokerMarginStatementModel.objects.filter(client=obj.client_id, statement_date = datetime.today().date()).values('available_margin').first()
            return margin
        except BrokerMarginStatementModel.DoesNotExist:
            return None


class GetAllClientsWithMarginSerializer(serializers.ModelSerializer):
    available_margin = serializers.SerializerMethodField()
    class Meta:
        model = ClientProfile
        fields = ['id', 'broker_client_code',  'available_margin']
        read_only_fields = ['id', 'broker_client_code', 'available_margin']

    def get_available_margin(self, obj):
        try:
            margin = BrokerMarginStatementModel.objects.filter(client=obj.id, statement_date = datetime.today().date()).values('available_margin').first()
            return margin
        except BrokerMarginStatementModel.DoesNotExist:
            return None