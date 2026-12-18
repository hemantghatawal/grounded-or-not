"""Conservative, deterministic checks for short English policy statements."""

import re
from decimal import Decimal


# Keep a list like "bags and shoes" together. Only split before a new subject
# and a recognizable verb. Keep conditionals intact rather than losing scope.
JOIN = re.compile(r",?\s+(?:and|but|plus)\s+", re.I)
PREDICATE = re.compile(
    r"\S+\s+(?:is|are|can|may|must|will|has|have|costs?|takes?|gets?|offers?|"
    r"accepts?|receives?|includes?|ships?|applies|apply|needs?|provides?)\b", re.I
)


def _clauses(text):
    for sentence in re.split(r"(?<=[.!?])\s+|[;\n]+", text):
        sentence = re.sub(r"^\s*[-*•]\s+", "", sentence).strip()
        if not sentence:
            continue
        if re.search(r"\b(if|unless|except|when|provided that|only)\b", sentence, re.I):
            yield sentence
            continue
        start = 0
        for join in JOIN.finditer(sentence):
            left = sentence[start:join.start()]
            right = sentence[join.end():]
            if PREDICATE.search(left) and PREDICATE.search(right):
                yield left
                start = join.end()
        yield sentence[start:]


def _normalize(text):
    text = " ".join(text.casefold().replace("’", "'").split()).rstrip(".!?")
    text = re.sub(r"\b(can't|cannot)\b", "can not", text)
    text = re.sub(r"\b(is|are)n't\b", r"\1 not", text)
    text = re.sub(r"\bbusiness (days?)\b", r"working \1", text)
    text = re.sub(r"\bitems?\b", "product", text)
    text = re.sub(r"\bproducts\b", "product", text)
    text = re.sub(r"\bsend (?:the )?product back\b|\bsend back (?:the )?product\b",
                  "return product", text)
    text = re.sub(r"^you have (\d+) days to return (?:your |the )?(?:product|purchase)$",
                  r"returns are allowed within \1 days", text)
    text = re.sub(r"^(?:you|customers) (?:can|may) (not )?return (?:the |your )?product\b",
                  r"returns are \1allowed", text)
    text = re.sub(r"^product (?:can|may) (not )?be returned\b",
                  r"returns are \1allowed", text)
    text = re.sub(r"^returns are (not )?(?:accepted|permitted)\b",
                  r"returns are \1allowed", text)
    return re.sub(r"([₹$€£])\s+", r"\1", text)


# Full matches preserve qualifiers. For example, "delivery is free for members"
# is not an unconditional price. Do not compare numbers across different units.
PRICE = re.compile(r"(.+?) (?:costs?|is) ([₹$€£])(\d+(?:\.\d+)?)")
FREE = re.compile(r"(.+?) is free")
DURATION = re.compile(r"(.+? (?:within|exactly|is|takes?)) (\d+) ((?:working )?days?|hours?|weeks?)")
NEGATION = re.compile(
    r"(.+? (?:is|are|can)) (not )?"
    r"(allowed|available|included|free|required|refundable|accepted|returned)( .*)?"
)


def _price(text):
    if match := PRICE.fullmatch(text):
        return match[1], match[2], Decimal(match[3])
    if match := FREE.fullmatch(text):
        return match[1], None, Decimal(0)
    return None


def _compare(policy, claim):
    """Return a verdict and reason only when a rule establishes a relationship."""
    if policy == claim:
        return "SUPPORTED", "The policy states this after wording is normalized."

    # Two different exclusions can both be true. Only compare negation when
    # the underlying statements match, before trying numerical rules.
    a, b = NEGATION.fullmatch(policy), NEGATION.fullmatch(claim)
    if a and b and a[2] != b[2] and (a[1], a[3], a[4]) == (b[1], b[3], b[4]):
        return "CONTRADICTED", "The policy states the opposite for the same conditions."
    if re.search(r"\b(not|never|no|unless|except)\b", policy + " " + claim):
        return None

    a, b = _price(policy), _price(claim)
    if a and b and a[0] == b[0] and (not a[1] or not b[1] or a[1] == b[1]):
        if a[2] == b[2]:
            return "SUPPORTED", "The policy confirms the same price."
        return "CONTRADICTED", "The policy gives a different price for the same service."

    a, b = DURATION.fullmatch(policy), DURATION.fullmatch(claim)
    if a and b and a[1] == b[1] and a[3].rstrip("s") == b[3].rstrip("s"):
        if a[2] == b[2]:
            return "SUPPORTED", "The duration and unit agree."
        if a[1].endswith(" within"):
            return "UNSUPPORTED", "The policy gives a different time limit. This promise is not verified."
        return "CONTRADICTED", "The policy states a different fixed duration."

    return None


def _verify(passages, claim):
    target = _normalize(claim)
    terms = set(target.split())
    matches = {}
    for original, normalized in passages:
        if terms.isdisjoint(normalized.split()):
            continue
        result = _compare(normalized, target)
        if result:
            verdict, reason = result
            matches.setdefault(verdict, (reason, original))

    if "SUPPORTED" in matches and "CONTRADICTED" in matches:
        return "UNSUPPORTED", "The policy contains conflicting statements.", None
    for verdict in ("SUPPORTED", "CONTRADICTED", "UNSUPPORTED"):
        if verdict in matches:
            return verdict, *matches[verdict]
    return "UNSUPPORTED", "No policy passage verifies the full claim under these rules.", None


def check_grounding(reference: str, answer: str) -> list[dict]:
    """Return one record per detected claim in answer order. Reject empty input."""
    passages = [(part, _normalize(part)) for part in _clauses(reference)]
    if not passages:
        raise ValueError("The reference must contain text.")
    results = []
    for claim in _clauses(answer):
        verdict, reason, evidence = _verify(passages, claim)
        results.append(dict(claim=claim, verdict=verdict, reason=reason, evidence=evidence))
    if not results:
        raise ValueError("The answer must contain text.")
    return results
