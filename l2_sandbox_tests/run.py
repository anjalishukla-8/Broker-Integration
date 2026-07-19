from l1_validator import L1_PreIntegrationValidator
from canonical_spec import CANONICAL_SPEC
from report_builder import build_html_report
import json


BROKERS = [
    # {
    #     "name": "Motilal Oswal",
    #     "doc_urls": ["https://invest.motilaloswal.com/moAPI/APIDocumentation/Introduction"]
    # },

    # {"
    #     "name": "Nuvama Wealth",
    #     "doc_urls": ["https://www.nuvamawealth.com/library-documentation/"]
    # },

    {
        "name": "Infinn",
        "doc_urls": [
            "https://docs.infinn.in/introduction/getting-started/",
            "https://docs.infinn.in/login_and_user_details/login/",
            "https://docs.infinn.in/login_and_user_details/genacstok/",
            "https://docs.infinn.in/orders_and_trades/order_book/",
            "https://docs.infinn.in/orders_and_trades/trade_book/",
            "https://docs.infinn.in/orders_and_trades/positions_book/",
            "https://docs.infinn.in/holdings_and_limits/holdings/",
            "https://docs.infinn.in/holdings_and_limits/limits/",
        ]
    }
]
validator = L1_PreIntegrationValidator()

reports = []

for broker in BROKERS:

    report = validator.validate(
        broker_name = broker["name"],
        doc_urls= broker["doc_urls"],
        canonical_spec = CANONICAL_SPEC
    )

    print(json.dumps(report, indent=2))
    reports.append(report)

build_html_report(reports)

with open("l1_reports.json", "w", encoding="utf-8") as f:
    json.dump(reports, f, indent=2)

print("\nSaved: broker_test_report.html + l1_reports.json")