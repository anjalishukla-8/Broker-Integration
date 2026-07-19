import anthropic 
import json
from doc_fetcher import DocFetcher
from token_tracker import token_tracker


class L1_PreIntegrationValidator:
    def __init__(self):
        self.client = anthropic.Anthropic()
        self.fetcher = DocFetcher()

    def validate(self, broker_name, doc_urls, canonical_spec):
        docs_text = self.fetcher.fetch(doc_urls)

        system_prompt = f"""You are a senior Python engineer reviewing a broker API
for compatibility with KNI's trading integration layer.

{canonical_spec}

For each method and each enum, assess:
- SUPPORTED: broker API natively supports this
- MAPPABLE:  broker uses different name/value but can be translated
- MISSING:   broker API does not support this
- UNKNOWN:   documentation is unclear

Return ONLY a JSON object."""
        
        user_prompt = f"""Broker: {broker_name}
Documentation:
---
{docs_text}
---
Assess compatibility. Return ONLY a JSON object with these keys:
broker, overall_compatibility (HIGH|MEDIUM|LOW),
methods (authenticate, place_order, modify_order, cancel_order, get_positions, get_balance -- each {{"status": "...", "notes": "..."}}),
exchange_mapping (NSE_CM, NSE_FO, NSE_CD, BSE_CM, BSE_FO, MCX_FO -> broker value or null),
order_type_mapping (MARKET, LIMIT, STOP_MARKET, STOP_LIMIT -> broker value or null),
risks (list of strings), estimated_days (integer),
recommended_approach (XTS_ADAPTER|DIRECT_ADAPTER|NOT_RECOMMENDED)."""
        
        response = self.client.messages.create(
            model="claude-opus-4-8",
            max_tokens=16000,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        )
        token_tracker.add(response.usage)

        text = response.content[0].text
        start = text.find("{")
        end = text.rfind("}") + 1
        return json.loads(text[start:end])