"""Optional Gmail read-only client. A separate encrypted store holds consent."""
import base64
import hashlib
import hmac
import http.client
import json
import re
import secrets
import threading
import time
from urllib.parse import urlencode,quote

from flask import jsonify, redirect, request, session

from . import amazon_mail, receipts
from .vault import Vault

LABEL='Wealth/Amazon'
SCOPE='https://www.googleapis.com/auth/gmail.readonly'
CALLBACK='/api/receipts/google'
INTERVAL=900


def google(path, *, params=None, token=None):
    host='gmail.googleapis.com' if token else 'oauth2.googleapis.com'
    conn=http.client.HTTPSConnection(host,timeout=12)
    try:
        if token:
            conn.request('GET','/gmail/v1/users/me/'+path+'?'+urlencode(params or {}),
                         headers={'Authorization':'Bearer '+token})
        else:
            conn.request('POST','/'+path,urlencode(params),{'Content-Type':'application/x-www-form-urlencoded'})
        reply=conn.getresponse()
        if reply.status!=200:
            raise ValueError('Google request failed.')
        return json.loads(reply.read(2_500_000)) if path!='revoke' else {}
    finally:
        conn.close()


def parse_labeled(raw,uid,options):
    def parse_for(recipient):
        return amazon_mail.parse(raw,trusted=options.get('sender',''),recipient=recipient,
                                 message=uid,many=True)
    group=parse_for(options.get('recipient',''))
    other=options.get('second_recipient')
    if other and group and not any(e['recipient_ok'] or e.get('summary_block') for e in group):
        alternate=parse_for(other)
        if alternate and all(e['recipient_ok'] or e.get('summary_block') for e in alternate):
            for e in alternate:
                e['second_recipient']=True
            return alternate
    return group


