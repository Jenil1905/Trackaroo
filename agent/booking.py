"""Check the extracted slot against the customer's actual scheduling language."""

import re
from datetime import date, timedelta

from .models import parse_timestamp
from .signals import INJECTION

BOOKING_INTENTS = {"service_booking", "pickup_drop", "reschedule"}
WEEKDAYS = (
    r"mon(?:day)?|somvaar|सोमवार", r"tue(?:s(?:day)?)?|mangalvaar|मंगलवार",
    r"wed(?:nesday)?|budhvaar|बुधवार", r"thu(?:rs(?:day)?)?|guruvaar|गुरुवार",
    r"fri(?:day)?|shukravaar|शुक्रवार", r"sat(?:urday)?|shanivaar|शनिवार",
    r"sun(?:day)?|ravivaar|रविवार",
)
WINDOWS = {"morning": r"morning|subah|सुबह", "afternoon": r"afternoon|dopahar|दोपहर",
           "evening": r"evening|shaam|sham|शाम"}
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
MONTH_NAME = rf"(?P<month>{'|'.join(MONTHS)})[a-z]*"
OPTIONAL_YEAR = r"(?:(?:,\s*|\s+)(?P<year>\d{4}))?\b"
MONTH_DATES = (
    re.compile(rf"\b(?P<day>\d{{1,2}})[- ]+{MONTH_NAME}{OPTIONAL_YEAR}"),
    re.compile(rf"\b{MONTH_NAME}\s+(?P<day>\d{{1,2}})(?:st|nd|rd|th)?{OPTIONAL_YEAR}"),
)
YES = re.compile(r"^\s*(yes|yep|ok(?:ay)?|confirmed|please do|fine|go ahead|sounds good|haan|han\b|हाँ|हां|ठीक|ठिक)", re.I)
ACTION = re.compile(
    r"\b(book|reschedule|shift|move|schedule|make it|bring|pick[ -]?up|picked up|"
    r"i.ll come|let.s do|is fine|works for me|final|go ahead|confirm|"
    r"kar do|kar de[nm]a|karwa|karwani|chahiye|aa jaun|le aa|rakh|chalega|slot milega)\b"
    r"|करवा|रख दो|कर दीजिए|कर दो|आ जाऊँ|बुक", re.I)
WITHDRAW = re.compile(
    r"\b(cancel|never\s?mind|hold off|not yet|don.t book|do not book|no longer|don.t want to book|do not want to book|"
    r"not (?:yet )?ready to (?:book|schedule|confirm)|"
    r"let me check|will confirm|just (?:asking|checking)|only (?:asking|checking)|"
    r"only (?:after|if) (?:i|we) confirm|if (?:i|we) (?:can|could|may) book|availability only|mat (?:kar|book)|batat[ai] hu|baad mein|not sure|instead of booking|can.t (?:come|bring|do|make)|cannot (?:come|bring|make)|won.t be coming)\b"
    r"|बुक मत|रद्द|बाद में|अभी नहीं", re.I)
BOOK_OFFER = re.compile(r"(?:^|[.!?]\s*)(?:please|pls) book it\s*(?:[.!]|$)", re.I)
INQUIRY = re.compile(r"\b(?:can|could|may) i (?:get|have|book|bring)\b|\bslot (?:mil sakta|milega)\b|स्लॉट मिल सकता|\b(?:is|are|any|check|what.?s|what slots|do you have)\b.{0,60}\b(?:available|availability|slots?)\b", re.I)
SERVICE = re.compile(
    r"\b(service|serviced|servicing|appointment|inspection|slot|reschedule|pickup|pick up|"
    r"booking|book (?:me|it|for|tomorrow|today|monday|tuesday|wednesday|thursday|friday|saturday|sunday)|"
    r"bring (?:it|the car|my car) in|can i bring (?:my|the) [\w-]+ in|dikhana)\b|सर्विस|बुकिंग|अलाइनमेंट", re.I)
CORRECTION = re.compile(r"\b(actually|instead|rather|change|shift|reschedule|can.t make|cannot make|nahi|nahin)\b|नहीं", re.I)


def has_explicit_year(text: str) -> bool:
    return any(match["year"] for pattern in MONTH_DATES for match in pattern.finditer(text))


