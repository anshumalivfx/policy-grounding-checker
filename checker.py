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


# Only carry a modal into a fragment that starts with a recognizable action.
ACTIONS = set("access apply attach buy claim collect copy download enter file order pay print "
              "receive request scan share sign submit travel use view work".split())
CONDITION = re.compile(r"\b(?:if|unless|when|provided|except|while)\b", re.I)
JOIN = re.compile(r",?\s+(?:and(?: also)?|but|also)\s+", re.I)


def clauses(sentence):
    """Keep conditions and object lists attached to their governing action."""
    start = 0
    for join in JOIN.finditer(sentence):
        left = sentence[start:join.start()]
        right = sentence[join.end():]
        first = right.split()[0].lower() if right.strip() else ""
        if CONDITION.search(left) and "but" not in join.group().lower():
            continue
        if first in AUX or first in ACTIONS or CLAUSE.match(right) or "but" in join.group().lower():
            yield left
            start = join.end()
    yield sentence[start:]


def claims(answer):
    previous = ""
    for sentence in sentences(answer):
        subject = modal = ""
        if previous:
            sentence = re.sub(r"^They\s+(?=(?:can|may|must|shall|should|will)\b)",
                              previous + " ", sentence, flags=re.I)
        sentence = re.sub(r"\b(can|may|must|shall|should|will) also\b", r"\1", sentence, flags=re.I)
        for part in clauses(sentence.rstrip(".;!")):
            if not part.strip():
                continue
            first = part.split()[0].lower()
            match = CLAUSE.match(part)
            if first in AUX and subject:
                modal = " ".join(part.split()[:2]) if part.lower().startswith(first + " not ") else first
                part = f"{subject} {part}"
            elif match:
                subject, modal = match.groups()
            elif subject and first in ACTIONS:
                part = f"{subject} {modal} {part}"
            yield part
        # Resolve only a simple plural group, optionally qualified by "with" or "on".
        previous = subject if re.fullmatch(r"\w+s(?: (?:with|on) [\w ]+)?", subject, re.I) else ""


@dataclass
class Rule:
    text: str
    terms: set
    frame: tuple
    numbers: tuple
    negative: bool
    ambiguous: bool
    role_aliases: tuple = ()
    requirement: str = ""


def normalize_wording(text):
    text = re.sub(r"\b(are|is) (not )?(?:allowed|permitted) to\b",
                  lambda m: "cannot" if m[2] else "can", text)
    text = re.sub(r"\b(are|is) (not )?(?:allowed|permitted) into\b",
                  lambda m: "cannot enter" if m[2] else "can enter", text)
    return re.sub(r"\bcab(?= fares?\b)", "taxi", text)


def parse(text):
    normalized = text.lower().replace("’", "'").replace("can't", "cannot").replace("n't", " not")
    words = TOKEN.findall(normalize_wording(normalized))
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
        if word == "#":
            word = "<hash>"
        elif NUMBER.fullmatch(word):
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


def permission_parts(rule):
    """Recognize a group, an optional 'on' qualifier and an unconditioned action."""
    frame = rule.frame
    if len(frame) < 3 or not frame[0].endswith("s"):
        return None
    modal = 3 if frame[1] == "on" else 1
    if len(frame) <= modal + 1 or frame[modal] not in {"may", "can"}:
        return None
    action = frame[modal + 1:]
    # A frequency cap cannot override a complete ban on the same activity.
    if not rule.negative and action[-6:] == ("up", "to", "#", "day", "per", "week"):
        action = action[:-6]
    if not action or set(action) & {"if", "unless", "except", "without", "with", "when"}:
        return None
    return frame[:modal], action


def check_exceptions(claim, related, matches):
    if claim.negative:
        return None
    parts = permission_parts(claim)
    if not parts:
        return None
    group, action = parts
    bans = []
    for rule in related:
        if not rule.negative or rule.ambiguous or rule.numbers:
            continue
        restriction = permission_parts(rule)
        if restriction and restriction[0][0] == group[0] and restriction[1] == action:
            bans.append((restriction[0], rule))
    if len(group) > 1 and not matches:
        specific = [r.text for actor, r in bans if actor == group]
        if specific:
            return Result(claim.text, "contradicted", specific,
                          "The policy prohibits this action for the specified group.")
    if len(group) == 1 and any(not r.negative and r.numbers == claim.numbers for r in matches):
        exceptions = [r for actor, r in bans if len(actor) > 1]
        if exceptions:
            return Result(claim.text, "uncertain", [r.text for r in matches + exceptions],
                          "The general permission omits a restriction for a subgroup.")
    return None


