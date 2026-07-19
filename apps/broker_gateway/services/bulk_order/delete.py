from rest_framework.response import Response
from rest_framework import status
from apps.broker_gateway.models import BulkOrderModel

def delete_orders(request):
    order_ids = request.data.get("order_list", [])
    print(f"order_ids : {order_ids}")
    count, _ = BulkOrderModel.objects.filter(id__in=order_ids).delete()
    return Response({'bulk_orders': [count]}, status=status.HTTP_200_OK)