class Inbox:
    def __init__(self,vault,origin):
        self.vault=vault
        self.callback=origin+CALLBACK
        self.keys=Vault(vault.path.with_name('inbox.enc'),hmac.digest(vault.key,b'maal-inbox-v1','sha256'),
                        vault.minimum_free)
        self.lock=threading.Lock()
        self.pending={}
        self.wake=threading.Event()
        self.message=''

    def status(self,data):
        auth=self.keys.report_snapshot()
        return dict(connected=bool(auth.get('grant')),last=auth.get('last'),error=self.message,
                    callback=self.callback,label=LABEL,skipped=auth.get('skipped',0),
                    processing=self.lock.locked(),more=bool(auth.get('page') or auth.get('more')))

    def start(self):
        def worker():
            while True:
                self.wake.clear()
                self.tick()
                self.wake.wait(INTERVAL)
        threading.Thread(target=worker,daemon=True,name='receipt-reader').start()

    def tick(self):
        if not self.lock.acquire(blocking=False):
            return
        try:
            auth=self.keys.report_snapshot()
            grant=auth.get('grant')
            if not grant:
                return
            token=google('token',params=dict(grant,grant_type='refresh_token'))['access_token']
            labels=google('labels',token=token).get('labels',[])
            label=next((x['id'] for x in labels if x['name']==LABEL),None)
            if not label:
                self.message='Create the Wealth/Amazon label in the connected Gmail account, then sync.'
                return
            data=self.vault.report_snapshot()
            options=data.get('_receipts',{}).get('settings',{})
            seen=data.get('_receipts',{}).get('seen',{})
            pending=set(data.get('_receipts',{}).get('recheck',[]))
            batch={}
            page=auth.get('page')
            # Always check the newest page, then resume a bounded history scan.
            for index in range(5):
                params=dict(labelIds=label,maxResults=50)
                if index and page:
                    params['pageToken']=page
                response=google('messages',token=token,params=params)
                for row in response.get('messages',[]):
                    uid=row['id']
                    if (uid in seen and uid not in pending) or uid in batch or not re.fullmatch('[a-zA-Z0-9_-]{1,80}',uid):
                        continue
                    if len(batch)>=40:
                        break
                    msg=google('messages/'+quote(uid),token=token,params=dict(format='raw'))
                    if label not in msg.get('labelIds',[]):
                        continue
                    try:
                        raw=base64.urlsafe_b64decode(msg['raw']+'===')
                        batch[uid]=parse_labeled(raw,uid,options)
                    except (ValueError,KeyError,TypeError,RecursionError):
                        batch[uid]=None
                if len(batch)>=40:
                    break
                if index or not page:
                    page=response.get('nextPageToken')
                if not page:
                    break
            def save(d):
                store=d.setdefault('_receipts',{})
                if options!=store.get('settings',{}):
                    raise ValueError('Receipt settings changed.')
                store.setdefault('seen',{}).update({uid:bool(e) for uid,e in batch.items()})
                if pending:
                    receipts.refresh_messages(d,batch)
                    # Never revisit an email that is no longer in the label.
                    store['recheck']=sorted(pending-batch.keys()) if page or len(batch)>=40 else []
                else:
                    receipts.ingest(d,[e for group in batch.values() for e in (group or [])],
                                    allow_auto=not page and len(batch)<40)
            current=self.vault.report_snapshot()
            if batch or pending:
                self.vault.mutate(current['revision'],save)
            elif not page and (options.get('auto') or current.get('_receipts',{}).get('approved')):
                store=current['_receipts']
                trial=dict(current,_receipts={**store,'links':dict(store.get('links',{})),
                                             'approved':dict(store.get('approved',{}))})
                if receipts.automatic(trial):
                    self.vault.mutate(current['revision'],receipts.automatic)
            seen_now=self.vault.report_snapshot().get('_receipts',{}).get('seen',{})
            self.keys.mutate(auth['revision'],lambda k:k.update(last=int(time.time()),page=page,
                             more=len(batch)>=40,skipped=sum(not ok for ok in seen_now.values())))
            self.message=''
        except Exception:
            self.message='Sync incomplete. Check Gmail access and try again. Existing bank records are safe.'
        finally:
            self.lock.release()

    def begin(self,v):
        previous=self.keys.report_snapshot().get('grant')
        if previous and not v.get('replace'):
            raise ValueError('Choose Replace client to reconnect the same mailbox.')
        client=str(v.get('client','')).strip()
        secret=str(v.get('secret','')).strip()
        if not re.fullmatch(r'[\w-]{5,180}\.apps\.googleusercontent\.com',client) or not 8<=len(secret)<=300:
            raise ValueError('Enter a Google web client ID and secret.')
        state=secrets.token_urlsafe()
        verifier=secrets.token_urlsafe(48)
        challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
        if previous and previous['client_id']==client:
            raise ValueError('Enter the new OAuth client ID.')
        self.pending={state:(time.monotonic()+600,client,secret,verifier,previous)}
        session['receipt_state']=state
        return 'https://accounts.google.com/o/oauth2/v2/auth?'+urlencode(dict(client_id=client,
            redirect_uri=self.callback,response_type='code',scope=SCOPE,access_type='offline',
            prompt='consent select_account',state=state,code_challenge=challenge,code_challenge_method='S256'))

    def finish(self):
        state=session.pop('receipt_state',None)
        if not state or request.args.get('state')!=state:
            raise ValueError('Start again in Maal.')
        pending=self.pending.pop(state,None)
        if not pending or pending[0]<time.monotonic() or not request.args.get('code'):
            raise ValueError('Consent expired or cancelled. Return to Maal.')
        _,client,secret,verifier,previous=pending
        with self.lock:
            if previous!=self.keys.report_snapshot().get('grant'):
                raise ValueError('Mailbox connection changed. Start again.')
            try:
                result=google('token',params=dict(client_id=client,client_secret=secret,
                    code=request.args['code'],redirect_uri=self.callback,code_verifier=verifier,
                    grant_type='authorization_code'))
                if set(result.get('scope','').split())!={SCOPE}:
                    raise ValueError()
                grant=dict(client_id=client,client_secret=secret,refresh_token=result['refresh_token'])
                if previous:
                    old=google('token',params=dict(previous,grant_type='refresh_token'))
                    source=google('profile',token=old['access_token'])['emailAddress']
                    refreshed=google('token',params=dict(grant,grant_type='refresh_token'))
                    new_token=refreshed['access_token']
                    target=google('profile',token=new_token)['emailAddress']
                    if not source or source.casefold()!=target.casefold() or result.get('refresh_token_expires_in'):
                        raise ValueError()
                    labels=google('labels',token=new_token).get('labels',[])
                    if not any(label['name']==LABEL for label in labels):
                        raise ValueError()
            except Exception:
                if previous:
                    raise ValueError('Existing connection kept. Check the mailbox, label and Gmail API for the new client.') from None
                raise ValueError('Could not connect Gmail. Check the client, redirect URL and consent.') from None
            self.keys.mutate(self.keys.read()['revision'],lambda d:d.update(grant=grant,last=None,page=None,more=False,skipped=0))
            # Revocation can cover all clients of one Google project.
            if previous and previous['client_id'].split('-')[0]!=client.split('-')[0]:
                try:
                    google('revoke',params={'token':previous['refresh_token']})
                except Exception:
                    self.message='Remove the old client grant from your Google account.'
        self.wake.set()

    def disconnect(self):
        with self.lock:
            self.pending={}
            auth=self.keys.read()
            self.keys.mutate(auth['revision'],lambda d:d.update(grant=None,page=None,last=None,more=False,skipped=0))
            self.message=''
            if auth.get('grant'):
                try:
                    google('revoke',params={'token':auth['grant']['refresh_token']})
                except Exception:
                    self.message='Disconnected locally. Remove the grant in your Google account too.'


def register(app,vault,mutate,body,demo,origin):
    inbox=Inbox(vault,origin)
    app.extensions['receipts']=inbox

    @app.post('/api/receipts/gmail')
    def gmail_settings():
        if demo:
            raise ValueError('Gmail is disabled in demo mode.')
        v=body()
        if v.get('action')=='connect':
            return jsonify(url=inbox.begin(v))
        if v.get('action')=='disconnect':
            inbox.disconnect()
        elif v.get('action')=='sync':
            inbox.tick()
        elif v.get('action') in ('retry','recheck'):
            def retry(d):
                r=d.setdefault('_receipts',{})
                r['recheck']=[uid for uid,ok in r.get('seen',{}).items()
                              if not ok or v['action']=='recheck']
            with inbox.lock:
                result=mutate(retry)
                inbox.keys.mutate(inbox.keys.read()['revision'],lambda k:k.update(page=None,more=True))
                return result
        else:
            raise ValueError('Choose a Gmail action.')
        return jsonify(inbox.status(vault.report_snapshot()))

    @app.get(CALLBACK)
    def google_return():
        if demo:
            raise ValueError('Gmail unavailable.')
        inbox.finish()
        return redirect('/#receipts',303)

    if not demo and not app.testing:
        inbox.start()
    return inbox