def elapsed_frame(rule):
    """Compare whole elapsed days only. Keep business and calendar units distinct."""
    frame = list(rule.frame)
    numbers = list(rule.numbers)
    for i, word in enumerate(frame):
        if word == "#" and i and frame[i - 1] == "within" and frame[i + 1:i + 2] == ["hour"]:
            position = frame[:i].count("#")
            hours = numbers[position]
            if hours.adjusted() < 25 and hours % 24 == 0:
                frame[i + 1] = "day"
                numbers[position] = hours / 24
    return tuple(frame), tuple(numbers)


def compare_elapsed(claim, equivalents, stated):
    evidence = [r.text for r in equivalents]
    if any(r.ambiguous or r.negative or claim.negative for r in equivalents):
        return Result(claim.text, "uncertain", evidence, "The deadline has unclear scope.")
    limits = {elapsed_frame(r)[1] for r in equivalents}
    if len(limits) != 1 or len(stated) != 1:
        return Result(claim.text, "uncertain", evidence, "Multiple quantities require review.")
    limit = limits.pop()[0]
    if stated[0] == limit:
        return Result(claim.text, "supported", evidence,
                      f"Both deadlines equal {limit} days using 24 hours per day.")
    return deadline_result(claim, evidence, limit, stated[0], "day")


def deadline_result(claim, evidence, limit, stated, unit):
    if not {"must", "shall", "required", "due"}.intersection(claim.frame):
        return Result(claim.text, "uncertain", evidence, "The deadline may be optional.")
    duration = f"{limit} {unit}" + ("" if limit == 1 else "s")
    if stated < limit:
        return Result(claim.text, "unsupported", evidence,
                      f"The policy allows {duration}. It does not require the shorter "
                      f"{stated}-{unit} deadline.")
    return Result(claim.text, "contradicted", evidence,
                  f"The claimed {stated}-{unit} deadline exceeds the policy limit of {duration}.")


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
    scope = check_exceptions(claim, related, matches)
    if scope:
        return scope
    if "within" in claim.frame:
        target, stated = elapsed_frame(claim)
        equivalents = [r for r in candidates if elapsed_frame(r)[0] == target]
        if any(r.frame != claim.frame for r in equivalents):
            return compare_elapsed(claim, equivalents, stated)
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
        unclear = Result(claim.text, "uncertain", evidence,
                         "The scope of the numerical difference is unclear.")
        if rule.negative or opposite:
            return unclear

        changes = [i for i, pair in enumerate(zip(rule.numbers, claim.numbers)) if pair[0] != pair[1]]
        if len(changes) != 1:
            return unclear
        index = changes[0]
        pos = [i for i, token in enumerate(rule.frame) if token == "#"][index]
        limit, stated = rule.numbers[index], claim.numbers[index]
        context = " ".join(rule.frame[max(0, pos - 4):pos + 1])
        deadline = re.match(r"within # ((?:business |calendar )?(?:minute|hour|day|week|month|year))\b",
                            " ".join(rule.frame[pos - 1:]))
        if deadline:
            return deadline_result(claim, evidence, limit, stated, deadline.group(1))

        fixed = any(context.endswith(marker) for marker in (
            "within #", "up to #", "up to $ #", "up to £ #", "up to € #", "at most #", "at least #", "exactly #",
            "is #", "are #", "maximum of #", "minimum of #", "receive #",
            "receive $ #", "expires after #", "lasts #", "costs #", "costs $ #",
            "have #", "has #", "entitled to #",
        ))
        if not fixed:
            return unclear
        return Result(claim.text, "contradicted", evidence,
                      f"Policy specifies {limit}, claim specifies {stated} for the same rule.")
    if opposite:
        return Result(claim.text, "contradicted", evidence, "One statement negates the other for the same action and scope.")
    reason = "The wording matches after normalization, including negation and quantities."
    if claim.role_aliases:
        reason = "The action and conditions match assuming equivalent roles (" + ", ".join(claim.role_aliases) + ")."
    return Result(claim.text, "supported", evidence, reason)


