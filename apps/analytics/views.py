from django.shortcuts import render
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from apps.users.permissions import IsMaster, IsTrader
from rest_framework.response import Response
from rest_framework import status
import pandas as pd
import io
from django.http import HttpResponse
from apps.analytics.utilities.table_schemas_collection import TABLE_MAP
from apps.analytics.utilities.export_excel_collections import EXPORT_HANDLERS

# Create your views here.


@api_view(['GET'])
@permission_classes([IsAuthenticated, (IsMaster | IsTrader)])
def table_schemas(request, *args, **kwargs):
    table_name = kwargs.get('table_name')
    table = TABLE_MAP.get(table_name)

    if table is None:
        return Response(
                [{
                "error": f"Schema '{table_name}' not found.",
                "available_tables": list(TABLE_MAP.keys())
                }]
            , status= status.HTTP_400_BAD_REQUEST
        )
    return Response(table, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated, (IsMaster | IsTrader)])
def download_excel(request, export_type):
    data_mapping_handler = EXPORT_HANDLERS.get(export_type)
    if not data_mapping_handler:
        return HttpResponse("Invalid export type", status=400)

    df = data_mapping_handler(request)

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
        df.to_excel(writer, index=False)

    response = HttpResponse(
        output.getvalue(),
        content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

    response["Content-Disposition"] = f'attachment; filename="{export_type}.xlsx"'
    response["Access-Control-Expose-Headers"] = "Content-Disposition"

    return response