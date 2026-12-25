# policy-grounding-checker

Check a short English answer against a plain-text policy. Each claim gets a verdict, a reason, and a quote when a relevant passage exists. The CLI uses only the Python 3.10+ standard library. The optional web app uses FastAPI and serves a plain HTML, CSS and JavaScript frontend.

## Run the web app

From the project directory, use Python 3.12 to create a virtual environment and install the web and test dependencies.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn api:app --port 8765
```

Open [Groundcheck](http://127.0.0.1:8765/) and choose any of the six examples. To check your own text, paste it or load UTF-8 .txt files and click **Check grounding**. Expand a claim to review its evidence and reason. The page accepts up to 20,000 characters of policy and 5,000 characters of answer. The server processes text in memory.

To let others on a trusted local network try it, start with `python -m uvicorn api:app --host 0.0.0.0 --port 8765` and share `http://<your-LAN-IP>:8765/`. Anyone who can reach the server can use it without signing in.

The [interactive API docs](http://127.0.0.1:8765/docs) describe both endpoints. GET /api/examples returns the built-in policy and answers. POST /api/check returns a summary and a list of claims with verdicts, evidence and reasons.

```sh
curl -X POST http://127.0.0.1:8765/api/check -H 'Content-Type: application/json' -d '{"policy":"Guests cannot enter the archive.","answer":"Guests can enter the archive."}'
```

## Run the CLI

From this directory, supply the reference policy and either inline text or an answer file. Use UTF-8 for both files.

```sh
python3 checker.py examples/policy.txt --answer "Guests can enter the archive."
python3 checker.py examples/policy.txt --answer-file examples/mixed.txt
```

The first command prints:

```text
Overall: contradicted

1. [contradicted] Guests can enter the archive
   Policy: "Guests cannot enter the archive."
   Reason: One statement negates the other for the same action and scope.
```

A completed check exits with code 0 for every verdict. Missing, unreadable, or empty inputs produce an error and exit code 2.

## Examples

The fictional [workplace policy](examples/policy.txt) deliberately gives conflicting instructions about studio access. Run any row by replacing the answer filename in the second command above.

| Answer file | Overall verdict | What to look for |
| --- | --- | --- |
| [supported.txt](examples/supported.txt) | supported | “two” matches the limit of 2 days per week. |
| [unsupported.txt](examples/unsupported.txt) | unsupported | The policy mentions guests but gives no cafeteria permission. |
| [contradicted.txt](examples/contradicted.txt) | contradicted | The deadline changes from 30 to 45 days and the archive prohibition is reversed. |
| [off-topic.txt](examples/off-topic.txt) | off-topic | The statement about Saturn shares no topic with the policy. |
| [uncertain.txt](examples/uncertain.txt) | uncertain | Both studio rules appear as evidence. |
| [mixed.txt](examples/mixed.txt) | mixed | Remote work is supported, the travel allowance is unsupported, and archive access is contradicted. |

**Mixed** applies only to the full answer when its claims have different verdicts. Otherwise the summary repeats the common verdict. The checker omits quotes when the only connection is a shared actor or a generic action. For example, the archive rule mentions guests but says nothing about cafeteria access. An off-topic result reports the absence of a relevant passage.

## How it works

1. Split on sentence boundaries, semicolons and newlines. Split simple answer clauses joined by “and” or “but”, carrying forward shared subjects and auxiliaries where possible.
2. Retrieve policy sentences using shared content words. Overlap can identify a topic but cannot earn a supported verdict.
3. Compare ordered tokens, retaining subjects, actions, conditions, units and modal verbs. Normalize case, common contractions, number words from zero through ten, and selected unit plurals. Compare negation and decimal quantities separately.
4. Require a matching pattern for support or direct contradiction. Check explicit boundaries such as “within” and “up to” as stated policy limits. Treat conflicting matches, changed roles with the same vocabulary, and unclear amounts as uncertain. Flag extra details that the related passage does not establish.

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
- Conflicts are detected within the same normalized pattern. The checker cannot resolve competing exceptions, determine which rule takes precedence, or verify the policy itself.

## Tests

```sh
python3 -m unittest -v test_checker test_grounding
# Full suite with the web environment activated
python -m unittest -v
```

The suite checks the example files, evidence, claim splitting, negation, quantities, ambiguous wording, missing conditions and CLI errors.
