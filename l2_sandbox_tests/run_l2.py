import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from dotenv import load_dotenv
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))

import django
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "core.settings")
django.setup()

import asyncio
from unittest.mock import patch

from apps.broker_gateway.models import InstrumentMasterModel

from test_cases import TEST_CASES
from mock_broker_client import MockBrokerClient
from semantic_validator import SemanticResponseValidator
from l2_fakes import FakeClient, FakeInstrument


async def run_one(test, validator):
    gateway = test.adapter_class(client=FakeClient(), log_type="CommonFetchDataService")
    MockBrokerClient(test.mock_response).patch(gateway)
    method = getattr(gateway, test.method)

    async def call_method():
        if test.mock_input:
            return await method(test.mock_input)
        return await method()

    if test.mock_instrument:
        fake = FakeInstrument(test.mock_instrument)
        with patch.object(InstrumentMasterModel.objects, "get", return_value=fake):
            result = await call_method()
    else:
        result = await call_method()

    output = result.get("data", result)
    return validator.validate(output, test.intent, test.required_fields)


async def run_l2_tests():
    validator = SemanticResponseValidator()
    results = []
    for test in TEST_CASES:
        verdict = await run_one(test, validator)
        results.append({
            "broker": test.adapter_class.__name__,
            "method": test.method,
            "status": verdict["result"],
            "reason": verdict["reason"],
        })
    return results


async def main():
    results = await run_l2_tests()
    passed = 0
    for i, r in enumerate(results, start=1):
        if r["status"] == "PASS":
            passed += 1
        print(f"[{i}] {r['broker']:22} {r['method']:32} -> {r['status']}")
        print(f"     reason: {r['reason']}")
    print(f"\n{passed}/{len(results)} tests passed")


if __name__ == "__main__":
    asyncio.run(main())