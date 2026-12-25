"""A conservative policy checker for short, plain-English rules."""

import argparse
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

TOKEN = re.compile(r"\d+(?:\.\d+)?|[a-z]+|[%$£€]|[^\s.,!?]", re.I)
NUMBER = re.compile(r"\d+(?:\.\d+)?")
AUX = set("can cannot may must shall should will could might would do does are is be".split())
NEGATIVE = {"not", "never", "no", "cannot", "prohibited", "forbidden", "disallowed"}
HEDGES = set("usually generally sometimes normally approximately about roughly typically".split())
GENERIC = AUX | NEGATIVE | HEDGES | set(
    "a an the to of and or for from on in at by with within up per after before "
    "days day hours hour weeks week months month allowed permitted required".split()
)
UNITS = set("day hour week month year minute dollar item request visit".split())
WORDS = dict(zip("zero one two three four five six seven eight nine ten".split(), map(str, range(11))))


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?;])\s+|\n+", text) if s.strip()]


# Keep the subject and auxiliary for coordinated predicates such as
# "staff may print forms and scan receipts".
CLAUSE = re.compile(
    r"^(.+?)\s+((?:can|cannot|may|must|shall|should|will|are|is)(?:\s+not)?)\b", re.I
)


def claims(answer):
    for sentence in sentences(answer):
        parts = re.split(r",?\s+(?:and(?: also)?|but|also)\s+", sentence.rstrip(".;!"), flags=re.I)
        subject = modal = ""
        for part in parts:
            if not part.strip():
                continue
            first = part.split()[0].lower()
            match = CLAUSE.match(part)
            if first in AUX and subject:
                modal = " ".join(part.split()[:2]) if part.lower().startswith(first + " not ") else first
                part = f"{subject} {part}"
            elif match:
                subject, modal = match.groups()
            elif subject and not re.match(r"\w+s\s+\w+", part, re.I):
                part = f"{subject} {modal} {part}"
            yield part


@dataclass
class Rule:
    text: str
    terms: set
    frame: tuple
    numbers: tuple
    negative: bool
    ambiguous: bool


def parse(text):
    normalized = text.lower().replace("’", "'").replace("can't", "cannot").replace("n't", " not")
    words = TOKEN.findall(normalized)
    terms = {w for w in words if w.isalpha() and w not in GENERIC and w not in WORDS}
    negatives = sum(w in NEGATIVE for w in words)
    ambiguous = negatives > 1 or bool(HEDGES.intersection(words)) or "?" in text
    frame = []
    numbers = []
    for index, word in enumerate(words):
        if word in {"not", "never"} and index and words[index - 1] in AUX:
            continue
        if word == "cannot":
            word = "can"
        if word in {"prohibited", "forbidden", "disallowed", "permitted"}:
            word = "allowed"
        word = WORDS.get(word, word)
        if NUMBER.fullmatch(word):
            numbers.append(Decimal(word))
            word = "#"
        elif word.endswith("s") and word[:-1] in UNITS:
            word = word[:-1]
        frame.append(word)
    return Rule(text, terms, tuple(frame), tuple(numbers), bool(negatives), ambiguous)


@dataclass
class Result:
    claim: str
    verdict: str
    evidence: list[str]
    reason: str


def evidence_terms(rule):
    # In "guests may use the cafeteria", the topic is "cafeteria".
    # A shared actor or a verb like "use" alone is too weak to quote.
    for index, word in enumerate(rule.frame):
        if word in AUX:
            predicate = [w for w in rule.frame[index + 1:] if w in rule.terms]
            if predicate:
                return set(predicate[1:] or predicate)
            break
    return rule.terms