def align_roles(claim, rules):
    # Only map an alternate label if the reference uses exactly one of the pair.
    aliases = {}
    for left, right in (("staff", "employees"), ("supervisor", "manager")):
        if left in claim.frame or right in claim.frame:
            used = {word for r in rules for word in r.frame if word in (left, right)}
            if len(used) == 1:
                aliases[right if left in used else left] = next(iter(used))
    if aliases and set(aliases.values()).isdisjoint(claim.frame):
        tokens = list(claim.frame)
        for i, word in enumerate(tokens):
            if word not in aliases:
                continue
            if i == 0 and len(tokens) > 1 and tokens[1] in AUX:
                tokens[i] = aliases[word]
            elif word in {"supervisor", "manager"} and tokens[i + 1:i + 2] == ["approval"]:
                tokens[i] = aliases[word]
        claim.role_aliases = tuple(f"{k} = {v}" for k, v in aliases.items() if k not in tokens)
        claim.frame = tuple(tokens)
        claim.terms = {word for word in tokens if word.isalpha() and word not in GENERIC}
    return claim


@dataclass
class Report:
    summary: str
    claims: list[Result]
    missing_required_facts: list[str]


def is_required(rule):
    if rule.ambiguous or not rule.terms:
        return False
    words = set(rule.frame)
    if "required" in words or "mandatory" in words:
        return not rule.negative
    if words & {"must", "shall"}:
        return True
    return rule.negative and bool(words & {"can", "may", "allowed"})


def coverage_key(rule):
    # Ignore polarity and values here. A wrong assertion already has a verdict.
    frame, _ = elapsed_frame(rule)
    return frame


def missing_requirements(rules, assertions):
    mentioned = {coverage_key(item) for item in assertions if not item.ambiguous}
    variants = {}
    for rule in rules:
        frame, numbers = elapsed_frame(rule)
        variants.setdefault(frame, set()).add((rule.negative, numbers))

    missing = []
    for rule in rules:
        frame = coverage_key(rule)
        if is_required(rule) and frame not in mentioned and len(variants[frame]) == 1:
            missing.append(rule.requirement or rule.text)
            mentioned.add(frame)
    return missing


def policy_rules(policy):
    for sentence in sentences(policy):
        rule = parse(sentence)
        if is_required(rule) and JOIN.search(sentence) and not CONDITION.search(sentence):
            parts = list(claims(sentence))
            if len(parts) > 1:
                for part in parts:
                    item = parse(part)
                    item.requirement = part + "."
                    item.text = sentence
                    yield item
                continue
        yield rule


def evaluate(policy, answer):
    rules = list(policy_rules(policy))
    assertions = [align_roles(parse(s), rules) for s in claims(answer)]
    if not rules or not assertions:
        raise ValueError("Policy and answer must both contain text.")
    results = [judge(item, rules) for item in assertions]
    verdicts = {r.verdict for r in results}
    summary = results[0].verdict if len(verdicts) == 1 else "mixed"
    return Report(summary, results, missing_requirements(rules, assertions))


def check(policy, answer):
    """Keep the original two-value interface for Python callers."""
    report = evaluate(policy, answer)
    return report.summary, report.claims


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policy", type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--answer")
    source.add_argument("--answer-file", type=Path)
    args = parser.parse_args()
    try:
        answer = args.answer_file.read_text(encoding="utf-8") if args.answer_file else args.answer
        report = evaluate(args.policy.read_text(encoding="utf-8"), answer)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    print(f"Overall: {report.summary}")
    for index, result in enumerate(report.claims, 1):
        print(f"\n{index}. [{result.verdict}] {result.claim}")
        for quote in result.evidence:
            print(f'   Policy: "{quote}"')
        if not result.evidence:
            print("   Policy: no relevant passage found")
        print(f"   Reason: {result.reason}")

    if report.missing_required_facts:
        print("\nMissing required facts (whole policy):")
        for fact in report.missing_required_facts:
            print(f"- {fact}")


if __name__ == "__main__":
    main()
