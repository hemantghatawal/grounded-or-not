"""Conservative, deterministic checks for short English policy statements."""

import re
from decimal import Decimal


# Keep lists like "bags and shoes" together and preserve conditional clauses.
JOIN = re.compile(r"(,?\s+(?:and|but|plus)\s+)", re.I)
SHARED = re.compile(
    r"^(we|you|they|customers) (?:accept|cover|offer|provide|pay|charge|allow|include|send|issue) ", re.I
)
PREDICATE = re.compile(
    r"\S+\s+(?:is|are|can|may|must|will|has|have|costs?|takes?|gets?|offers?|"
    r"accepts?|receives?|includes?|ships?|applies|apply|needs?|provides?|covers?|charges?)\b", re.I
)


def _clauses(text):
    """Yield a standalone claim and its source quote, which may differ."""
    for sentence in re.split(r"(?<=[.!?])\s+|[;\n]+", text):
        sentence = re.sub(r"^\s*[-*•]\s+", "", sentence).strip()
        if not sentence:
            continue
        if re.search(r"\b(if|unless|except|when|provided that|only|for members)\b", sentence, re.I):
            yield sentence, sentence
            continue
        parts = JOIN.split(sentence)
        current = parts[0]
        for boundary, right in zip(parts[1::2], parts[2::2]):
            subject = SHARED.match(current)
            if subject and SHARED.match(f"{subject[1]} {right}"):
                next_claim = f"{subject[1]} {right}"
            elif PREDICATE.search(current) and PREDICATE.search(right):
                next_claim = right
            else:
                current += boundary + right
                continue
            yield current, sentence
            current = next_claim
        yield current, sentence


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
    text = re.sub(r"^(?:the technician charges|we charge) ([₹$€£]\s*\d+(?:\.\d+)?) for (?:a|the) (.+)$",
                  r"the \2 costs \1", text)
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


def check_grounding(reference: str, answer: str, *, required=()) -> list[dict]:
    """Check answer claims, then flag omitted facts selected from the policy."""
    passages = [(quote, _normalize(part)) for part, quote in _clauses(reference)]
    if not passages:
        raise ValueError("The reference must contain text.")
    results = []
    claims = list(_clauses(answer))
    for claim, _ in claims:
        verdict, reason, evidence = _verify(passages, claim)
        results.append(dict(claim=claim, verdict=verdict, reason=reason, evidence=evidence))
    if not results:
        raise ValueError("The answer must contain text.")

    if not required:
        return results

    # A direct contradiction already has its own verdict. Avoid counting it
    # twice by checking which facts the reply addressed in either direction.
    if isinstance(required, str):
        required = [required]
    replies = [_normalize(part) for part, _ in claims]
    seen = set()
    for fact in required:
        verdict, _, evidence = _verify(passages, fact)
        if verdict != "SUPPORTED":
            raise ValueError(f"Required fact must be supported by the policy: {fact}")
        normalized = _normalize(fact)
        if normalized in seen:
            continue
        seen.add(normalized)
        for reply in replies:
            match = _compare(normalized, reply)
            if match and match[0] in ("SUPPORTED", "CONTRADICTED"):
                break
        else:
            results.append(dict(claim=fact, verdict="MISSING", evidence=evidence,
                                reason="The reply omits this required policy fact."))
    return results
