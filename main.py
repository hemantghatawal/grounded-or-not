"""Command line interface for the policy checker."""

import argparse
import json
from collections import Counter
from pathlib import Path

from checker import check_grounding

DEFAULT_POLICY = Path(__file__).resolve().with_name("policy.txt")


def report(case):
    print(case["name"])
    if "question" in case:
        print(f"Customer: {case['question']}")
        print(f"AI reply: {case['answer']}")
    results = case["results"]
    for row in results:
        print(f"\n[{row['verdict']}] {row['claim']}")
        print(f"  {row['reason']}")
        if row["evidence"] and row["verdict"] != "MISSING":
            print(f"  Policy: {row['evidence']}")
    counts = Counter(row["verdict"] for row in results)
    print("\n" + " · ".join(f"{count} {label.lower()}" for label, count in counts.items()))
    print()


def main():
    parser = argparse.ArgumentParser(description="Check an answer against a policy.")
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--demo", action="store_true", help="run the three bundled examples")
    inputs.add_argument("--answer", type=Path, help="UTF-8 answer file")
    parser.add_argument("--reference", type=Path, default=DEFAULT_POLICY,
                        help="UTF-8 policy file (default: policy.txt beside main.py)")
    parser.add_argument("--require", action="append", metavar="FACT",
                        help="policy fact the reply should include (repeat for more facts)")
    parser.add_argument("--json", action="store_true", help="write JSON instead of text")
    args = parser.parse_args()
    if args.demo and args.require:
        parser.error("use --require with --answer; each demo has its own checklist")

    try:
        reference = args.reference.read_text(encoding="utf-8").strip()
        if args.demo:
            path = Path(__file__).with_name("examples.json")
            cases = json.loads(path.read_text(encoding="utf-8"))
        else:
            cases = [{
                "name": "Answer check",
                "answer": args.answer.read_text(encoding="utf-8"),
            }]
        reports = []
        for case in cases:
            required = args.require or []
            if args.demo:
                # A different policy may not contain the demo's checklist facts.
                required = [fact for fact in case.get("required", []) if fact in reference]
            results = check_grounding(reference, case["answer"], required=required)
            reports.append({**case, "required": required, "reference": reference, "results": results})
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    if args.json:
        print(json.dumps(reports if args.demo else reports[0]["results"], indent=2, ensure_ascii=False))
    else:
        if args.demo:
            print(f"Policy: {reference}\n")
        for item in reports:
            report(item)


if __name__ == "__main__":
    main()
