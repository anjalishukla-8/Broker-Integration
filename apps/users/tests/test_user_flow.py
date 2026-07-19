from django.contrib.auth import get_user_model
from django.urls import reverse

import json
import pytest
from rest_framework.test import APIClient

from apps.users.models import TraderProfile, ClientProfile

User = get_user_model()

pytestmark = pytest.mark.django_db

@pytest.fixture
def api_client():
    return APIClient()

@pytest.fixture
def create_master():
    return User.objects.create_user(
        username='master1', password='masterpass', role='MASTER',
        email='master@example.com', full_name='Master User')

@pytest.fixture
def create_trader(create_master):
    user = User.objects.create_user(
        username='trader1@master1', password='traderpass', role='TRADER',
        email='trader@example.com', full_name='Trader User')
    return TraderProfile.objects.create(user=user, master=create_master)

@pytest.fixture
def create_client(create_master):
    user = User.objects.create_user(
        username='CL123@master1', password='clientpass', role='CLIENT',
        email='client@example.com', full_name='Client User')
    return ClientProfile.objects.create(
        user=user,
        master=create_master,
        pan_number='ABCDE1234F',
        dob='1991-01-01',
        broker_name='ZERODHA',
        broker_client_code='CL123',
        broker_details_extra_fields={
            'trading_password' : 'Qwe@123',
            'api_key': 'qwerty',
            'api_secret' : 'ytrewq',
            'totp_key' : 'some_key',
            "proxy_ip" : "0"
        }
    )

@pytest.fixture
def master_tokens(api_client, create_master):
    url = reverse('token_obtain_pair')
    response = api_client.post(url, {'username': 'master1', 'password': 'masterpass'}, format="json")
    return response.data

@pytest.fixture
def trader_tokens(api_client, create_trader):
    url = reverse('token_obtain_pair')
    response = api_client.post(url, {'username': 'trader1@master1', 'password': 'traderpass'}, format="json")
    return response.data

@pytest.fixture
def client_tokens(api_client, create_client):
    url = reverse('token_obtain_pair')
    response = api_client.post(url, {'username': 'CL123@master1', 'password': 'clientpass'}, format="json")
    return response.data

# ----------------- AUTH -----------------

def test_authorized_login_logout(api_client, master_tokens):
    assert 'access' in master_tokens
    url = reverse('logout')
    res = api_client.post(url, {'refresh': master_tokens['refresh']}, HTTP_AUTHORIZATION=f"Bearer {master_tokens['access']}", format="json")
    assert res.status_code == 205

def test_unauthorized_login_logout(api_client):
    url = reverse('logout')
    res = api_client.post(url, {'refresh': 'invalidtoken'}, format="json")
    assert res.status_code == 401 or res.status_code == 400

# ----------------- TRADER CRUD -----------------

def test_master_create_trader_valid(api_client, master_tokens, create_master):
    assert User.objects.filter(username__contains='test.trader@master1').exists() == False

    url = reverse('trader_list_create')
    payload = {
        "full_name": "Test Trader",
        "email": "testtrader@example.com",
        "password": "testpass123",
        "password2": "testpass123",
        "master_id": create_master.id
    }
    res = api_client.post(url, payload, HTTP_AUTHORIZATION=f"Bearer {master_tokens['access']}", format="json")
    assert res.status_code == 201

def test_master_create_trader_password_mismatch(api_client, master_tokens, create_master):
    url = reverse('trader_list_create')
    payload = {
        "full_name": "Bad Trader",
        "email": "bad@example.com",
        "password": "123",
        "password2": "456",
        "master_id": create_master.id
    }
    res = api_client.post(url, payload, HTTP_AUTHORIZATION=f"Bearer {master_tokens['access']}", format="json")
    assert res.status_code == 400

def test_partial_payload_trader(api_client, master_tokens, create_master):
    url = reverse('trader_list_create')
    payload = {
        "full_name": "Partial Trader",
        "password": "pass123",
        "password2": "pass123",
        "master_id": create_master.id
    }
    res = api_client.post(url, payload, HTTP_AUTHORIZATION=f"Bearer {master_tokens['access']}", format="json")
    assert res.status_code == 400

def test_master_update_trader_valid(api_client, master_tokens, create_trader):
    url = reverse('trader_update_delete', args=[create_trader.id])
    res = api_client.put(url, {"email": "updatedtrader@example.com"}, HTTP_AUTHORIZATION=f"Bearer {master_tokens['access']}", format="json")
    assert res.status_code == 200
    assert res.data['email'] == "updatedtrader@example.com"

