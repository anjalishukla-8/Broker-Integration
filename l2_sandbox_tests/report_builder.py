def build_html_report(reports):
    rows = ""

    for r in reports:

        counter = 0

        for m in r["methods"].values():
            if m["status"] in ("SUPPORTED", "MAPPABLE"):
                counter += 1

        coverage = f"{counter}/6"

        comp = r["overall_compatibility"]
        color = {"HIGH": "green", "MEDIUM": "orange", "LOW": "red"}.get(comp, "grey")
        risks = ", ".join(r["risks"])

        rows += f"""
        <tr>
          <td><b>{r['broker']}</b></td>
          <td><span style="background:{color};color:white;padding:3px 8px;border-radius:6px;">{comp}</span></td>
          <td>{coverage}</td>
          <td>{r['recommended_approach']}</td>
          <td>{r['estimated_days']} days</td>
          <td>{risks}</td>
        </tr>"""

    template = open("template.html", encoding="utf-8").read()
    html = template.replace("ROWS_HERE", rows)

    with open("broker_test_report.html", "w", encoding="utf-8") as f:
        f.write(html)