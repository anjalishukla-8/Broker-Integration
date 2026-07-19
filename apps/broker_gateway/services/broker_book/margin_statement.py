from django.db.models import OuterRef, Subquery

from rest_framework.response import Response
from rest_framework import status

from apps.broker_gateway.models import BrokerMarginStatementModel, InstrumentMasterModel

def get_margin_statement(request):
    
    latest_statement_pks = BrokerMarginStatementModel.objects.filter(
        client__master = request.user.trader_profile.master,
        client__is_active = True,
        client = OuterRef("client")
    ).order_by("-statement_date").values("pk")[:1]

    latest_statements = BrokerMarginStatementModel.objects.filter(
        pk = Subquery(latest_statement_pks)
    )

    statement_rows = []

    for statement in latest_statements:

        statement_rows.append({
            "broker_client_code" : statement.client.broker_client_code,

            "initial_margin" : statement.initial_margin,
            "cash_margin" : statement.cash_margin,
            "collateral_value" : statement.collateral_value,
            "notional_cash" : statement.notional_cash,
            "margin_used" : statement.margin_used,
            "available_margin" : statement.available_margin,
            "total_margin" : statement.total_margin
        })

    return Response({"statement_rows" : statement_rows}, status=status.HTTP_200_OK)        
