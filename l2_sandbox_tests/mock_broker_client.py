class MockBrokerClient:
    def __init__(self, mock_response):
        self.mock_response = mock_response

    def patch(self, gateway):
        mock = self.mock_response

        async def fake_send_request(method, endpoint="", *args, **kwargs):
            if isinstance(mock, dict) and "status" in mock:
                return mock

            for key, resp in mock.items():
                if key in endpoint:
                    return resp

            return {"status": False, "message": f"no mock for endpoint: {endpoint}"}

        gateway._send_request = fake_send_request