def test_master_delete_trader_valid(api_client, master_tokens, create_trader):
    url = reverse('trader_update_delete', args=[create_trader.id])
    res = api_client.delete(url, HTTP_AUTHORIZATION=f"Bearer {master_tokens['access']}", format="json")
    assert res.status_code == 204

def test_master_update_nonexistent_trader(api_client, master_tokens):
    url = reverse('trader_update_delete', args=[999])
    res = api_client.put(url, {"email": "update@example.com"}, HTTP_AUTHORIZATION=f"Bearer {master_tokens['access']}", format="json")
    assert res.status_code == 404

def test_master_change_trader_password(api_client, master_tokens, create_trader):
    url = reverse('change_trader_password', kwargs={'trader_id': create_trader.id})
    payload = {
        "password": "newtraderpass123",
        "password2": "newtraderpass123"
    }
    response = api_client.put(url, payload, HTTP_AUTHORIZATION=f"Bearer {master_tokens['access']}", format="json")
    assert response.status_code == 200
    assert response.data['detail'] == "Trader password updated successfully"

    # Optional: Verify login with new password works
    login = api_client.post(reverse('token_obtain_pair'), {
        "username": create_trader.user.username,
        "password": "newtraderpass123"
    }, format="json")
    assert login.status_code == 200
    assert 'access' in login.data

def test_change_password_mismatch_for_trader(api_client, master_tokens, create_trader):
    url = reverse('change_trader_password', kwargs={'trader_id': create_trader.id})
    payload = {
        "password": "onepass",
        "password2": "anotherpass"
    }
    res = api_client.put(url, payload, HTTP_AUTHORIZATION=f"Bearer {master_tokens['access']}", format="json")
    assert res.status_code == 400
    assert "passwords do not match" in str(res.data).lower()

def test_trader_cannot_change_own_password(api_client, trader_tokens, create_trader):
    url = reverse('change_trader_password', kwargs={'trader_id': create_trader.id})
    payload = {
        "password": "hackypass",
        "password2": "hackypass"
    }
    res = api_client.put(url, payload, HTTP_AUTHORIZATION=f"Bearer {trader_tokens['access']}", format="json")
    assert res.status_code == 403

def test_change_password_invalid_trader_id(api_client, master_tokens):
    url = reverse('change_trader_password', kwargs={'trader_id': 999})
    payload = {"password": "pass123", "password2": "pass123"}
    res = api_client.put(url, payload, HTTP_AUTHORIZATION=f"Bearer {master_tokens['access']}", format="json")
    assert res.status_code == 404

# ----------------- CLIENT CRUD -----------------

def test_master_create_client_valid(api_client, master_tokens, create_master):
    url = reverse('client_list_create')
    data = {
        "full_name": "Test Client",
        "email": "testclient@example.com",
        "password": "testpass123",
        "password2": "testpass123",
        "master_id": create_master.id,
        "pan_number": "ABCDE1234Z",
        "dob": "1995-06-20",
        "broker_name": "ZERODHA",
        "broker_client_code": "CL456",
        "broker_details_extra_fields": {
            "trading_password" : "Qwe@432",
            "api_key" : "12345678",
            "api_secret" : "87654321",
            "totp_key" : "some_key",
            "proxy_ip" : "0"
        }
    }
    res = api_client.post(url, data, HTTP_AUTHORIZATION=f"Bearer {master_tokens['access']}", format="json")

    assert res.status_code == 201

def test_master_create_client_password_mismatch(api_client, master_tokens, create_master):
    url = reverse('client_list_create')
    data = {
        "full_name": "Test Client",
        "email": "testclient@example.com",
        "password": "testpass123",
        "password2": "newpass123",
        "master_id": create_master.id,
        "pan_number": "ABCDE1234Z",
        "dob": "1995-06-20",
        "broker_name": "ZERODHA",
        "broker_client_code": "CL456",
        "broker_details_extra_fields": {
            "trading_password" : "Qwe@432",
            "api_key" : "12345678",
            "api_secret" : "87654321",
            "totp_key" : "some_key",
            "proxy_ip" : "0"
        }
    }
    res = api_client.post(url, data, HTTP_AUTHORIZATION=f"Bearer {master_tokens['access']}", format="json")
    assert res.status_code == 400

def test_partial_payload_client(api_client, master_tokens, create_master):
    url = reverse('client_list_create')
    data = {
        "full_name": "Test Client",
        "email": "testclient@example.com",
        "password": "testpass123",
        "password2": "testpass123",
        "master_id": create_master.id,
        "dob": "1995-06-20",
        "broker_client_code": "CL456"
    }
    res = api_client.post(url, data, HTTP_AUTHORIZATION=f"Bearer {master_tokens['access']}", format="json")
    assert res.status_code == 400

