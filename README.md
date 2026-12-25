# Policy grounding checker

[Try the live demo](https://policy-grounding-checker.vercel.app/) · [Explore the API](https://policy-grounding-checker.vercel.app/docs)

## Quick review for ID8NXT

This Python tool checks an AI answer against a supplied policy. Each claim gets a verdict, an explanation and a policy quote when relevant. A separate checklist flags required facts the answer may have left out. The checker runs deterministically with the Python standard library and makes no model or paid API calls.

From the repository root, run this single command with Python 3.10 or later. The CLI needs no package installation.

```sh
python3 checker.py examples/policy.txt --answer-file examples/mixed.txt
```

The [mixed answer](examples/mixed.txt) contains two sentences and three claims. The expected overall verdict is **mixed**.

| Claim | Verdict | Why |
| --- | --- | --- |
| Employees may work remotely up to 2 days per week | Supported | The policy gives the same weekly limit. |
| Employees may claim a travel allowance | Unsupported | The policy gives no rule about this benefit. |
| Guests can enter the archive | Contradicted | The policy explicitly prohibits entry. |

The report also flags **Staff must submit receipts within 30 days.** The answer never mentions the receipt requirement. It reverses the archive rule, so the checker reports that contradiction once.

### Try the omission check

Paste these two lines into **Reference policy** in the live demo.

```text
Staff must sign the form.
Staff must attach receipts.
```

Enter `Staff must sign the form.` as the **AI answer**. The claim is supported. The missing-facts section lists the receipt requirement. Add the second sentence to the answer and run again to clear the section.

The checker treats the whole reference as the coverage scope. It looks for explicit obligations and prohibitions such as “must”, “shall”, “required”, “mandatory” and “cannot”. It keeps conditional wording for human review, skips conflicting or hedged rules, and ignores ordinary permissions and recommendations. For a narrow question, supply the relevant excerpt. The overall verdict describes the claims made, so a supported answer can be incomplete.

### Run the tests

Run the core and CLI tests with Python alone.

```sh
python3 -m unittest -v test_checker test_grounding
```

The full suite includes the FastAPI tests. After installing the web dependencies below, run `python -m unittest -v`. The current suite has 35 test methods. It covers the six examples, role reversals, weak evidence, deadlines, conditions, omissions, invalid inputs and the HTTP response.

## Examples

The fictional [workplace policy](examples/policy.txt) deliberately gives conflicting instructions about studio access. Run any row by replacing the answer filename in the quick review command.

| Answer file | Overall verdict | What to look for |
| --- | --- | --- |
| [supported.txt](examples/supported.txt) | supported | “two” matches the limit of 2 days per week. |
| [unsupported.txt](examples/unsupported.txt) | unsupported | The policy mentions guests but gives no cafeteria permission. |
| [contradicted.txt](examples/contradicted.txt) | contradicted | The deadline changes from 30 to 45 days and the archive prohibition is reversed. |
| [off-topic.txt](examples/off-topic.txt) | off-topic | The statement about Saturn shares no topic with the policy. |
| [uncertain.txt](examples/uncertain.txt) | uncertain | Both studio rules appear as evidence. |
| [mixed.txt](examples/mixed.txt) | mixed | Remote work is supported, the travel allowance is unsupported, and archive access is contradicted. |

**Mixed** applies only to the full answer when its claims have different verdicts. Otherwise the summary repeats the common verdict. The checker omits quotes when the only connection is a shared actor or a generic action. For example, the archive rule mentions guests but says nothing about cafeteria access. An off-topic result reports the absence of a relevant passage.

## How to follow the code

1. [checker.py](checker.py) starts the full report in `evaluate(policy, answer)`. It parses the policy, extracts individual claims and aligns a small set of equivalent role names. The original `check(policy, answer)` function returns the summary and claim results for existing Python callers.
2. `judge()` retrieves candidates from shared terms. It checks ordered wording, scope, polarity and quantities before granting support. For example, “can enter” and “cannot enter” share the same action but lead to opposite decisions.
3. `missing_requirements()` checks coverage in the other direction. It compares normalized policy requirements with the claims, ignoring polarity and numeric values for coverage so a reversed rule or wrong deadline can be addressed by the claim verdict. A changed action or missing condition can still leave a requirement uncovered.
4. [api.py](api.py) exposes the report through `POST /api/check`. [The frontend](static/app.js) displays the returned `summary`, `claims` and `missing_required_facts` and includes them in copied results.

For your own files, supply UTF-8 text. Use `--answer-file` or pass a string directly.

```sh
python3 checker.py examples/policy.txt --answer "Guests can enter the archive."
```

A completed check exits with code 0 for every verdict. Invalid arguments and unreadable or empty inputs exit with code 2.

## Checking common policy variations

- An answer that repeats “only if their manager approves and their probation has ended” keeps both conditions together. A following “They can also…” can inherit a simple plural subject such as “Guests with written approval”.
- The checker treats cab fares and taxi fares as equivalent and recognizes “are allowed into” as permission to enter. It assumes staff/employees and supervisor/manager are interchangeable when the policy uses just one label in each pair. If the policy uses both, the labels stay distinct.
- A general permission alongside an explicit ban for a subgroup such as “Employees on probation” produces **uncertain** with both passages. A claim granting that subgroup the banned action produces **contradicted**.
- The checker compares one changed amount in a matching rule, including currency caps and deadlines. It treats whole multiples of 24 elapsed hours as days for simple “within” deadlines. Business days and calendar days keep their own labels.

## Limitations

This is a conservative rule-based check for short, similarly phrased statements. Use one self-contained rule per line in the policy.

- Paraphrases, pronouns, abbreviations and multi-sentence exceptions can cause missed matches. A shared word can make an unrelated claim look relevant.
- Coordinated lists and complex negation can split incorrectly. The checker assumes a shared auxiliary, including its negation, applies to both verbs in a simple coordination.
- Numeric checks use a small list of patterns. They cannot calculate dates or convert arbitrary units. For matching mandatory “within” deadlines, a shorter requirement adds an unsupported restriction, while a longer deadline contradicts the policy. For example, submitting in 15 days meets a 30-day deadline, but the policy gives no basis for requiring submission in 15 days.
- The checker detects conflicts within matching patterns and recognizes some subgroup bans. The checker cannot resolve competing exceptions, determine which rule takes precedence, or verify the policy itself.
- An unfamiliar paraphrase may look like an omission. A long policy can also contain obligations outside the intended question.

## What I would change next

I would let the reviewer select which rules the answer must cover. For example, an answer about archive access can be complete for that question even when it omits a receipt deadline elsewhere in the document. I would test that change on labeled policy, question and answer triples and measure how often the checker flags an irrelevant omission or misses a required fact.

## Run the optional web app locally

From the project directory, use Python 3.12 to create a virtual environment and install the web and test dependencies.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn api:app --port 8765
```

Open [Groundcheck](http://127.0.0.1:8765/) and choose any of the six examples. To check your own text, paste it or load UTF-8 .txt files and click **Check grounding**. Expand a claim to review its evidence and reason. The page accepts up to 20,000 characters of policy and 5,000 characters of answer. The server processes text in memory.

The API accepts JSON with `policy` and `answer` fields. See [local API docs](http://127.0.0.1:8765/docs) for the response schema.

```sh
curl -X POST http://127.0.0.1:8765/api/check -H 'Content-Type: application/json' -d '{"policy":"Staff must sign the form. Staff must attach receipts.","answer":"Staff must sign the form."}'
```
