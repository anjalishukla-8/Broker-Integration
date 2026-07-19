import os
from datetime import datetime
from token_tracker import token_tracker

TEMPLATE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "combined_template.html")


def _badge(l1_reports, l2_results):
    any_low = False
    for r in l1_reports:
        if r.get("overall_compatibility") == "LOW":
            any_low = True
            break

    any_fail = False
    for x in l2_results:
        if x["status"] != "PASS":
            any_fail = True
            break

    all_high = True
    for r in l1_reports:
        if r.get("overall_compatibility") != "HIGH":
            all_high = False
            break

    if any_low:
        return "CRITICAL", "red"
    if any_fail:
        return "Attention needed", "orange"
    if all_high:
        return "All clear", "green"
    return "Attention needed", "orange"

def _build_l1_rows(l1_reports):

    rows = ""
    for r in l1_reports:

        ok = 0
        for m in r["methods"].values():
            if m["status"] in ("SUPPORTED", "MAPPABLE"):
                ok = ok + 1

        compatibility = r["overall_compatibility"]
        if compatibility == "HIGH":
            color = "green"
        elif compatibility == "MEDIUM":
            color = "orange"
        elif compatibility == "LOW":
            color = "red"
        else:
            color = "grey"

        all_risks = r["risks"]
        risks = ", ".join(all_risks)

        rows = rows + f"""
                <tr>
                  <td><b>{r['broker']}</b></td>
                  <td><span style="background:{color};color:white;padding:3px 8px;border-radius:6px;">{compatibility}</span></td>
                  <td>{ok}/6</td>
                  <td>{r['recommended_approach']}</td>
                  <td>{r['estimated_days']} days</td>
                  <td>{risks}</td>
                </tr>"""
    return rows

def _build_l2_cards(l2_results):

    brokers = {}
    for x in l2_results:
        broker_name = x["broker"]
        if broker_name not in brokers:
            brokers[broker_name] = []
        brokers[broker_name].append(x)

    cards = ""
    for broker, tests in brokers.items():

        passed = 0
        for t in tests:
            if t["status"] == "PASS":
                passed = passed + 1

        rows = ""
        for t in tests:
            if t["status"] == "PASS":
                c = "green"
            else:
                c = "red"

            rows = rows + f"""
                        <div class="l2row">
                          <div><b>{t['method']}</b><br><span class="reason">{t['reason']}</span></div>
                          <span style="color:{c};font-weight:bold;">{t['status']}</span>
                        </div>"""

        cards = cards + f"""
               <div class="card">
                 <div class="cardhead"><b>{broker}</b><span>{passed}/{len(tests)} passed</span></div>
                 {rows}
               </div>"""

    return cards


def build_combined_report(l1_reports, l2_results):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    status_text, status_color = _badge(l1_reports, l2_results)
    l1_rows = _build_l1_rows(l1_reports)
    l2_cards = _build_l2_cards(l2_results)
    total_tokens = token_tracker.input_tokens + token_tracker.output_tokens
    tokens_line = f"{token_tracker.calls} Claude calls | Input: {token_tracker.input_tokens:,} | Output: {token_tracker.output_tokens:,} | Total: {total_tokens:,}"

    template = open(TEMPLATE_PATH, encoding="utf-8").read()
    html = (template
            .replace("__COLOR__", status_color)
            .replace("__STATUS__", status_text)
            .replace("__TOKENS__", tokens_line)
            .replace("__L1TIME__", timestamp)
            .replace("__L1ROWS__", l1_rows)
            .replace("__L2TIME__", timestamp)
            .replace("__L2CARDS__", l2_cards)
            )


    with open("broker_test_report.html", "w", encoding="utf-8") as f:
        f.write(html)

    print("Combined report ready: broker_test_report.html")