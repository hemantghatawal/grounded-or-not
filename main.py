"""Command line interface for the policy checker."""

import argparse
import json
from collections import Counter
from pathlib import Path

from checker import check_grounding


def report(name, results, *, question=None, reference=None, answer=None):
    print(name)
    if question:
        print(f"Customer: {question}")
        print(f"Policy: {reference}")
        print(f"AI reply: {answer}")
    for row in results:
        print(f"\n[{row['verdict']}] {row['claim']}")
        print(f"  {row['reason']}")
        if row["evidence"]:
            print(f"  Policy: {row['evidence']}")
    counts = Counter(row["verdict"] for row in results)
    print("\n" + " · ".join(f"{count} {label.lower()}" for label, count in counts.items()))
    print()


def main():
    parser = argparse.ArgumentParser(description="Check an answer against a policy.")
    parser.add_argument("--demo", action="store_true", help="run the three bundled examples")
    parser.add_argument("--reference", type=Path, help="UTF-8 policy file")
    parser.add_argument("--answer", type=Path, help="UTF-8 answer file")
    parser.add_argument("--json", action="store_true", help="write JSON instead of text")
    args = parser.parse_args()
    if args.demo and (args.reference or args.answer):
        parser.error("--demo cannot be combined with input files")
    if not args.demo and not (args.reference and args.answer):
        parser.error("use --demo or provide both --reference and --answer")

    try:
        if args.demo:
            path = Path(__file__).with_name("examples.json")
            cases = json.loads(path.read_text(encoding="utf-8"))
        else:
            cases = [{
                "name": "Answer check",
                "reference": args.reference.read_text(encoding="utf-8"),
                "answer": args.answer.read_text(encoding="utf-8"),
            }]
        reports = []
        for case in cases:
            results = check_grounding(case["reference"], case["answer"])
            reports.append({**case, "results": results})
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    if args.json:
        print(json.dumps(reports if args.demo else reports[0]["results"], indent=2, ensure_ascii=False))
    else:
        for item in reports:
            report(**item)


if __name__ == "__main__":
    main()
