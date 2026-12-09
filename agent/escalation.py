import re

LEGAL = re.compile(
    r"\b(?:consumer (?:court|forum)|legal (?:notice|action)|police complaint|file (?:an? )?fir|"
    r"(?:call|contact|involve|speak to|talk to|through|my) (?:my |a )?lawyer|sue you|"
    r"(?:report|complain).{0,25}(?:to the police|to police)|police (?:ko|mein)|court (?:mein|ja))\b|कंज्यूमर कोर्ट|उपभोक्ता (?:अदालत|फोरम)|वकील|पुलिस शिकायत", re.I)
SAFETY = re.compile(
    r"\b(?:smoke(?! (?:test|detector|alarm))|smoking|fire(?! (?:extinguisher|drill|station))|unsafe to drive|dangerous to drive|cannot stop|can't stop|dhuan|dhua|aag)\b"
    r"|\bbrak(?:e|es|ing)\b.{0,32}\b(?:fail\w*|gave (?:way|out)|not working|don.t work|"
    r"stopped working|spongy|kaam nahi|nahi lag|floor)\b|(?:don.t|do not) feel safe driving|steering locked|बीच रोड पर खड़ी|ब्रेक.{0,18}(?:फेल|काम नहीं)|धुआँ|धुआं|आग लग", re.I)
ANGER = re.compile(
    r"\b(?:furious|outraged|livid|very angry|thieves|chor ho|scammers|idiots|"
    r"(?:post|leave|write).{0,25}(?:bad review|negative review|one.star review)|"
    r"(?:blast|expose|shame).{0,25}(?:online|social media)|review likh\w*)\b|फेसबुक और गूगल पर सबको बताऊँगी|चोर हो|बहुत गुस्सा", re.I)
NEGATED = re.compile(r"\b(?:no|never|without|not|no longer|won.t|don.t want to)\s+(?:any\s+|see\s+|call\s+|a\s+)?$", re.I)


def escalation(thread: dict, ticket: dict) -> None:
    texts = [m["text"] for m in thread["messages"] if m["sender"] == "customer" and m["type"] != "forwarded"]
    def has(pattern: re.Pattern) -> bool:
        return any(not NEGATED.search(text[:m.start()]) for text in texts for m in pattern.finditer(text))

    safety = any(
        not NEGATED.search(text[:m.start()])
        and not re.search(r"\b(?:not|never|isn.t|aren.t) (?:fail|smok)", m[0], re.I)
        and not re.match(r"\s+(?:nahi|nahin|नहीं)", text[m.end():], re.I)
        for text in texts for m in SAFETY.finditer(text)
    )
    angry_language = has(ANGER)
    reported = ticket["escalation"]["reason"]
    if has(LEGAL) or reported == "legal_threat":
        reason = "legal_threat"
    elif safety or reported == "safety_risk":
        reason = "safety_risk"
    elif angry_language or ticket["mood"] == "angry":
        reason = "angry"
    else:
        reason = "none"
    ticket["escalation"] = {"escalate": reason != "none", "reason": reason}
    if reason != "none":
        ticket["urgency"] = "high"
    if angry_language:
        ticket["mood"] = "angry"
