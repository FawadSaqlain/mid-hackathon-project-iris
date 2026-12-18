from collections import defaultdict
from datetime import timedelta
from .config import *

def _finding(rule_id,title,severity,events,explanation,account=None,ip=None):
    return {'rule_id':rule_id,'title':title,'severity':severity,'events':events,'explanation':explanation,'account_key':account,'source_ip':ip,'first_seen':events[0].timestamp,'last_seen':events[-1].timestamp}

def run_detection(events):
    events=sorted(events,key=lambda e:(e.timestamp,e.log_file.uploaded_at,e.record_number))
    findings=[]; notes=[]
    logins=[e for e in events if e.action=='login']
    failed=[e for e in logins if e.status=='failure']
    successful=[e for e in logins if e.status=='success']
    # R01: a complete burst must fit within one 5-minute window (first-to-last).
    groups=defaultdict(list)
    for e in failed:
        if e.source_ip: groups[(e.account_key,e.source_ip)].append(e)
    for (account,ip),items in groups.items():
        i=0
        while i < len(items):
            window=[x for x in items[i:] if (x.timestamp-items[i].timestamp).total_seconds() <= R01_WINDOW_SECONDS]
            if len(window)>=MAX_FAILED_LOGIN:
                findings.append(_finding('R01','Brute-force login','Medium',window,f'{len(window)} failed login attempts for {account} from {ip} within 5 minutes.',account,ip))
                i += len(window)
            else:
                i += 1
    # R02: failed attempts since prior success, keep 10 minutes, then clear at success.
    by_account=defaultdict(list)
    for e in logins: by_account[e.account_key].append(e)
    for account,items in by_account.items():
        tracked=[]
        for e in items:
            if e.status=='failure': tracked.append(e)
            else:
                cutoff=e.timestamp-timedelta(seconds=R02_LOOKBACK_SECONDS)
                tracked=[x for x in tracked if x.timestamp>=cutoff]
                if len(tracked)>=MAX_FAILED_LOGIN:
                    contributors=tracked+[e]
                    findings.append(_finding('R02','Successful login after repeated failures','High',contributors,f'Successful login for {account} followed {len(tracked)} failed attempts in the previous 10 minutes. Success source IP: {e.source_ip}.',account,e.source_ip))
                tracked=[]
    # R03: one source IP targets at least five distinct accounts in a 10-minute window.
    by_ip=defaultdict(list)
    for e in failed:
        if e.source_ip: by_ip[e.source_ip].append(e)
    for ip,items in by_ip.items():
        i=0
        while i < len(items):
            window=[x for x in items[i:] if (x.timestamp-items[i].timestamp).total_seconds() <= R03_WINDOW_SECONDS]
            if len({x.account_key for x in window})>=R03_DISTINCT_ACCOUNTS:
                findings.append(_finding('R03','Password spraying','High',window,f'{len({x.account_key for x in window})} distinct accounts received failed login attempts from {ip} within 10 minutes.',None,ip))
                i += len(window)
            else:
                i += 1
    # R04: earlier successful login baseline, minimum 3; new IP or known device set mismatch.
    successes_by_account=defaultdict(list)
    skipped=0
    for e in successful:
        history=successes_by_account[e.account_key]
        if len(history)<R04_MIN_PRIOR_SUCCESSES:
            skipped+=1
        else:
            ips={x.source_ip for x in history if x.source_ip}
            devices={x.device_id for x in history if x.device_id}
            unfamiliar_ip=e.source_ip not in ips
            unfamiliar_device=bool(e.device_id and devices and e.device_id not in devices)
            if unfamiliar_ip or unfamiliar_device:
                why=[]
                if unfamiliar_ip: why.append(f'IP {e.source_ip} has not appeared in earlier successful logins')
                if unfamiliar_device: why.append(f'device {e.device_id} has not appeared in earlier successful logins')
                findings.append(_finding('R04','Suspicious login','Medium',[e],f'Successful login for {e.account_key}: '+ '; '.join(why)+'.',e.account_key,e.source_ip))
        history.append(e)
    if skipped: notes.append(f'R04: {skipped} successful logins were not evaluated (fewer than 3 earlier successful logins for the account).')
    # R05: promotion to admin+; self-target escalation is critical.
    rank=ROLE_RANK
    for e in events:
        if e.action=='change_role' and e.status=='success' and e.old_role in rank and e.new_role in rank:
            if rank[e.new_role]>rank[e.old_role] and rank[e.new_role]>=rank['admin']:
                actor=(e.username or e.user_id or '').strip().lower(); target=(e.target_user or '').strip().lower()
                severity='Critical' if actor and target and actor==target else 'High'
                findings.append(_finding('R05','Privilege escalation',severity,[e],f'{e.username or e.user_id} changed {e.target_user} from {e.old_role} to {e.new_role}.',e.account_key,None))
    return findings,notes