def test_master_create_client_invalid_dob(api_client, master_tokens, create_master):
    url = reverse('client_list_create')
    data = {
        "full_name": "Test Client",
        "email": "testclient@example.com",
        "password": "testpass123",
        "password2": "testpass123",
        "master_id": create_master.id,
        "pan_number": "ABCDE1234Z",
        "dob": "Invalid Date",
        "broker_name": "ZERODHA",
        "broker_client_code": "CL456",
        "broker_details_extra_fields": {
            "trading_password" : "Qwe@432",
            "api_key" : "12345678",
            "api_secret" : "87654321",
            "totp_key" : "some_key",
            "proxy_ip" : "0"
        }
    }
    res = api_client.post(url, data, HTTP_AUTHORIZATION=f"Bearer {master_tokens['access']}", format="json")
    assert res.status_code == 400

def test_master_update_client_valid(api_client, master_tokens, create_client):
    url = reverse('client_update_delete', args=[create_client.id])
    data = {
        "full_name": create_client.user.full_name,
        "email": create_client.user.email,
        "pan_number": "POWWERETTY",
        "dob": create_client.dob,
        "broker_name": create_client.broker_name,
        "broker_details_extra_fields": create_client.broker_details_extra_fields
    }
    res = api_client.put(url, data, HTTP_AUTHORIZATION=f"Bearer {master_tokens['access']}", format="json")
    assert res.status_code == 200
    assert res.data['pan_number'] == "POWWERETTY"

def test_master_update_client_is_active_valid(api_client, master_tokens, create_client):
    url = reverse('client_update_delete', args=[create_client.id])
    data = {
        "is_active": True
    }
    res = api_client.put(url, data, HTTP_AUTHORIZATION=f"Bearer {master_tokens['access']}", format="json")
    assert res.status_code == 200
    assert res.data['is_active'] is True

def test_master_update_client_broker_details_extra_fields_1_valid(api_client, master_tokens, create_client):

    create_client.broker_details_extra_fields['access_token'] = 'new_token'
    create_client.save()

    url = reverse('client_update_delete', args=[create_client.id])
    data = {
        'is_active': True
    }
    res = api_client.put(url, data, HTTP_AUTHORIZATION=f"Bearer {master_tokens['access']}", format="json")
    print(res.data)
    assert res.status_code == 200
    assert res.data['is_active'] is True
    assert res.data['broker_details_extra_fields']['access_token'] == 'new_token'

def test_master_update_client_broker_details_extra_fields_2_valid(api_client, master_tokens, create_client):

    create_client.broker_details_extra_fields['access_token'] = 'new_token'
    create_client.save()

    url = reverse('client_update_delete', args=[create_client.id])
    data = {
        "full_name": create_client.user.full_name,
        "email": create_client.user.email,
        "pan_number": create_client.pan_number,
        "dob": create_client.dob,
        "broker_name": create_client.broker_name,
        'broker_details_extra_fields': {
            'trading_password' : 'Qwe@123',
            "api_key" : "asdf",
            "api_secret" : "fdsa",
            'totp_key' : 'some_key',
            "proxy_ip" : "0"
        }
    }

    res = api_client.put(url, data, HTTP_AUTHORIZATION=f"Bearer {master_tokens['access']}", format="json")
    assert res.status_code == 200
    assert res.data['broker_details_extra_fields']['api_key'] == 'asdf'
    assert res.data['broker_details_extra_fields']['api_secret'] == 'fdsa'
    assert res.data['broker_details_extra_fields']['access_token'] == 'new_token'

# def test_master_update_client_broker_details_extra_fields_3_valid(api_client, master_tokens, create_client):

#     create_client.broker_details_extra_fields['access_token'] = 'new_token'
#     create_client.save()

#     url = reverse('client_update_delete', args=[create_client.id])
#     data = {
#         "full_name": create_client.user.full_name,
#         "email": create_client.user.email,
#         "pan_number": create_client.pan_number,
#         "dob": create_client.dob,
#         "broker_name": "ANGELONE",
#         'broker_details_extra_fields': json.dumps({
#             "trading_pin" : "1234",
#             "api_key" : "asdf",
#             "secret_key" : "fdsa",
#             "totp_key" : "poiuyttqqwer"
#         })
#     }
#     res = api_client.put(url, data, HTTP_AUTHORIZATION=f"Bearer {master_tokens['access']}", format="json")
#     assert res.status_code == 200
#     assert res.data['broker_details_extra_fields']['trading_pin'] == '1234'
#     assert res.data['broker_details_extra_fields']['api_key'] == 'asdf'
#     assert res.data['broker_details_extra_fields']['secret_key'] == 'fdsa'
#     assert res.data['broker_details_extra_fields']['totp_key'] == 'poiuyttqqwer'
#     assert res.data['broker_details_extra_fields']['access_token'] == ''
#     assert 'trading_password' not in res.data['broker_details_extra_fields']
#     assert 'api_secret' not in res.data['broker_details_extra_fields']

