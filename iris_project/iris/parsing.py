import csv, io, json, ipaddress, re
from datetime import datetime, timezone
from django.conf import settings

REQUIRED = {'timestamp','event_type','action','status'}
ALLOWED = {
 'authentication': {'login','logout'},
 'account': {'create_account','change_password','update_security_setting'},
 'authorization': {'change_role'},
}
ROLES = {'guest','user','moderator','admin','superadmin'}
FIELDS = {'timestamp','event_type','action','status','username','user_id','source_ip','device_id','old_role','new_role','target_user','message'}
class FileValidationError(Exception): pass

def _normalise(raw):
    if not isinstance(raw,dict): raise ValueError('record must be an object')
    if any(isinstance(v,(dict,list)) for v in raw.values()): raise ValueError('nested objects or arrays are not supported')
    row={str(k).strip().lower():v for k,v in raw.items()}
    clean={}
    for key in FIELDS:
        val=row.get(key)
        if val is None or val == '': clean[key]=None
        elif key == 'timestamp': clean[key]=val
        else:
            if isinstance(val,(dict,list)): raise ValueError(f'{key} must be a simple value')
            clean[key]=str(val).strip()
            if key != 'message' and len(clean[key])>255: raise ValueError(f'{key} exceeds 255 characters')
    return clean

def _parse_time(value):
    if not isinstance(value,str) or not value.strip(): raise ValueError('timestamp is required')
    original=value.strip()
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?', original):
        raise ValueError(f'timestamp "{value}" is not a valid ISO 8601 date-time')
    raw=original.replace('Z','+00:00')
    try: dt=datetime.fromisoformat(raw)
    except ValueError: raise ValueError(f'timestamp "{value}" is not a valid ISO 8601 date-time')
    if dt.tzinfo is None: dt=dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)

def validate_record(raw):
    row=_normalise(raw)
    for f in REQUIRED:
        if not row.get(f): raise ValueError(f'{f} is required')
    if not row.get('username') and not row.get('user_id'): raise ValueError('username or user_id is required')
    row['timestamp']=_parse_time(row['timestamp'])
    row['event_type']=row['event_type'].lower(); row['action']=row['action'].lower(); row['status']=row['status'].lower()
    if row['event_type'] not in ALLOWED: raise ValueError('unsupported event_type')
    if row['action'] not in ALLOWED[row['event_type']]: raise ValueError('action is not allowed for event_type')
    if row['status'] not in {'success','failure'}: raise ValueError('status must be success or failure')
    if row['action']=='login' and row.get('source_ip'):
        try: row['source_ip']=str(ipaddress.ip_address(row['source_ip']))
        except ValueError: raise ValueError('source_ip on login must be a valid IPv4 or IPv6 address')
    elif row.get('source_ip'):
        try: row['source_ip']=str(ipaddress.ip_address(row['source_ip']))
        except ValueError: raise ValueError('source_ip must be a valid IPv4 or IPv6 address')
    if row['action']=='login' and not row.get('source_ip'): raise ValueError('source_ip is required when action is login')
    if row['action']=='change_role':
        if not row.get('old_role') or not row.get('new_role'): raise ValueError('old_role and new_role are required for change_role')
        row['old_role']=row['old_role'].lower(); row['new_role']=row['new_role'].lower()
        if row['old_role'] not in ROLES or row['new_role'] not in ROLES: raise ValueError('unsupported role on change_role')
        if not row.get('target_user'): raise ValueError('target_user is required for change_role')
    if row['action']=='create_account' and not row.get('target_user'): raise ValueError('target_user is required for create_account')
    return row

def read_upload(upload):
    name=upload.name.lower(); ext=name.rsplit('.',1)[-1] if '.' in name else ''
    if ext not in {'csv','json'}: raise FileValidationError('Unsupported file type. Upload a .csv or .json file.')
    if upload.size>settings.MAX_LOG_BYTES: raise FileValidationError('File too large (limit 5 MB / 50,000 records).')
    try: raw_bytes=upload.read()
    except Exception as exc: raise FileValidationError(f'The file could not be read: {exc}')
    if not raw_bytes: raise FileValidationError('The file contains no records.')
    try: decoded=raw_bytes.decode('utf-8-sig')
    except UnicodeDecodeError as exc: raise FileValidationError(f'The file could not be read: invalid UTF-8 ({exc}).')
    warnings=[]
    if ext=='csv':
        try:
            reader=csv.DictReader(io.StringIO(decoded), strict=True)
            if not reader.fieldnames: raise FileValidationError('The file contains no records.')
            headers={h.strip().lower() for h in reader.fieldnames if h}
            missing=sorted(REQUIRED-headers)
            if not ({'username','user_id'} & headers): missing.append('username or user_id')
            if missing: raise FileValidationError('Missing required column(s): '+', '.join(missing))
            unknown=sorted(headers-FIELDS)
            if unknown: warnings.append('Unknown columns ignored: '+', '.join(unknown))
            rows=list(reader)
        except csv.Error as exc: raise FileValidationError(f'The file could not be read: malformed CSV ({exc})')
    else:
        try: rows=json.loads(decoded)
        except json.JSONDecodeError as exc: raise FileValidationError(f'The file could not be read: malformed JSON ({exc.msg})')
        if not isinstance(rows,list) or any(not isinstance(x,dict) for x in rows): raise FileValidationError('JSON must be an array of event objects.')
        if rows:
            unknown=set().union(*(set(str(k).strip().lower() for k in r) for r in rows))-FIELDS
            if unknown: warnings.append('Unknown keys ignored: '+', '.join(sorted(unknown)))
    if not rows: raise FileValidationError('The file contains no records.')
    if len(rows)>settings.MAX_LOG_RECORDS: raise FileValidationError('File too large (limit 5 MB / 50,000 records).')
    valid=[]; rejected=[]
    for index,raw in enumerate(rows,1):
        try:
            row=validate_record(raw)
            row['_raw']=raw
            row['_record_number']=index
            valid.append(row)
        except (ValueError,TypeError) as exc: rejected.append({'record_number':index,'reason':str(exc),'raw_content':raw if isinstance(raw,dict) else {'value':str(raw)}})
    if not valid: raise FileValidationError('No valid records were found. '+(rejected[0]['reason'] if rejected else ''))
    return ext, len(rows), valid, rejected, warnings, raw_bytes
