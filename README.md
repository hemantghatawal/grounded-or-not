# Grounded or Not

Does a customer support reply promise something the policy never mentions? This tool checks each claim in the reply and explains what the policy says about it.

## Run the demo

You need Python 3.9 or newer. The checker runs offline with no extra packages or API keys.

1. Download the project from GitHub using **Code → Download ZIP** and unzip it. Skip this step if you already have the project.
2. Open a terminal in the folder containing `main.py`.
3. Run this command.

```sh
python3 main.py --demo
```

On Windows, use `py` in place of `python3` if needed.

The demo checks [three sample replies](examples.json) about a shoe return, a missing parcel and a washing machine repair. It reads the rules from [policy.txt](policy.txt). The customer's question gives context. Only the policy counts as evidence.

## Read the results

In the repair example, a customer asks whether they can pick a time on Sunday and how much a home visit costs. The policy offers Sunday appointments and sets a ₹499 fee.

| What the AI says | Verdict | Why |
| --- | --- | --- |
| Sunday appointments are available. | **SUPPORTED** | The policy confirms this. |
| You can choose a two-hour slot. | **UNSUPPORTED** | The policy doesn't say whether you can choose a slot. |
| The home visit is free. | **CONTRADICTED** | The policy says the visit costs ₹499. |

## Try your own reply

Create a plain text file called `answer.txt` beside `main.py`. Paste the reply you want to check into it and save it. For a quick test, try this reply.

> The home visit is free.

```sh
python3 main.py --answer answer.txt
```

You should see **CONTRADICTED** and the line from the policy that gives the price. Change the reply to “The home visit costs ₹499.” and run the command again. You should now see **SUPPORTED**.

The checker reads `policy.txt` every time it runs. To try your own policy without changing the sample file, save it as `custom.txt` and run this command.

```sh
python3 main.py --reference custom.txt --answer answer.txt
```

## Run the automated tests

```sh
python3 -m unittest -v
```

Look for **OK** at the end. The tests check all three examples, changed prices, missing evidence and more. Some tests expect the original `policy.txt`, so editing it can change their results.

## How it works and where it can go wrong

The checker splits a reply into claims, finds policy lines with shared words and compares the wording, numbers, units and words like “not”. It recognizes a few common phrases, such as “send back” and “return”.

It can miss a valid rewording. For example, it may mark “We cover postage” as unsupported when the policy says “Shipping is free.” I'd improve this by testing pairs of similar replies where one keeps the policy's meaning and the other changes a fee or condition.

<details>
<summary>Use the checker from Python or get JSON output</summary>

Run this from the project folder.

```python
from pathlib import Path
from checker import check_grounding

policy = Path("policy.txt").read_text(encoding="utf-8")
results = check_grounding(policy, "The home visit is free.")
print(results[0]["verdict"])  # CONTRADICTED
```

For JSON output, run `python3 main.py --answer answer.txt --json`. Each result includes the claim, verdict, reason and any matching policy text.

</details>
