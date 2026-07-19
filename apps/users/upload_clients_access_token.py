import json

import pandas as pd
from rest_framework.response import Response
from rest_framework import status
from collections import defaultdict
from apps.users.models import ClientProfile


def upload_client_tokens_by_excel(request):
    file_obj = request.FILES.get("client_data_file")

    if not file_obj:
        return Response({"detail": "No File Provided"}, status=status.HTTP_400_BAD_REQUEST)

    try:

        access_token_empty_dict = defaultdict(list)
        client_token_df = pd.read_excel(file_obj, sheet_name=None)
        print("client_token_df")
        print(client_token_df)

        for sheet_name, df in client_token_df.items():
            broker_name = sheet_name.upper()
            print("broker_name", broker_name)
            for i , row in df.iterrows():
                broker_client_code = str(row["client_code"]).strip().upper()
                token_status = str(row["status"]).strip().upper()

                if token_status == "SUCCESS":
                    try:
                        client = ClientProfile.objects.get(broker_client_code=broker_client_code, broker_name=broker_name)

                        broker_details_extra_fields = client.broker_details_extra_fields
                        broker_details_extra_fields["access_token"] = row["access_token"]
                        client.broker_details_extra_fields = broker_details_extra_fields
                        client.save()
                    except ClientProfile.DoesNotExist:
                        access_token_empty_dict[broker_name].append({broker_client_code : "CLIENT NOT FOUND"})
                else:
                    access_token_empty_dict[broker_name].append({broker_client_code : row["error"]})

        return access_token_empty_dict

    except Exception as e:
        return str(e)
