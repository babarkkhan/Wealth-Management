"""Routes sharing the application's authentication, CSRF and revision safeguards."""
from flask import jsonify, request
from . import model as m, ownership, transfers, duplicates, zakat, planning, history, coverage, monthly


def state(data):
    from . import emergency
    visible = ownership.visible(data)
    # Home follows the current vault snapshot, independently of the chart's date range.
    fund = emergency.report(data) if data.get('emergency_fund', {}).get('essentials') else None
    return dict(zakat=zakat.view(data), transfers=transfers.candidates(visible), duplicates=duplicates.candidates(visible),
                emergency={k: fund[k] for k in ('after_cards', 'partial')} if fund else None,
                unassigned=sum(ownership.owner(a)=='unassigned' for a in visible['accounts']))


def register(app, vault, mutate, body):
    @app.post('/api/history/review')
    def review_entry():
        from . import history_review
        values = body()
        return mutate(lambda d:history_review.review(d, values))

    @app.post('/api/import/<batch_id>/repair/preview')
    def statement_repair_preview(batch_id):
        from . import statement_repair
        return jsonify(statement_repair.preview(vault.read(), batch_id, body()))

    @app.post('/api/import/<batch_id>/repair/restore')
    def statement_repair_restore(batch_id):
        from . import statement_repair
        values = body()
        return mutate(lambda d: statement_repair.restore(d, batch_id, values))

    @app.get('/api/planning/year')
    def budget_year():
        from . import budget, emergency
        data = vault.report_snapshot()
        scope = m.choice(request.args.get('scope', 'household'), ownership.SCOPES)
        result = budget.annual(data, request.args.get('month', m.today()[:7]), scope)
        if scope == 'household':
            from . import flex, plan_lines
            result['layout'] = plan_lines.layout(data, result['year'])
            result['simple'] = flex.report(data, result['year'], m.today())
            if not result['simple']:
                result['group_history'] = flex.activity(data, result['year'], m.today())
            result['emergency'] = emergency.report(data)
        return jsonify(result)

    @app.post('/api/planning/detail')
    def budget_detail():
        from . import plan_lines
        values=body()
        return mutate(lambda d:plan_lines.assign_detail(d,values))

    @app.post('/api/planning/simple')
    def simple_budget():
        from . import flex
        values=body()
        return mutate(lambda d:flex.save(d,values))

    @app.post('/api/planning/emergency/preview')
    def emergency_preview():
        from . import emergency
        return jsonify(emergency.report(vault.report_snapshot(), preview=body()))

    @app.post('/api/planning/emergency')
    def emergency_save():
        from . import emergency
        values = body()
        return mutate(lambda d: emergency.save(d, values))

    @app.post('/api/planning/limits')
    def household_limits():
        from . import budget
        values = body()
        return mutate(lambda d: budget.set_limits(d, values))

    @app.get('/api/planning/monthly')
    def monthly_budget():
        return jsonify(monthly.report(ownership.visible(vault.report_snapshot()),request.args.get('month',m.today()[:7]),
                       m.choice(request.args.get('scope','household'),ownership.SCOPES)))

    @app.post('/api/planning/<record_id>/pay')
    def planning_pay(record_id):
        v=body();return mutate(lambda d:planning.adjust_pay(d,record_id,v))

    @app.post('/api/planning/<record_id>/month')
    def monthly_adjustment(record_id):
        v=body();return mutate(lambda d:planning.adjust_month(d,record_id,v))

    @app.get('/api/coverage')
    def coverage_report():
        try: year=int(request.args.get('year',m.today()[:4]))
        except (ValueError,TypeError):raise ValueError('Choose a valid year.')
        scope=m.choice(request.args.get('scope','household'),ownership.SCOPES)
        return jsonify(coverage.report(ownership.visible(vault.report_snapshot()),year,scope))

    @app.post('/api/coverage/<account_id>/range')
    def coverage_range(account_id):
        v=body();return mutate(lambda d:coverage.profile(d,account_id,v))

    @app.post('/api/coverage/<account_id>/confirm')
    def coverage_confirm(account_id):
        v=body();return mutate(lambda d:coverage.confirm(d,account_id,v))

    @app.post('/api/history/preview')
    def history_preview():
        v=body()
        return jsonify(history.preview(vault.read(),v.get('bundle')))

    @app.post('/api/history/import')
    def history_import():
        v=body()
        def change(d):
            check=history.preview(d,v.get('bundle'))
            if v.get('confirmed_digest')!=check['digest']:
                raise ValueError('Preview and confirm this exact history bundle first.')
            return history.apply(d,v['bundle'])
        return mutate(change)

    @app.post('/api/accounts/<account_id>/delete')
    def delete_setup_account(account_id):
        if body().get('confirm') is not True:
            raise ValueError('Confirm removal of this archived setup account.')

        def references(value):
            if isinstance(value,dict):
                return account_id in value or any(references(v) for v in value.values())
            if isinstance(value,list):
                return any(references(v) for v in value)
            return value==account_id

        def change(data):
            account=next((a for a in data['accounts'] if a['id']==account_id),None)
            if not account or account.get('archived') is not True:
                raise ValueError('Only archived setup accounts can be deleted.')
            # Disconnected phone mappings may survive archiving. Check all other
            # references, including feed mappings, rule archives and undo records.
            phone=data.get('_sms',{})
            links=phone.get('mapping',{})
            kept={k:v for k,v in links.items() if v!=account_id or phone.get('enabled')}
            others=[a for a in data['accounts'] if a is not account]
            check={**data,'accounts':others,'_sms':{**phone,'mapping':kept}}
            if any(references(v) for k,v in check.items() if k!='audit'):
                raise ValueError('This account still has linked records. Restore it to review them.')
            if links!=kept:
                phone['mapping']=kept
            data['accounts']=others
            m.audit(data,'setup_account_deleted',account_id)
        return mutate(change)

    @app.patch('/api/accounts/<account_id>/ownership')
    def account_owner(account_id):
        values=body()
        return mutate(lambda d:ownership.assign(d,account_id,values))

    @app.post('/api/transfers/settings')
    def transfer_settings():
        values=body(); enabled=values.get('automatic_transfers')
        if type(enabled) is not bool:
            raise ValueError('Choose whether automatic transfer pairing is enabled.')
        def change(d):
            d.setdefault('matching',{})['automatic_transfers']=enabled
            m.audit(d,'transfer_automation_changed',str(enabled))
        return mutate(change)

    @app.post('/api/transfers/pair')
    def pair():
        v=body()
        return mutate(lambda d:transfers.pair(d,v.get('ids'),fx_confirmed=v.get('fx_confirmed') is True))

    @app.post('/api/transfers/<pair_id>/unpair')
    def unpair(pair_id):
        body()
        return mutate(lambda d:transfers.unlink(d,pair_id))

    @app.post('/api/transfers/reject')
    def reject_transfer():
        v=body()
        def change(d):
            ids=v.get('ids')
            if not isinstance(ids,list) or len(ids)!=2 or not all(isinstance(i,str) for i in ids) or len(set(ids))!=2 or any(not any(t['id']==i for t in d['transactions']) for i in ids):
                raise ValueError('Choose two existing entries.')
            d.setdefault('transfer_pairs',[]).append(dict(id=m.uid(),ids=ids,status='rejected'))
            m.audit(d,'transfer_suggestion_rejected',','.join(ids))
        return mutate(change)

    @app.post('/api/duplicates/merge')
    def merge():
        v=body()
        return mutate(lambda d:duplicates.merge(d,v.get('keep_id'),v.get('remove_id')))

    @app.post('/api/duplicates/distinct')
    def distinct():
        v=body()
        def change(d):
            ids=v.get('ids')
            if not isinstance(ids,list) or len(ids)!=2 or not all(isinstance(i,str) for i in ids) or len(set(ids))!=2 or any(not any(t['id']==i for t in d['transactions']) for i in ids):
                raise ValueError('Choose two existing transactions.')
            d.setdefault('distinct_transactions',[]).append(sorted(ids))
            m.audit(d,'transactions_confirmed_distinct',','.join(ids))
        return mutate(change)

    @app.post('/api/duplicates/<archive_id>/undo')
    def undo_merge(archive_id):
        body()
        return mutate(lambda d:duplicates.undo_merge(d,archive_id))

    @app.post('/api/zakat/items')
    def item_add():
        v=body()
        return mutate(lambda d:zakat.save_item(d,v))

    @app.patch('/api/zakat/items/<item_id>')
    def item_edit(item_id):
        v=body()
        return mutate(lambda d:zakat.save_item(d,v,item_id))

    @app.post('/api/zakat/items/<item_id>/archive')
    def item_archive(item_id):
        body()
        def change(d):
            item=next((i for i in d.get('zakat_items',[]) if i['id']==item_id),None)
            if not item: raise ValueError('Item not found.')
            item['archived']=True; m.audit(d,'zakat_item_archived',item_id)
        return mutate(change)

    @app.post('/api/zakat/assessments')
    def assessment_add():
        v=body()
        return mutate(lambda d:zakat.save_assessment(d,v))

    @app.patch('/api/zakat/assessments/<assessment_id>')
    def assessment_edit(assessment_id):
        v=body()
        return mutate(lambda d:zakat.save_assessment(d,v,assessment_id))

    @app.post('/api/zakat/assessments/<assessment_id>/finalize')
    def assessment_finalize(assessment_id):
        body()
        return mutate(lambda d:zakat.finalize(d,assessment_id))

    @app.post('/api/zakat/payments')
    def payment_add():
        v=body()
        return mutate(lambda d:zakat.add_payment(d,v))

    @app.post('/api/zakat/assessments/<assessment_id>/settlement')
    def settlement(assessment_id):
        v=body()
        return mutate(lambda d:zakat.set_settlement(d,assessment_id,v))

    @app.post('/api/zakat/payments/<payment_id>/void')
    def payment_void(payment_id):
        body()
        def change(d):
            p=next((p for p in d.get('zakat_payments',[]) if p['id']==payment_id),None)
            if not p: raise ValueError('Payment not found.')
            p['void']=True; m.audit(d,'zakat_payment_voided',payment_id)
        return mutate(change)

    @app.post('/api/planning')
    def planning_add():
        v=body()
        return mutate(lambda d:planning.save(d,v))

    @app.patch('/api/planning/<record_id>')
    def planning_edit(record_id):
        v=body()
        return mutate(lambda d:planning.save(d,v,record_id))

    @app.post('/api/planning/<record_id>/delete')
    def planning_delete(record_id):
        body()
        def change(d):
            d['planning_records']=[r for r in d.get('planning_records',[]) if r['id']!=record_id]
            m.audit(d,'planning_record_removed',record_id)
        return mutate(change)