def test_master_delete_client_valid(api_client, master_tokens, create_client):
    url = reverse('client_update_delete', args=[create_client.id])
    res = api_client.delete(url, HTTP_AUTHORIZATION=f"Bearer {master_tokens['access']}", format="json")
    assert res.status_code == 204

def test_master_update_nonexistent_client(api_client, master_tokens):
    url = reverse('client_update_delete', args=[999])
    data = {
        "full_name": "Test Client",
        "email": "testclient@example.com",
        "password": "testpass123",
        "password2": "testpass123",
        "master_id": 12,
        "pan_number": "ABCDE1234Z",
        "dob": "1995-06-20",
        "broker_name": "ZERODHA",
        "broker_client_code": "CL456",
        "broker_details_extra_fields" : {
            'trading_password' : 'Qwe@123',
            'api_key': 'qwerty',
            'api_secret' : 'ytrewq',
            'totp_key' : 'some_key',
            "proxy_ip" : "0"
        }
    }
    res = api_client.put(url, data, HTTP_AUTHORIZATION=f"Bearer {master_tokens['access']}", format="json")
    assert res.status_code == 404

def test_master_change_client_password(api_client, master_tokens, create_client):
    url = reverse('change_client_password', kwargs={'client_id': create_client.id})
    payload = {
        "password": "newclientpass456",
        "password2": "newclientpass456"
    }
    response = api_client.put(url, payload, HTTP_AUTHORIZATION=f"Bearer {master_tokens['access']}", format="json")
    assert response.status_code == 200
    assert response.data['detail'] == "Client password updated successfully"

    # Optional: Verify login with new password works
    login = api_client.post(reverse('token_obtain_pair'), {
        "username": create_client.user.username,
        "password": "newclientpass456"
    }, format="json")
    assert login.status_code == 200
    assert 'access' in login.data

def test_change_password_mismatch_for_client(api_client, master_tokens, create_client):
    url = reverse('change_client_password', kwargs={'client_id': create_client.id})
    payload = {
        "password": "onepass",
        "password2": "anotherpass"
    }
    res = api_client.put(url, payload, HTTP_AUTHORIZATION=f"Bearer {master_tokens['access']}", format="json")
    assert res.status_code == 400
    assert "passwords do not match" in str(res.data).lower()

def test_client_cannot_change_own_password(api_client, client_tokens, create_client):
    url = reverse('change_client_password', kwargs={'client_id': create_client.id})
    payload = {
        "password": "hackypass",
        "password2": "hackypass"
    }
    res = api_client.put(url, payload, HTTP_AUTHORIZATION=f"Bearer {client_tokens['access']}", format="json")
    assert res.status_code == 403

def test_change_password_invalid_client_id(api_client, master_tokens):
    url = reverse('change_client_password', kwargs={'client_id': 999})
    payload = {"password": "pass123", "password2": "pass123"}
    res = api_client.put(url, payload, HTTP_AUTHORIZATION=f"Bearer {master_tokens['access']}", format="json")
    assert res.status_code == 404

# Trader and Client unauthorized CRUD attempts
def test_trader_cannot_create_trader(api_client, trader_tokens):
    url = reverse('trader_list_create')
    data = {"full_name": "Hacker"}
    res = api_client.post(url, data, HTTP_AUTHORIZATION=f"Bearer {trader_tokens['access']}", format="json")
    assert res.status_code == 403

def test_trader_cannot_create_client(api_client, trader_tokens):
    url = reverse('client_list_create')
    data = {"full_name": "Hacker"}
    res = api_client.post(url, data, HTTP_AUTHORIZATION=f"Bearer {trader_tokens['access']}", format="json")
    assert res.status_code == 403

def test_client_cannot_create_trader(api_client, client_tokens):
    url = reverse('trader_list_create')
    data = {"full_name": "Hacker"}
    res = api_client.post(url, data, HTTP_AUTHORIZATION=f"Bearer {client_tokens['access']}", format="json")
    assert res.status_code == 403

def test_client_cannot_create_client(api_client, client_tokens):
    url = reverse('client_list_create')
    data = {"full_name": "Hacker"}
    res = api_client.post(url, data, HTTP_AUTHORIZATION=f"Bearer {client_tokens['access']}", format="json")
    assert res.status_code == 403
