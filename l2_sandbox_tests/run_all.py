import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

import asyncio

from run_l2 import run_l2_tests

from l1_validator import L1_PreIntegrationValidator
from canonical_spec import CANONICAL_SPEC
from combined_report import build_combined_report
from token_tracker import token_tracker


BROKERS = [
    {"name": "Motilal Oswal",
     "doc_urls": ["https://invest.motilaloswal.com/moAPI/APIDocumentation/Introduction"]
     },

    {
        "name": "Nuvama Wealth",
        "doc_urls": ["https://www.nuvamawealth.com/library-documentation/"]
    }
]


async def main():
    print("Running L1 ...")
    validator = L1_PreIntegrationValidator()
    l1_reports = []
    for b in BROKERS:
        report = validator.validate(b["name"], b["doc_urls"], CANONICAL_SPEC)
        l1_reports.append(report)

    print("Running L2 ...")
    l2_results = await run_l2_tests()

    build_combined_report(l1_reports, l2_results)
    print(token_tracker.summary())


asyncio.run(main())