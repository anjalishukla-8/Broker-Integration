from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken
from .broker_requirements import BROKER_FIELD_SCHEMAS
from .models import TraderProfile, ClientProfile, MasterProfile
from .serializers import TraderCreateSerializer, TraderUpdateSerializer, ClientCreateSerializer, ClientUpdateSerializer, \
    PasswordChangeSerializer, CustomUserCreateSerializer
from .permissions import IsMaster, IsTrader
from rest_framework.permissions import AllowAny
from apps.users import constants
from apps.users.upload_clients_access_token import upload_client_tokens_by_excel
from ..broker_gateway.tasks import common_all_broker_fetch_data_v1

User = get_user_model()


@api_view(["POST"])
@permission_classes([AllowAny])
def register_user(request):
    """
    Register a new user
    Args:
        request: { username:str, full_name:str, email:str, password:str, password2:str, phone_number:str, role:str}

    Returns: {message:str, user_id:int, username:str, email:str, role:str}

    """
    serializer = CustomUserCreateSerializer(data=request.data)
    if serializer.is_valid():
        user = serializer.save()

        return Response(
            {
                "message": "User registered successfully",
                "user_id": user.id,
                "username": user.username,
                "email": user.email,
                "role": user.role,
            },
            status=status.HTTP_201_CREATED
        )

    return Response(
        serializer.errors,
        status=status.HTTP_400_BAD_REQUEST
    )


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def logout_view(request):
    try:
        refresh_token = request.data['refresh']
        token = RefreshToken(refresh_token)
        token.blacklist()
        return Response({"message":"User Logout Successfully"},status=status.HTTP_205_RESET_CONTENT)
    except Exception as e:
        print(f"Error | {e}")
        return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)


# --- Master --- #

# @api_view(['GET', 'POST'])
# @permission_classes([IsAuthenticated])
# def create_master(request):
#     print("inside create Master")
#     if request.method == 'GET':
#         master = MasterProfile.objects.filter(user=request.user).values("id",
#                                                                         "user_id",
#                                                                         "user_id__username",
#                                                                         "user_id__email",
#                                                                         "user_id__full_name",
#                                                                         "user_id__role",
#                                                                         "user_id__phone_number").first()
#         return Response(master, status=status.HTTP_200_OK)
#
#     if request.method == 'POST':
#         if MasterProfile.objects.filter(user = request.user).exists():
#             return Response({"message": "Master Already Exists"}, status=status.HTTP_400_BAD_REQUEST)
#         if TraderProfile.objects.filter(user = request.user).exists():
#             return Response({"message": "Trader Already Exists"}, status=status.HTTP_400_BAD_REQUEST)
#         try:
#             with transaction.atomic():
#                 master = MasterProfile.objects.create(user=request.user)
#                 trader = TraderProfile.objects.create(user=request.user, master=request.user)
#                 return Response({"message": f"Master/Trader created Successfully {master}/{trader}"}, status=status.HTTP_201_CREATED)
#         except Exception as e:
#             return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
#     return Response({"message": f"{request.method} Method not found"}, status=status.HTTP_400_BAD_REQUEST)

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def get_user_data(request):
    print("GET USER HEADERS", request.headers)
    try:
        # common_all_broker_fetch_data_v1()
        user = get_user_model().objects.filter(id=request.user.id).values("id","username","email","full_name","role","last_login").first()
        return Response(user, status=status.HTTP_200_OK)
    except Exception as e:
        print(f"Error In GetUser | {e}")
        return Response({"detail": "User Not Found"}, status=status.HTTP_400_BAD_REQUEST)


# ---- TRADERS ---- #

