"""Read receipt facts only. No network access, HTML rendering or link following."""
from datetime import date
from decimal import Decimal
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr, parsedate_to_datetime
from hashlib import sha256
from html.parser import HTMLParser
import re

ORDER = re.compile(r'\b\d{3}-\d{7}-\d{7}\b')
SENDER = re.compile(r'(auto-confirm|shipment-tracking|ship-confirm|order-update|returns|refunds)@amazon\.(com|sa)', re.I)
DENY = re.compile(r'one.time password|security (?:alert|code)|verification code|sign.in|password reset|delivery passcode', re.I)
COST = re.compile(r'(?:(USD|SAR|\$)\s*)?(\d{1,6}(?:,\d{3}){0,2}(?:\.\d{1,18})?)\s*(USD|SAR)?(?![\d.,]|\w)', re.I)
ORDER_BLOCK = re.compile(r'(?im)^[ \t]*Order[ \t]*#\s*('+ORDER.pattern+r')[ \t]*$')


class Plain(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script','style','head'):
            self.skip += 1
        if tag in ('br','div','tr','td','li','p','h1','h2'):
            self.parts.append('\n')

    def handle_endtag(self, tag):
        if tag in ('script','style','head'):
            self.skip = max(0,self.skip-1)
        if tag in ('div','tr','td','li','p'):
            self.parts.append('\n')

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def subject_kind(subject):
    if DENY.search(subject):
        return None
    for key,pattern in [('cancel',r'cancelled|canceled|cancellation'),
                        ('refund',r'refund(?:ed)?\b'),
                        ('shipment',r'\bshipped\b|has shipped'),
                        ('order',r'\bordered\b|order confirmation|your amazon[.a-z]* order\b')]:
        if re.search(pattern,subject,re.I):
            return key


def parse(raw, *, trusted=None, message=None, recipient='', many=False):
    if not 0 < len(raw) <= 1_500_000:
        raise ValueError('Use one email under 1.5 MB.')
    mail=BytesParser(policy=policy.default).parsebytes(raw)
    sender=parseaddr(str(mail.get('From','')))[1].casefold()
    subject=str(mail.get('Subject',''))
    stamp=str(mail.get('Date',''))
    if trusted is not None:
        if not (SENDER.fullmatch(sender) or (trusted and sender==trusted)):
            return None
        if not subject_kind(subject):
            return None
    part=mail.get_body(preferencelist=('html','plain'))
    if not part:
        return None
    content=part.get_content()
    if part.get_content_type()=='text/html':
        html=Plain()
        html.feed(content)
        content=''.join(html.parts)
    return extract(content,sender,subject,stamp,message,recipient,many=many)


def extract(content,sender='',subject='',stamp='',message=None,recipient='',*,many=False):
    content=re.sub(r'[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]','',content)
    content=re.sub(r'https?://\S+',' ',content)
    lines=[' '.join(x.lstrip('> ').split()) for x in content.splitlines() if x.strip('> \t\r')]
    text='\n'.join(lines)
    if DENY.search(text[:1200]) or DENY.search(subject):
        return None
    # Inline forwards use the original send time, never the arrival date.
    inner=re.search(r'(?im)^From:\s*[^\n]{0,100}?<?([\w.+-]+@amazon\.(?:com|sa))>?\s*$',text[:1800])
    if inner:
        sender=inner[1]
        def header(name):
            found=re.search('(?im)^'+name+r':\s*([^\n]+)',text[inner.end():][:1000])
            return found[1] if found else ''
        stamp=header('Date')
        subject=header('Subject') or subject
    if not SENDER.fullmatch(sender):
        return None
    kind=subject_kind(subject)
    ids=set(ORDER.findall(text+' '+subject))
    if many and kind=='order' and 1<len(ids)<=12:
        # Split only independent order blocks with their own explicit totals.
        # Never assign the whole message's subject or recipient to a single block.
        blocks=list(ORDER_BLOCK.finditer(text))
        if len(blocks)!=len(ids) or {b[1] for b in blocks}!=ids:
            return None
        events=[]
        # A combined confirmation is only supporting evidence. Every order
        # needs its own independently verified shipment before automation.
        clean=not re.search(r'(?i)gift card|promotional credit|payment method|split payment|card ending',text)
        repeated_owner=bool(recipient and sum(x.casefold()==recipient.casefold() for x in lines)==len(blocks))
        for i,b in enumerate(blocks):
            end=blocks[i+1].start() if i+1<len(blocks) else len(text)
            segment=text[b.start():end]
            if len(re.findall(r'(?i)\b(?:grand|order) total\b',segment))!=1 or re.search(r'(?im)^From:',segment):
                return None
            event=extract(segment,sender,'Ordered',stamp,message)
            if not event or event['order']!=b[1] or not event['total'] or event['hold']:
                return None
            event['hold']=True
            if message and clean and repeated_owner and not event.get('last4') and not event['items']:
                event['summary_block']=True
            events.append(event)
        return events
    if not kind or len(ids)!=1:
        return None
    try:
        when=parsedate_to_datetime(stamp).date()
    except (ValueError,TypeError,OverflowError,IndexError):
        return None
    if when<date(2000,1,1):
        return None
    order=ids.pop()
    body=text.split('Buy Again',1)[-1].split('©')[0].split('View related transactions')[0]
    body=re.sub(r'\s+',' ',body)
    totals=list(re.finditer(r'(?i)\b(?:grand total|order total|shipment total|total refund|refund (?:total|amount)|total)\s*:?\s*('+COST.pattern+r')',body))
    match=totals[-1] if totals else None
    currency=None
    def amount(s):
        nonlocal currency
        hit=COST.fullmatch(s.strip())
        if not hit or not (hit[1] or hit[3]):
            return None
        unit=(hit[1] or hit[3]).upper().replace('$','USD')
        if (hit[3] and hit[3].upper()!=unit) or (currency and unit!=currency):
            raise ValueError('Mixed receipt currencies.')
        # Some exports serialize cents as floating-point values. Accept only
        # amounts indistinguishable from whole cents, never arbitrary fractions.
        cents=Decimal(hit[2].replace(',',''))*100
        rounded=cents.to_integral_value()
        if abs(cents-rounded)>Decimal('0.000001') or not 0<rounded<100_000_000:
            return None
        currency=unit
        return int(rounded)
    total=amount(match[1]) if match else None
    items=[]
    # Anchor each item to Quantity and price. Never infer prices from the subject.
    section=body.split(order,1)[-1]
    section=re.split(r'(?i)track package|view or edit order|view your order',section,maxsplit=1)[-1]
    start=0
    for row in re.finditer(r'(?i)\b(?:quantity|qty)\s*:?\s*(\d{1,3})\s+('+COST.pattern+r')',section):
        name=section[start:row.start()].strip(' \n-*•')
        if ORDER.search(name):
            # A second delivery group may repeat the same order header.
            name=re.split(r'(?i)track package|view or edit order|view your order',name)[-1].strip(' \n-*•')
        name=re.sub(r'\s+',' ',name)
        start=row.end()
        unit=amount(row[2])
        if not unit or not int(row[1]) or not 1<=len(name)<=450 or '@' in name or ORDER.search(name):
            items=[]
            break
        items.append(dict(title=name,qty=int(row[1]),unit=unit))
    if len(items)>60 or text.lower().count('quantity:')>len(items):
        items=[]
    if kind=='refund' and not total:
        ref=re.search(r'(?i)refund (?:of |for )?('+COST.pattern+r')',body)
        if ref:
            total=amount(ref[1])
    if kind in ('refund','cancel') and not items:
        name=re.search('[“"]([^”"]{2,180})[”"]',subject)
        if name:
            items=[dict(title=name[1],qty=1,unit=None)]
    if not total and kind!='cancel' and not items:
        return None
    mark=' '.join(recipient.casefold().split())
    owner=bool(mark and any(line.casefold()==mark for line in lines))
    special=bool(re.search(r'(?i)gift card|promotional credit|payment method|split payment',body))
    repeated=body.count(order)>1
    card=re.search(r'(?i)\b(?:visa|mastercard|amex|card)\s+(?:ending (?:in )?|\*+)(\d{4})\b',body)
    event=dict(kind=kind,order=order,date=when.isoformat(),currency=currency,total=total,items=items,
               recipient_ok=owner,last4=card[1] if card else '',message=message,
               hold=special or len(totals)>1 or len(items)!=len(re.findall(r'(?i)\b(?:quantity|qty)\s*:?\s*\d+',section)))
    if repeated:
        if (kind=='order' and message and owner and not event['hold'] and not card and items
                and body.count(order)==sum(x.casefold()==mark for x in lines)==len(items)):
            event['repeated_heading']=True
        event['hold']=True
    if not items and kind in ('order','shipment'):
        # Category-only notifications can supply a review hint, never a price.
        hint=re.fullmatch(r'(?:ordered|shipped)\s*:?\s*\d{1,3}\s+(?:items?:\s*(.{2,100})|(.{2,80})\s+items?)',subject.strip(),re.I)
        if hint:
            title=(hint[1] or hint[2]).strip()
            if re.fullmatch(r"[\w &',./()+-]+",title) and not re.search(r'\d{5}|https?:|amazon\.com',title,re.I):
                event['hint']=title
    identity=(order,kind,when.isoformat(),total,currency,[(i['title'].casefold(),i['qty'],i['unit']) for i in items])
    event['id']=sha256(repr(identity).encode()).hexdigest()[:24]
    return [event] if many else event
