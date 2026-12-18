# Grounded or Not

Check each claim in a customer support answer against a supplied policy. The checker uses fixed rules, runs offline and needs only Python 3.9 or newer.

## Run the three examples

```sh
python3 main.py --demo
```

The demo uses three fictional customer conversations about returning shoes, a missing parcel and a repair booking. All three use [policy.txt](policy.txt) beside `main.py`. [examples.json](examples.json) holds the customer questions and AI replies. The question provides context. Only the policy counts as evidence.

### Example · Booking a washing machine repair

**Customer**

> My washing machine is leaking and I'm only home on Sundays. Can I pick a time slot? Is there a charge just for the technician to come out?

**Relevant excerpt from policy.txt**

> Sunday appointments are available. The home visit costs ₹499. The technician will quote separately for any spare parts.

**AI reply**

> Sunday appointments are available and you can choose a two-hour slot. The home visit is free.

| Claim | Verdict | Why |
| --- | --- | --- |
| Sunday appointments are available | SUPPORTED | The policy confirms Sunday availability. |
| You can choose a two-hour slot | UNSUPPORTED | The policy says nothing about choosing a time slot. |
| The home visit is free | CONTRADICTED | The visit costs ₹499, even before spare parts. |

## Check your own text

Save the AI reply in a UTF-8 file named `answer.txt`. The CLI reads `policy.txt` beside `main.py` on every run, even if you run it from another directory. Edit that file to change the default policy.

```sh
python3 main.py --answer answer.txt
python3 main.py --answer answer.txt --json
```

To try a different policy without changing the examples’ expected verdicts in the test suite, pass `--reference` for a single run.

```sh
python3 main.py --reference custom.txt --answer answer.txt
python3 main.py --reference custom.txt --demo
```

The command exits successfully even when it finds unsupported claims. Missing files, blank inputs and invalid arguments produce an error and a nonzero exit code.

To call the same checker from Python, import the function directly.

```python
from pathlib import Path
from checker import check_grounding

policy = Path("policy.txt").read_text(encoding="utf-8")
results = check_grounding(policy, "The home visit is free.")
print(results[0]["verdict"])  # CONTRADICTED
```

The function and the JSON command return a list in answer order. Each record has a `claim`, `verdict`, `reason` and `evidence`. Evidence is a passage copied from the policy, or `null` when no single passage explains the result. With `--demo --json`, each example includes its `name`, `question`, `reference`, `answer` and `results` list.

## How it works

1. Split sentences and simple joined statements. Keep common conditional phrases together so the checker is less likely to drop a restriction.
2. Keep the original text for display. Normalize copies for comparison, including case, spacing and a few phrases such as “send the item back” and “return products”.
3. Use shared words to find possible evidence. Require the full normalized wording to match or apply a specific rule for a price, duration or negation. Matching numbers alone cannot establish support.
4. Report direct conflicts separately from missing evidence. If one passage supports a claim and another directly contradicts it, return `UNSUPPORTED` and flag the conflict.

A refund promised **within seven days** could arrive in three days. The policy does not guarantee three days, so the checker marks that stronger promise `UNSUPPORTED`. Two different **fixed** fees for the same service and currency directly contradict each other.

## Run the tests

```sh
python3 -m unittest -v
```

The tests use the same three examples as the demo, with expected verdicts kept in the test file. They also check joined claims, negation, mismatched numbers and units, conditional benefits, conflicting passages, repeatability, JSON output and invalid inputs.

## Where it gets things wrong

These rules target short English policy statements. A valid paraphrase like “We cover postage” may fail to match “Shipping is free.” A sentence with a shared subject like “We accept returns and pay for postage” may stay in one piece. Abbreviations, nested exceptions and facts spread across sentences can also confuse the checker. It cannot tell whether the supplied policy is current.

The checker treats unfamiliar wording as unsupported, so a reviewer should read the reason before treating a flag as an error in the answer.

**One improvement** would be to collect human-labelled paraphrases alongside almost identical claims that change a condition or price. Before adding a new phrase rule, measure how many valid claims it recovers and how many unsupported claims it mistakenly approves.