@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, IsMaster])
def trader_list_create(request):

    print("inside create trader")

    if request.method == 'GET':
        traders = TraderProfile.objects.filter(master=request.user)
        data = TraderCreateSerializer(traders, many=True).data
        return Response(data, status=status.HTTP_200_OK)

    if request.method == 'POST':
        data = request.data
        print(data)
        data["master_id"] = request.user.id
        print(data)
        serializer = TraderCreateSerializer(data=data)
        print("After Create View")
        if serializer.is_valid():
            trader = serializer.save()
            return Response(TraderCreateSerializer(trader).data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    return Response({"message": f"{request.method} Method not found"}, status=status.HTTP_400_BAD_REQUEST)


@api_view(['PUT', 'DELETE'])
@permission_classes([IsAuthenticated, IsMaster])
def trader_update_delete(request, trader_id):
    try:
        trader = TraderProfile.objects.get(id=trader_id, master=request.user)

    except TraderProfile.DoesNotExist:
        return Response({"detail": "Trader not found"}, status=status.HTTP_404_NOT_FOUND)

    if request.method == 'PUT':
        serializer = TraderUpdateSerializer(instance=trader, data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(TraderCreateSerializer(trader).data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    elif request.method == 'DELETE':
        trader.user.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(['PUT'])
@permission_classes([IsAuthenticated, IsMaster])
def change_trader_password(request, trader_id):
    try:
        trader = TraderProfile.objects.get(id=trader_id, master=request.user)
    except TraderProfile.DoesNotExist:
        return Response({"detail": "Trader not found"}, status=status.HTTP_404_NOT_FOUND)

    serializer = PasswordChangeSerializer(instance=trader.user, data=request.data)
    if serializer.is_valid():
        serializer.save()
        return Response({"detail": "Trader password updated successfully"})
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

# ---- CLIENTS ---- #

@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated, IsMaster])
def client_list_create(request):
    if request.method == 'GET':
        clients = ClientProfile.objects.filter(master=request.user)
        data = ClientCreateSerializer(clients, many=True).data
        return Response(data, status=status.HTTP_200_OK)

    if request.method == 'POST':

        data = request.data

        data["master_id"] = request.user.id

        serializer = ClientCreateSerializer(data=request.data)
        if serializer.is_valid():
            client = serializer.save()
            return Response(ClientCreateSerializer(client).data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['PUT', 'DELETE'])
@permission_classes([IsAuthenticated, IsMaster])
def client_update_delete(request, client_id):
    try:
        client = ClientProfile.objects.get(id=client_id, master=request.user)

    except ClientProfile.DoesNotExist:
        return Response({"detail": "Client not found"}, status=status.HTTP_404_NOT_FOUND)

    if request.method == 'PUT':
        serializer = ClientUpdateSerializer(instance=client, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return Response(ClientCreateSerializer(client).data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    elif request.method == 'DELETE':
        client.user.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
    else:
        return Response({"detail": "method not found"}, status=status.HTTP_404_NOT_FOUND)


@api_view(['PUT'])
@permission_classes([IsAuthenticated, IsMaster])
def change_client_password(request, client_id):
    try:
        client = ClientProfile.objects.get(id=client_id, master=request.user)
    except ClientProfile.DoesNotExist:
        return Response({"detail": "Client not found"}, status=status.HTTP_404_NOT_FOUND)

    serializer = PasswordChangeSerializer(instance=client.user, data=request.data)
    if serializer.is_valid():
        serializer.save()
        return Response({"detail": "Client password updated successfully"})

    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET'])
def broker_requirements(request):

    return Response({"schema" : BROKER_FIELD_SCHEMAS}, status=status.HTTP_200_OK)


@api_view(["GET"])
@permission_classes([AllowAny])
def verify_unique_username(request):
    username = request.query_params.get("username", "").lower()
    print(f"username  : {username}")

    if not username:
        return Response({"error": "username required"}, status=400)

    if len(username) < 6:
        return Response({"available": False})

    exists = User.objects.filter(username=username).exists()

    print(f"username : {username}, exists : {exists})")

    return Response({
        "available": not exists
    })


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsMaster])
def upload_tokens(request):
    response = upload_client_tokens_by_excel(request)
    return Response({"message": response}, status=status.HTTP_200_OK)
