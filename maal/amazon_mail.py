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
COST = re.compile(r'(?:(USD|SAR|\$)\s*)?(\d{1,6}(?:,\d{3})*\.\d{2})\s*(USD|SAR)?', re.I)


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


def parse(raw, *, trusted=None, message=None, recipient=''):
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
    return extract(content,sender,subject,stamp,message,recipient)


def extract(content,sender='',subject='',stamp='',message=None,recipient=''):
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
        currency=unit
        return int(Decimal(hit[2].replace(',',''))*100)
    total=amount(match[1]) if match else None
    items=[]
    # Anchor each item to Quantity and price. Never infer prices from the subject.
    section=body.split(order,1)[-1]
    section=re.split(r'(?i)track package|view or edit order|view your order',section,maxsplit=1)[-1]
    start=0
    for row in re.finditer(r'(?i)\b(?:quantity|qty)\s*:?\s*(\d{1,3})\s*('+COST.pattern+r')',section):
        name=section[start:row.start()].strip(' \n-*•')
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
    card=re.search(r'(?i)\b(?:visa|mastercard|amex|card)\s+(?:ending (?:in )?|\*+)(\d{4})\b',body)
    event=dict(kind=kind,order=order,date=when.isoformat(),currency=currency,total=total,items=items,
               recipient_ok=owner,last4=card[1] if card else '',message=message,
               hold=special or len(totals)>1 or len(items)!=len(re.findall(r'(?i)\b(?:quantity|qty)\s*:?\s*\d+',section)))
    identity=(order,kind,when.isoformat(),total,currency,[(i['title'].casefold(),i['qty'],i['unit']) for i in items])
    event['id']=sha256(repr(identity).encode()).hexdigest()[:24]
    return event
