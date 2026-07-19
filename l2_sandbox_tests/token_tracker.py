class TokenTracker:
    def __init__(self):
        self.input_tokens = 0
        self.output_tokens = 0
        self.calls = 0

    def add(self, usage):
        self.input_tokens = self.input_tokens + usage.input_tokens
        self.output_tokens = self.output_tokens + usage.output_tokens
        self.calls = self.calls + 1

    def summary(self):
        total_tokens = self.input_tokens + self.output_tokens
        return (
            "\n==TOKEN USAGE==\n"
            f"Claude API calls : {self.calls}\n"
            f"Input tokens     : {self.input_tokens}\n"
            f"Output tokens    : {self.output_tokens}\n"
            f"Total tokens     : {total_tokens}"
        )

token_tracker = TokenTracker()