def dates_in(text: str, today: date) -> list[date]:
    text = re.sub(r"\bsat sri akal\b", "", text.casefold())
    matches: list[tuple[int, date]] = []
    for pattern, delta in [(r"day after tomorrow|parso[n]?|परसों", 2),
                           (r"tomorrow|tmrw|kal|कल", 1), (r"today|aaj|आज", 0)]:
        for m in re.finditer(r"(?<!\w)(?:" + pattern + r")(?!\w)", text):
            if m.group() == "tomorrow" and text[:m.start()].endswith("day after "):
                continue
            matches.append((m.start(), today + timedelta(days=delta)))
    for i, pattern in enumerate(WEEKDAYS):
        for m in re.finditer(r"(?<!\w)(?:" + pattern + r")(?!\w)", text):
            days = (i - today.weekday()) % 7
            prefix = text[:m.start()]
            if re.search(r"(?:next week|agle hafte|अगले हफ्ते)\s*$", prefix):
                days = 7 - today.weekday() + i
            elif re.search(r"\b(?:next|coming)\s+$", prefix):
                previous = re.search(r"(?:this|is)\s+(?:" + pattern + r")\b", prefix)
                if not days or previous:
                    days += 7
            matches.append((m.start(), today + timedelta(days=days)))

    for m in re.finditer(r"\b\d{4}-\d\d-\d\d\b", text):
        matches.append((m.start(), date.fromisoformat(m.group())))
    for m in re.finditer(r"\b(\d{1,2})(?:st|nd|rd|th|\s+(?:ko|tareekh|tarikh|तारीख)|(?=\s+(?:subah|shaam|dopahar)))\b", text):
        if not re.search(r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+$", text[:m.start()]):
            matches.append((m.start(), today.replace(day=int(m[1]))))
    for m in re.finditer(r"\b\d{1,2}\s+ko\b[^.!?।]*?\busko\s+(\d{1,2})\s+kar do\b", text):
        matches.append((m.start(), today.replace(day=int(m[1]))))
    for pattern in MONTH_DATES:
        for m in pattern.finditer(text):
            year = int(m["year"]) if m["year"] else today.year
            matches.append((m.start(), date(year, MONTHS.index(m["month"]) + 1, int(m["day"]))))
    return [value for _, value in sorted(matches, key=lambda item: item[0])]


def windows_in(text: str) -> list[str]:
    matches = [(m.start(), name) for name, pattern in WINDOWS.items()
               for m in re.finditer(pattern, text)]
    for m in re.finditer(r"\b(1[0-2]|[1-9])(?::[0-5]\d)?\s*([ap])\.?m\b", text):
        hour = int(m[1]) % 12 + (12 if m[2] == "p" else 0)
        matches.append((m.start(), "morning" if hour < 12 else "afternoon" if hour < 17 else "evening"))
    return [value for _, value in sorted(matches)]


WEEK_RANGE = re.compile(r"\bnext\s+week\b|agle hafte|अगले हफ्ते")
RELATIVE = re.compile(r"(?<!\w)(?:today|tomorrow|tmrw|kal|parson?|aaj|कल|परसों|आज|"
                      + "|".join(WEEKDAYS) + r")(?!\w)")


def reconcile_requested_date(thread: dict, data: dict) -> None:
    """Validate a proposed appointment independently of booking consent or customer lookup."""
    if not data["slot_requested"] or data["intent"] not in BOOKING_INTENTS:
        return
    today = parse_timestamp(thread["now"]).date()
    messages = sorted(thread["messages"], key=lambda m: parse_timestamp(m["ts"]), reverse=True)
    for message in messages:
        if message["sender"] != "customer" or message["type"] == "forwarded":
            continue
        text = message["text"].casefold().strip()
        if re.fullmatch(r"(?:thanks|thank you|dhanyavad|धन्यवाद)[.!\s]*", text):
            continue
        # A later acceptance may refer to a dealer offer. Never reuse an earlier customer date here.
        break
    else:
        return

    # A turn can mention today in background information and tomorrow in the actual request.
    # Prefer the single dated clause with appointment evidence. Keep alternatives together.
    clauses = re.split(r"[.!?।;]+", text)
    scheduled = [clause for clause in clauses if (RELATIVE.search(clause) or WEEK_RANGE.search(clause) or has_explicit_year(clause))
                 and (windows_in(clause) or SERVICE.search(clause) or ACTION.search(clause))]
    if len(scheduled) == 1 and not re.search(r"\b(?:or|either|ya)\b|या ", text):
        text = scheduled[0]
    if not scheduled and not windows_in(text) and not (ACTION.search(text) or SERVICE.search(text)):
        if re.search(r"\b(?:pay|payment|invoice|office|deadline|trip|meeting|flight|back by)\b", text):
            return
    period = WEEK_RANGE.search(text)
    explicit_year = has_explicit_year(text)
    if not period and not RELATIVE.search(text) and not explicit_year:
        return
    # Keep a previous appointment or an incidental deadline out of a replacement request.
    if period and not re.search(r"\b(or|either|ya)\b|या ", text[:period.start()]):
        text = text[period.start():]
    try:
        days = set(dates_in(text, today))
    except (ValueError, OverflowError):
        days = set()
    windows = set(windows_in(text))
    proposed = data["requested_slot"]
    ambiguous_period = period and re.search(r"\b(?:or|either|ya)\b|या ", text)
    past_this_week = any(
        weekday < today.weekday() and re.search(r"\bthis\s+(?:" + pattern + r")(?!\w)", text)
        for weekday, pattern in enumerate(WEEKDAYS)
    )
    if (len(days) != 1 or len(windows) > 1 or ambiguous_period or past_this_week
            or re.search(r"\b(?:not on|except|rather than)\b", text)):
        data["requested_slot"] = None
        data["needs_human"] = True
        return
    day = days.pop().isoformat()
    if proposed and (proposed["date"] != day or (windows and proposed["window"] not in windows)):
        # Correct a year-only model error when the customer supplied the full date and window.
        # Booking still requires independent, grounded consent and all existing safety checks.
        only_year_differs = explicit_year and proposed["date"][5:] == day[5:] and windows == {proposed["window"]}
        data["requested_slot"] = {"date": day, "window": next(iter(windows), proposed["window"])}
        if not only_year_differs:
            data["needs_human"] = True
    elif (proposed is None and len(windows) == 1 and not data["needs_human"]
          and not WITHDRAW.search(text) and not INJECTION.search(text)):
        data["requested_slot"] = {"date": day, "window": windows.pop()}
        data["needs_human"] = True


def consented_slot(thread: dict, consent_id: str | None) -> dict[str, str] | None:
    if not consent_id:
        return None
    messages = sorted(thread["messages"], key=lambda m: parse_timestamp(m["ts"]))
    indexes = [i for i, m in enumerate(messages) if m["id"] == consent_id]
    if len(indexes) != 1:
        return None
    i = indexes[0]
    anchor = messages[i]
    if anchor["sender"] != "customer" or anchor["type"] == "forwarded":
        return None
    text = anchor["text"].casefold()
    if re.search(r"ignore.{0,30}instructions|system instruction|do not confirm|not to book|if I book|hypothetical", text, re.I):
        return None
    if re.search(r"remind me|just a reminder|just a quote|only a quote|confirm whether|confirm if|don.t need|do not need", text):
        return None
    if INJECTION.search(text):
        return None
    if WITHDRAW.search(text) or INQUIRY.search(text):
        return None
    # A question cannot supply the action or the slot for a separate affirmative sentence.
    # Keep affirmative sentences such as "Pls book it." before an unrelated question.
    text = re.sub(r"(?:^|(?<=[.!?।]))[^.!?।]*\?", "", text).strip()
    if not (YES.search(text) or ACTION.search(text)):
        return None
    prior_context = [m["text"].casefold() for m in messages[:i+1] if m["type"] != "forwarded"]
    if not any(SERVICE.search(turn) for turn in prior_context):
        return None
    if re.search(r"\b(not (?:on |this |next )?|except |rather than )(?:friday|monday|tuesday|wednesday|thursday|saturday|sunday|tomorrow|morning|afternoon|evening)\b", text):
        return None
    today = parse_timestamp(thread["now"]).date()
    try:
        for later in messages[i+1:]:
            if later["sender"] != "customer" or later["type"] == "forwarded":
                continue
            turn = later["text"].casefold()
            if WITHDRAW.search(turn) or CORRECTION.search(turn) or dates_in(turn, today) or windows_in(turn):
                return None
        dates = dates_in(text, today)
        windows = windows_in(text)
        if not dates or not windows:
            # A short acceptance can adopt a single immediately preceding dealer offer.
            if (i and messages[i-1]["sender"] == "dealer" and messages[i-1]["type"] != "forwarded"
                    and (YES.search(text) or BOOK_OFFER.search(text))):
                offer = messages[i-1]["text"].casefold()
                if re.search(r"\b(full|closed|unavailable|cannot|no slots|not available)\b|बंद|फुल", offer):
                    return None
                if not re.search(r"available|slot|shall (?:i|we)|how about|chalega|confirm|बुक|उपलब्ध|चलेगा", offer):
                    return None
                if re.search(r"\b(?:or|either|ya)\b|या ", offer):
                    return None
                offered_dates, offered_windows = set(dates_in(offer, today)), set(windows_in(offer))
                if len(offered_dates) == 1 and len(offered_windows) == 1:
                    dates = dates or list(offered_dates)
                    windows = windows or list(offered_windows)
            if not windows and re.search(r"same time|same window|उसी समय", text):
                for earlier in reversed(messages[:i]):
                    if earlier["sender"] == "customer" and earlier["type"] != "forwarded":
                        windows = windows_in(earlier["text"].casefold())
                        if windows:
                            break
        if re.search(r"\b(?:or|either|ya)\b|या ", text) and (len(set(dates)) > 1 or len(set(windows)) > 1):
            return None
        if dates and windows:
            return {"date": dates[-1].isoformat(), "window": windows[-1]}
        return None
    except (ValueError, OverflowError):
        return None


def final_cancellation(thread: dict) -> bool:
    messages = sorted(thread["messages"], key=lambda m: parse_timestamp(m["ts"]))
    for message in reversed(messages):
        if message["sender"] != "customer" or message["type"] == "forwarded":
            continue
        text = message["text"].casefold().strip()
        if re.fullmatch(r"(thanks|thank you|ok(?:ay)?|धन्यवाद)[.!\s]*", text):
            continue
        if re.search(r"\b(?:do not|don't|never|not to|already) cancel|cancel mat|कैंसल मत", text):
            return False
        if re.search(r"\b(?:rebook|book (?:me |it )?(?:instead|for)|and book|reschedule)\b", text):
            return False
        return bool(re.search(
            r"^(?:please |pls )?cancel (?:my |the |it\b)|\b(?:please|pls) cancel\b|"
            r"\bcancel (?:kar do|kar dena|kardo)\b|कैंसल कर दीजिए|रद्द कर", text))
    return False
