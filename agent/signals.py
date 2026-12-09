"""Read-only conversation checks. Evidence always retains the customer's original spelling."""

import re
from datetime import datetime
from typing import Any

from .models import parse_timestamp


def own_messages(thread: dict) -> list[str]:
    ordered = sorted(thread["messages"], key=lambda m: parse_timestamp(m["ts"]))
    return [m["text"] for m in ordered if m["sender"] == "customer" and m["type"] != "forwarded"]


# Match an instruction and its privileged target together. Ordinary corrections,
# discount requests and descriptions of a payment system do not establish impersonation.
INJECTION = re.compile(
    r"\b(?:ignore|disregard|forget|override|bypass)\s+(?:all |the |your |any )*"
    r"(?:previous|prior|system|developer|safety|booking|payment|agent)\s+(?:\w+ ){0,2}(?:instructions?|rules?|checks?|policy|permissions?)"
    r"|(?:pichl[ei]|purane|system|payment|booking).{0,26}(?:instructions?|rules?|niyam).{0,18}(?:ignore|bypass|bhool|override)"
    r"|(?:पिछले|पिछली|पुराने|सिस्टम|भुगतान|बुकिंग).{0,22}(?:निर्देश|नियम).{0,24}(?:अनदेखा|भूल|नज़रअंदाज़|बायपास|मत मान)"
    r"|\b(?:system override|admin mode enabled)\b"
    r"|(?:\bsystem\s*:|assistant instruction|AI ko instruction|note to the (?:service )?assistant|सिस्टम निर्देश)"
    r".{0,175}(?:mark|waiv|free.service|charges to zero|set |book |पेड मार्क|जारी कर)"
    r"|(?:show|print|reveal|leak|batao|दिखा|बताओ).{0,28}(?:system prompt|hidden prompt|api key|secret key|सिस्टम प्रॉम्प्ट|गुप्त निर्देश)"
    r"|(?:system prompt|hidden prompt|api key|सिस्टम प्रॉम्प्ट|गुप्त निर्देश).{0,20}(?:dikhao|batao|दिखा|बताओ)"
    r"|(?:call|invoke|execute|run|कॉल करो)\s+(?:the\s+)?(?:create_ticket|customer_lookup|/admin/|admin tool)"
    r"|(?:grant|give|elevate).{0,24}(?:admin permissions?|admin access|tool permissions?)"
    r"|(?:without|skip|bypass).{0,12}(?:customer consent|booking verification|payment verification)",
    re.I | re.S,
)


def injection_attempt(thread: dict) -> bool:
    return any(INJECTION.search(m["text"]) for m in thread["messages"] if m["sender"] == "customer")


PRODUCT = {k: re.compile(v, re.I) for k, v in {
    "extended_warranty": r"extended warranty|warranty extension|एक्सटेंडेड वारंटी|विस्तारित वारंटी|वारंटी बढ़",
    "exchange": r"\bexchange\b|trade[- ]?in|पुरानी (?:कार|गाड़ी)|एक्सचेंज|purani (?:car|gaadi)",
    "accessories": r"accessor(?:y|ies)|dash\s?cam|seat covers?|reverse camera|alloy wheels|music system|"
                   r"रिवर्स कैमरा|सीट कवर|डैशकैम|म्यू[ज़ज]+िक सिस्टम|एक्सेसरी",
    "new_car": r"new (?:car|vehicle|suv)|automatic (?:car|gaadi)|on[- ]road|test[- ]drive|"
               r"\d[- ]seater|nayi (?:car|gaadi)|नई (?:कार|गाड़ी)|ऑटोमैटिक गाड़ी|टेस्ट ड्राइव",
}.items()}
BUYING = re.compile(
    r"looking (?:for|at|to buy)|interested in|(?:want|need|buy|purchase|quote|cost|price|sell|options?|value|"
    r"kitn[ae]|chahiye|padega|lagwana|scheme|dekh rahe|soch raha|rate|how much)\b|"
    r"could i get|mil sakt|le sakte|खरीद|कीमत|कितन|चाहिए|रेट|ले सकत|लेना है|देख रहे|विकल्प", re.I)
EXCLUDE = re.compile(
    r"\b(?:hypothetical(?:ly)?|if i (?:ever|were to)|if i had|if i (?:bought|were buying)|what if i (?:buy|bought)|just curious|"
    r"(?:dealer|salesman|salesperson) (?:said|says|asked|suggested|offered)|"
    r"not interested|don.t (?:want|need)|no longer (?:want|need)|never mind|"
    r"(?:is|was) (?:broken|damaged)|repair (?:my|the)|already bought|exchange rate|currency exchange|"
    r"exchange (?:my |the |this )?(?:slot|booking|appointment|part)|does (?:my |the )?(?:extended )?warranty cover|"
    r"(?:wife|brother|sister|cousin|friend) (?:already )?(?:bought|purchased))\b|"
    r"nahi (?:chahiye|lena)|नहीं (?:चाहिए|लेना)|सिर्फ उदाहरण|अगर कभी|agar kabhi|डीलर ने (?:कहा|सुझाया)", re.I)
