import hashlib, json, os, uuid
from pathlib import Path
from django.conf import settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponse, FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from .models import Investigation, ChecklistItem, LogFile, Event, RejectedRecord, Finding, EvidenceItem, CustodyEntry
from .parsing import read_upload, FileValidationError
from .detection.engine import run_detection

CHECKLIST = [
 'Identify and scope affected accounts','Review suspicious source IP addresses','Reset credentials of affected accounts',
 'Revoke active sessions and tokens','Review and revert unauthorised role changes','Block or rate-limit malicious source IPs',
 'Preserve relevant logs and evidence','Notify the team lead and stakeholders']

def sha256_bytes(data): return hashlib.sha256(data).hexdigest()
def hash_file(path):
    digest=hashlib.sha256()
    with open(path,'rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): digest.update(chunk)
    return digest.hexdigest()
def save_uploaded_bytes(data, original_name):
    ext=Path(original_name).suffix.lower()
    stored=f'{uuid.uuid4().hex}{ext}'
    folder=Path(settings.MEDIA_ROOT)/'evidence'; folder.mkdir(parents=True,exist_ok=True)
    path=folder/stored
    with open(path,'xb') as f: f.write(data)
    return stored,path

def home(request):
    cases=Investigation.objects.annotate(event_count=Count('events',distinct=True),finding_count=Count('findings',distinct=True)).order_by('-created_at')
    return render(request,'iris/home.html',{'cases':cases})

@require_POST
def create_investigation(request):
    title=request.POST.get('title','').strip(); description=request.POST.get('description','').strip()
    if not title or len(title)>120:
        messages.error(request,'Enter an investigation title (maximum 120 characters).'); return redirect('home')
    with transaction.atomic():
        case=Investigation.objects.create(title=title,description=description)
        ChecklistItem.objects.bulk_create([ChecklistItem(investigation=case,position=i+1,title=t) for i,t in enumerate(CHECKLIST)])
    return redirect('overview',case_id=case.pk)

def overview(request,case_id):
    case=get_object_or_404(Investigation,pk=case_id)
    sev={s:case.findings.filter(severity=s).count() for s in ['Critical','High','Medium']}
    done=case.checklist_items.filter(status='completed').count()
    context={'case':case,'events':case.events.count(),'rejected':RejectedRecord.objects.filter(log_file__investigation=case).count(),'severity':sev,'evidence_count':case.evidence.count(),'done':done,'total_checklist':8}
    return render(request,'iris/overview.html',context)

def logs_page(request,case_id):
    case=get_object_or_404(Investigation,pk=case_id)
    findings=case.findings.prefetch_related('events').order_by('severity','first_seen')
    files=case.log_files.select_related('evidence').order_by('-uploaded_at')
    rejected=RejectedRecord.objects.filter(log_file__investigation=case).select_related('log_file').order_by('log_file__uploaded_at','record_number')[:100]
    return render(request,'iris/logs.html',{'case':case,'findings':findings,'files':files,'rejected':rejected,'notes':case.analysis_notes})

@require_POST
def upload_log(request,case_id):
    case=get_object_or_404(Investigation,pk=case_id); upload=request.FILES.get('log_file')
    if not upload: messages.error(request,'Choose a CSV or JSON file.'); return redirect('logs',case_id=case.pk)
    try: fmt,total,valid,rejected,warnings,data=read_upload(upload)
    except FileValidationError as exc: messages.error(request,str(exc)); return redirect('logs',case_id=case.pk)
    stored=None
    try:
        with transaction.atomic():
            stored,path=save_uploaded_bytes(data,upload.name)
            evidence=EvidenceItem.objects.create(investigation=case,category='source_log',original_filename=upload.name,stored_name=stored,size_bytes=len(data),description='Automatically registered source log',sha256_original=hash_file(path))
            CustodyEntry.objects.create(evidence=evidence,action='uploaded',hash_at_action=evidence.sha256_original,notes='Source log uploaded and registered.')
            log=LogFile.objects.create(investigation=case,evidence=evidence,format=fmt,total_records=total,valid_records=len(valid),rejected_records=len(rejected),warnings=warnings)
            events=[]
            for row in valid:
                username=row.get('username'); user_id=row.get('user_id')
                account=(username or user_id or '').lower()
                events.append(Event(investigation=case,log_file=log,record_number=row['_record_number'],timestamp=row['timestamp'],event_type=row['event_type'],action=row['action'],status=row['status'],user_id=user_id,username=username,account_key=account,source_ip=row.get('source_ip'),device_id=row.get('device_id'),old_role=row.get('old_role'),new_role=row.get('new_role'),target_user=row.get('target_user'),message=row.get('message'),raw_data=row['_raw']))
            Event.objects.bulk_create(events,batch_size=1000)
            RejectedRecord.objects.bulk_create([RejectedRecord(log_file=log,record_number=x['record_number'],reason=x['reason'],raw_content=x['raw_content']) for x in rejected])
            run_analysis(case)
    except Exception as exc:
        if stored:
            try: (Path(settings.MEDIA_ROOT)/'evidence'/stored).unlink(missing_ok=True)
            except OSError: pass
        messages.error(request,f'Upload could not be completed; no partial upload was kept. Details: {exc}')
        return redirect('logs',case_id=case.pk)
    messages.success(request,f'Upload complete: {total} total, {len(valid)} valid, {len(rejected)} rejected. {case.findings.count()} findings currently recorded.')
    return redirect('logs',case_id=case.pk)

def run_analysis(case):
    case.findings.all().delete()
    findings,notes=run_detection(list(case.events.select_related('log_file').all()))
    for item in findings:
        f=Finding.objects.create(investigation=case,rule_id=item['rule_id'],title=item['title'],severity=item['severity'],explanation=item['explanation'],account_key=item['account_key'],source_ip=item['source_ip'],first_seen=item['first_seen'],last_seen=item['last_seen'])
        f.events.set(item['events'])
    case.analysis_notes=notes; case.last_analyzed_at=timezone.now(); case.save(update_fields=['analysis_notes','last_analyzed_at'])

@require_POST
def rerun_analysis(request,case_id):
    case=get_object_or_404(Investigation,pk=case_id); run_analysis(case); messages.success(request,'Analysis rerun complete. Findings were rebuilt without duplicates.'); return redirect('logs',case_id=case.pk)

def finding_detail(request,case_id,finding_id):
    case=get_object_or_404(Investigation,pk=case_id); finding=get_object_or_404(Finding,pk=finding_id,investigation=case)
    return render(request,'iris/finding.html',{'case':case,'finding':finding,'events':finding.events.select_related('log_file').order_by('timestamp')})

def timeline(request,case_id):
    case=get_object_or_404(Investigation,pk=case_id); show_all=request.GET.get('all')=='1'; q=request.GET.get('q','').strip()
    qs=case.events.select_related('log_file').prefetch_related('findings').order_by('timestamp','log_file__uploaded_at','record_number')
    if not show_all: qs=qs.filter(findings__isnull=False).distinct()
    if q: qs=qs.filter(Q(username__icontains=q)|Q(user_id__icontains=q)|Q(target_user__icontains=q)|Q(source_ip__icontains=q))
    page=Paginator(qs,100).get_page(request.GET.get('page'))
    return render(request,'iris/timeline.html',{'case':case,'page':page,'show_all':show_all,'q':q})

def event_detail(request,case_id,event_id):
    case=get_object_or_404(Investigation,pk=case_id); event=get_object_or_404(Event,pk=event_id,investigation=case)
    return render(request,'iris/event.html',{'case':case,'event':event,'findings':event.findings.all()})

def evidence_list(request,case_id):
    case=get_object_or_404(Investigation,pk=case_id); return render(request,'iris/evidence.html',{'case':case,'items':case.evidence.order_by('-uploaded_at')})

@require_POST
def upload_evidence(request,case_id):
    case=get_object_or_404(Investigation,pk=case_id); upload=request.FILES.get('evidence_file'); desc=request.POST.get('description','').strip()
    if not upload: messages.error(request,'Choose an evidence file.'); return redirect('evidence',case_id=case.pk)
    ext=Path(upload.name).suffix.lower().lstrip('.')
    if ext not in settings.ALLOWED_EVIDENCE_EXTENSIONS: messages.error(request,'Unsupported evidence extension.'); return redirect('evidence',case_id=case.pk)
    if upload.size>settings.MAX_EVIDENCE_BYTES: messages.error(request,'Evidence file exceeds the 10 MB limit.'); return redirect('evidence',case_id=case.pk)
    data=upload.read(); stored,path=save_uploaded_bytes(data,upload.name)
    try:
        with transaction.atomic():
            item=EvidenceItem.objects.create(investigation=case,category='other',original_filename=upload.name,stored_name=stored,size_bytes=len(data),description=desc,sha256_original=hash_file(path))
            CustodyEntry.objects.create(evidence=item,action='uploaded',hash_at_action=item.sha256_original,notes='Evidence uploaded.')
    except Exception:
        path.unlink(missing_ok=True); raise
    messages.success(request,'Evidence uploaded and SHA-256 recorded.'); return redirect('evidence_detail',case_id=case.pk,evidence_id=item.pk)

def evidence_detail(request,case_id,evidence_id):
    case=get_object_or_404(Investigation,pk=case_id); item=get_object_or_404(EvidenceItem,pk=evidence_id,investigation=case)
    return render(request,'iris/evidence_detail.html',{'case':case,'item':item,'custody':item.custody_entries.order_by('timestamp','id')})

@require_POST
def verify_evidence(request,case_id,evidence_id):
    case=get_object_or_404(Investigation,pk=case_id); item=get_object_or_404(EvidenceItem,pk=evidence_id,investigation=case)
    path=Path(settings.MEDIA_ROOT)/'evidence'/item.stored_name
    actual=hash_file(path) if path.is_file() else ''
    result='match' if actual and actual==item.sha256_original else 'mismatch'
    note='' if actual else 'stored file not found'
    item.last_verified_at=timezone.now(); item.last_verification_result=result; item.last_verified_hash=actual; item.save(update_fields=['last_verified_at','last_verification_result','last_verified_hash'])
    CustodyEntry.objects.create(evidence=item,action='verified_match' if result=='match' else 'verified_mismatch',hash_at_action=actual,notes=note)
    messages.success(request,'Integrity verification: '+('Match' if result=='match' else 'Mismatch'+(' — stored file not found' if note else '')))
    return redirect('evidence_detail',case_id=case.pk,evidence_id=item.pk)

@require_POST
def add_custody_note(request,case_id,evidence_id):
    case=get_object_or_404(Investigation,pk=case_id); item=get_object_or_404(EvidenceItem,pk=evidence_id,investigation=case); note=request.POST.get('notes','').strip()
    if not note: messages.error(request,'Enter a custody note.'); return redirect('evidence_detail',case_id=case.pk,evidence_id=item.pk)
    CustodyEntry.objects.create(evidence=item,action='note_added',notes=note); messages.success(request,'Custody note appended.'); return redirect('evidence_detail',case_id=case.pk,evidence_id=item.pk)

@require_POST
def download_evidence(request,case_id,evidence_id):
    case=get_object_or_404(Investigation,pk=case_id); item=get_object_or_404(EvidenceItem,pk=evidence_id,investigation=case); path=Path(settings.MEDIA_ROOT)/'evidence'/item.stored_name
    if not path.is_file(): raise Http404('Stored evidence file not found.')
    CustodyEntry.objects.create(evidence=item,action='downloaded',notes='Evidence downloaded.')
    response=FileResponse(open(path,'rb'),as_attachment=True,filename=item.original_filename); response['X-Content-Type-Options']='nosniff'; return response

def checklist(request,case_id):
    case=get_object_or_404(Investigation,pk=case_id); return render(request,'iris/checklist.html',{'case':case,'items':case.checklist_items.all()})

@require_POST
def update_checklist(request,case_id,item_id):
    case=get_object_or_404(Investigation,pk=case_id); item=get_object_or_404(ChecklistItem,pk=item_id,investigation=case); status=request.POST.get('status'); note=request.POST.get('notes','').strip()
    if status not in {'pending','completed'}: messages.error(request,'Invalid checklist status.'); return redirect('checklist',case_id=case.pk)
    item.status=status; item.notes=note; item.updated_at=timezone.now()
    if status=='completed': item.completed_at=timezone.now(); item.completed_by=settings.ANALYST_NAME
    else: item.completed_at=None; item.completed_by=''
    item.save(); messages.success(request,'Checklist item updated.'); return redirect('checklist',case_id=case.pk)

def report_page(request,case_id):
    case=get_object_or_404(Investigation,pk=case_id)
    if request.method=='POST': case.conclusion=request.POST.get('conclusion','').strip(); case.save(update_fields=['conclusion']); messages.success(request,'Conclusion saved.')
    return render(request,'iris/report.html',{'case':case})

def generate_report(request,case_id):
    case=get_object_or_404(Investigation,pk=case_id)
    if request.method!='POST': return redirect('report',case_id=case.pk)
    case.conclusion=request.POST.get('conclusion','').strip(); case.save(update_fields=['conclusion'])
    from .reports import build_pdf
    data=build_pdf(case)
    response=HttpResponse(data,content_type='application/pdf'); response['Content-Disposition']=f'attachment; filename="IRIS-investigation-{case.pk}.pdf"'; return response
