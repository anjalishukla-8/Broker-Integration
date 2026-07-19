import anthropic
import json
from token_tracker import token_tracker

class SemanticResponseValidator:

    def __init__(self):
        self.client = anthropic.Anthropic()

    def validate(self, adapter_output, intent, required_fields):

        system = """You are a test validator. You get an adapter's output and a list of
required semantic fields described in plain English (NOT exact field names).
Decide if the output contains the MEANING of each required field.
Answer ONLY JSON: {"result": "PASS" or "FAIL", "reason": "short explanation"}.
PASS only if every required field's meaning is present."""

        user = f"""Intent: {intent}
Required (semantic) fields: {required_fields}

Adapter output:
{json.dumps(adapter_output, default=str)}

Does the output satisfy all required fields by meaning? Return JSON."""

        response = self.client.messages.create(
            model="claude-opus-4-8",
            max_tokens=1000,
            system=system,
            messages=[{"role": "user", "content": user}],
        )

        token_tracker.add(response.usage)
        text = response.content[0].text
        start = text.find("{")
        end = text.rfind("}") + 1
        return json.loads(text[start:end])