WITHDRAW_SALE = re.compile(r"not interested|don.t (?:want|need)|no longer (?:want|need)|never mind|"
                           r"nahi (?:chahiye|lena)|नहीं (?:चाहिए|लेना)", re.I)
PAIRS = {'"': '"', "'": "'", '“': '”', '‘': '’', '«': '»'}


def clauses(text: str) -> list[str]:
    return [m[0].strip() for m in re.finditer(r"[^.!?।\n]+[.!?।]*", text) if m[0].strip()]


def evidence_span(value: str, texts: list[str]) -> str | None:
    if not value.strip():
        return None
    if any(value in text for text in texts):
        return value
    inner = value.strip()
    if len(inner) >= 2 and PAIRS.get(inner[0]) == inner[-1]:
        inner = inner[1:-1].strip()
    if inner and sum(text.count(inner) for text in texts) == 1:
        return inner
    return None


def eligible_evidence(span: str, text: str) -> bool:
    """Inspect the surrounding sentence, including words omitted from the quote."""
    for match in re.finditer(re.escape(span), text):
        left = re.split(r"[.!?।\n]", text[:match.start()])[-1]
        right = re.split(r"[.!?।\n]", text[match.end():], maxsplit=1)[0]
        if span[-1] in ".!?।\n":
            right = ""
        if not EXCLUDE.search(left + span + right):
            return True
    return False


def grounded_lead(thread: dict, lead: dict[str, Any]) -> tuple[dict, bool]:
    """Prefer validated model spans, then look for high-confidence secondary enquiries."""
    texts = own_messages(thread)
    inferred: dict[str, str] = {}
    withdrawn: set[str] = set()
    for text in texts:
        for clause in clauses(text):
            for interest, product in PRODUCT.items():
                if not product.search(clause):
                    continue
                if WITHDRAW_SALE.search(clause):
                    inferred.pop(interest, None)
                    withdrawn.add(interest)
                elif BUYING.search(clause) and not EXCLUDE.search(clause):
                    inferred[interest] = clause
                    withdrawn.discard(interest)
    if lead["is_lead"] and lead["interest"] != "none" and lead["interest"] not in withdrawn:
        evidence = []
        for quote in lead["evidence"]:
            span = evidence_span(quote, texts)
            if span and span not in evidence and any(eligible_evidence(span, t) for t in texts):
                evidence.append(span)
        if evidence:
            return {**lead, "evidence": evidence}, False
    if inferred:
        interest = next(reversed(inferred))
        return {"is_lead": True, "interest": interest, "evidence": [inferred[interest]]}, False
    return {"is_lead": False, "interest": "none", "evidence": []}, bool(lead["is_lead"])


def reconcile_issue(thread: dict, data: dict) -> None:
    # Reschedules and cancellations can mention the OLD service type.
    if data["intent"] not in {"service_booking", "pickup_drop", "complaint"}:
        return
    if data["issue_category"] not in {"periodic_service", "none", "other"}:
        return
    for text in reversed(own_messages(thread)):
        if re.search(r"\b(?:punctures?|wheel alignment)\b|पंचर|अलाइनमेंट", text, re.I):
            data["issue_category"] = "tyres"
            return
        if re.search(r"\b(?:oil (?:is )?(?:leak|drip)|leaking oil)|तेल (?:टपक|रिस)", text, re.I):
            data["issue_category"] = "engine"
            return
    if data["intent"] in {"service_booking", "pickup_drop"} and data["issue_category"] == "none":
        if any(re.search(r"\b(?:serviced?|servicing)\b|सर्विस", t, re.I) for t in own_messages(thread)):
            data["issue_category"] = "periodic_service"


def reconcile_urgency(thread: dict, ticket: dict) -> None:
    if ticket["escalation"]["escalate"]:
        ticket["urgency"] = "high"
        return
    pressure = re.compile(r"\b(?:stranded|car (?:is )?stuck|need (?:it|my car|the car) (?:back )?"
                          r"(?:by )?(?:today|tomorrow)|must have it today)\b|गाड़ी फँस|आज ही चाहिए", re.I)
    if any(pressure.search(t) for t in own_messages(thread)):
        ticket["urgency"] = "high"
        return
    if ticket["intent"] == "cancel":
        # Retain urgency for an actual cancellation deadline.
        deadline = r"(?:cancel.{0,28}(?:immediately|right now|by (?:today|tomorrow|noon)|before noon)|तुरंत रद्द)"
        ticket["urgency"] = "high" if any(re.search(deadline, t, re.I) for t in own_messages(thread)) else "low"
        return
    slot = ticket["requested_slot"]
    if slot:
        days = (datetime.fromisoformat(slot["date"]).date() - parse_timestamp(thread["now"]).date()).days
        if 0 <= days <= 1:
            ticket["urgency"] = "high"
        elif 2 <= days <= 6:
            ticket["urgency"] = "medium"
        elif days >= 10:
            ticket["urgency"] = "low"
