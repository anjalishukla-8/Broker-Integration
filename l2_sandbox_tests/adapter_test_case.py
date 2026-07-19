class AdapterTestCase:
    def __init__(self, adapter_class, method, mock_input, mock_response,
                 intent, required_fields, mock_instrument=None):
        self.adapter_class = adapter_class
        self.method = method
        self.mock_input = mock_input
        self.mock_response = mock_response
        self.intent = intent
        self.required_fields = required_fields
        self.mock_instrument = mock_instrument