def judge(claim, policy):
    related = [rule for rule in policy if rule.terms & claim.terms]
    topics = evidence_terms(claim)
    candidates = [
        r for r in related
        if r.frame == claim.frame or r.terms == claim.terms or topics & evidence_terms(r)
    ]
    candidates.sort(key=lambda r: len(r.terms & claim.terms), reverse=True)
    if not claim.terms or claim.ambiguous:
        return Result(claim.text, "uncertain", [r.text for r in candidates[:1]],
                      "The claim has ambiguous wording or lacks a clear topic.")
    if not related:
        return Result(claim.text, "off-topic", [], "No shared policy topic found.")

    if not candidates:
        return Result(claim.text, "unsupported", [],
                      "The policy mentions related terms but gives no rule for this action.")

    matches = [r for r in candidates if r.frame == claim.frame]
    if not matches:
        nearest = candidates[0]
        if nearest.ambiguous or nearest.terms == claim.terms:
            return Result(claim.text, "uncertain", [nearest.text],
                          "The wording or scope differs. The relationship is unclear.")
        extra = claim.terms - nearest.terms
        if extra and nearest.terms <= claim.terms:
            reason = "The passage does not establish the added detail: " + ", ".join(sorted(extra)) + "."
            return Result(claim.text, "unsupported", [nearest.text], reason)
        return Result(claim.text, "unsupported", [nearest.text],
                      "The related passage does not establish this claim.")

    evidence = [r.text for r in matches]
    if any(r.ambiguous for r in matches):
        return Result(claim.text, "uncertain", evidence, "A qualifier or negation makes the rule ambiguous.")
    if len({(r.negative, r.numbers) for r in matches}) > 1:
        return Result(claim.text, "uncertain", evidence, "Matching policy passages give conflicting rules.")

    rule = matches[0]
    opposite = rule.negative != claim.negative
    if rule.numbers != claim.numbers:
        frame = " ".join(rule.frame)
        unclear = Result(claim.text, "uncertain", evidence,
                         "The scope of the numerical difference is unclear.")
        if rule.negative or opposite or len(rule.numbers) > 1:
            return unclear

        deadline = re.search(r"\bwithin # ((?:business |calendar )?(?:minute|hour|day|week|month|year))\b", frame)
        if deadline:
            if not {"must", "shall", "required", "due"}.intersection(rule.frame):
                return unclear
            limit, stated = rule.numbers[0], claim.numbers[0]
            unit = deadline.group(1)
            duration = f"{limit} {unit}" + ("" if limit == 1 else "s")
            if stated < limit:
                return Result(claim.text, "unsupported", evidence,
                              f"The policy allows {duration}. It does not require the shorter "
                              f"{stated}-{unit} deadline.")
            return Result(claim.text, "contradicted", evidence,
                          f"The claimed {stated}-{unit} deadline exceeds the policy limit of {duration}.")

        fixed = any(marker in frame for marker in (
            "within #", "up to #", "at most #", "at least #", "exactly #",
            "is #", "are #", "maximum of #", "minimum of #", "receive #",
            "receive $ #", "expires after #", "lasts #", "costs #", "costs $ #",
            "have #", "has #", "entitled to #",
        ))
        if not fixed:
            return unclear
        return Result(claim.text, "contradicted", evidence,
                      f"Policy specifies {rule.numbers[0]}, claim specifies {claim.numbers[0]} for the same rule.")
    if opposite:
        return Result(claim.text, "contradicted", evidence, "One statement negates the other for the same action and scope.")
    return Result(claim.text, "supported", evidence,
                  "The wording matches after normalization, including negation and quantities.")


def check(policy, answer):
    rules = [parse(s) for s in sentences(policy)]
    results = [judge(parse(s), rules) for s in claims(answer)]
    if not rules or not results:
        raise ValueError("Policy and answer must both contain text.")
    verdicts = {r.verdict for r in results}
    summary = results[0].verdict if len(verdicts) == 1 else "mixed"
    return summary, results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policy", type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--answer")
    source.add_argument("--answer-file", type=Path)
    args = parser.parse_args()
    try:
        answer = args.answer_file.read_text(encoding="utf-8") if args.answer_file else args.answer
        summary, results = check(args.policy.read_text(encoding="utf-8"), answer)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    print(f"Overall: {summary}")
    for index, result in enumerate(results, 1):
        print(f"\n{index}. [{result.verdict}] {result.claim}")
        for quote in result.evidence:
            print(f'   Policy: "{quote}"')
        if not result.evidence:
            print("   Policy: no relevant passage found")
        print(f"   Reason: {result.reason}")


if __name__ == "__main__":
    main()
