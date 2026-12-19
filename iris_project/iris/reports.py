from io import BytesIO
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether
from xml.sax.saxutils import escape
from django.conf import settings
from django.utils import timezone

def build_pdf(case, analyst=None):
    buf=BytesIO(); doc=SimpleDocTemplate(buf,pagesize=A4,rightMargin=15*mm,leftMargin=15*mm,topMargin=15*mm,bottomMargin=15*mm)
    styles=getSampleStyleSheet(); styles.add(ParagraphStyle(name='SmallCell',parent=styles['BodyText'],fontSize=7,leading=9)); styles.add(ParagraphStyle(name='HeaderCell',parent=styles['SmallCell'],textColor=colors.white,fontName='Helvetica-Bold')); styles.add(ParagraphStyle(name='Section',parent=styles['Heading2'],textColor=colors.HexColor('#1A3D63'),spaceBefore=10,spaceAfter=6))
    def p(value,style='BodyText'):
        return Paragraph(escape(str(value if value not in (None,'') else '—')).replace('\n','<br/>'),styles[style])
    story=[Paragraph('IRIS — Forensic Investigation Report',styles['Title']),Spacer(1,5)]
    story += [p(f'Investigation: {case.title}'),p(f'ID: {case.pk} | Created (UTC): {case.created_at.strftime("%Y-%m-%d %H:%M:%S")} | Generated (UTC): {timezone.now().strftime("%Y-%m-%d %H:%M:%S")}'),p(f'Analyst: {analyst or settings.ANALYST_NAME}'),Spacer(1,8)]
    def section(title): story.append(Paragraph(escape(title),styles['Section']))
    def table(rows,widths=None):
        t=Table([[p(c,'HeaderCell' if ri==0 else 'SmallCell') for c in row] for ri,row in enumerate(rows)],colWidths=widths,repeatRows=1)
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#1A3D63')),('TEXTCOLOR',(0,0),(-1,0),colors.white),('GRID',(0,0),(-1,-1),.35,colors.HexColor('#B3CFE5')),('VALIGN',(0,0),(-1,-1),'TOP'),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F6FAFD')]),('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4)])); story.append(t)
    section('1. Overview')
    story += [p(case.description or 'No description recorded.'),p(f'Events analysed: {case.events.count()} | Findings: {case.findings.count()} | Rejected records: {sum(x.rejected_records for x in case.log_files.all())}')]
    section('2. Log files')
    rows=[['File','Format','Total','Valid','Rejected','SHA-256']]
    for lf in case.log_files.select_related('evidence').all(): rows.append([lf.evidence.original_filename,lf.format.upper(),lf.total_records,lf.valid_records,lf.rejected_records,lf.evidence.sha256_original])
    table(rows,[38*mm,13*mm,12*mm,12*mm,14*mm,88*mm]) if len(rows)>1 else story.append(p('None recorded'))
    section('3. Findings summary and details')
    counts={s:case.findings.filter(severity=s).count() for s in ['Critical','High','Medium']}
    story.append(p(' | '.join(f'{s}: {n}' for s,n in counts.items())))
    for f in case.findings.prefetch_related('events__log_file').order_by('first_seen'):
        story.append(KeepTogether([p(f'{f.rule_id} — {f.title} [{f.severity}]','Heading3'),p(f.explanation)]))
        refs=[f'{e.log_file.evidence.original_filename} record {e.record_number}' for e in f.events.all()]
        story.append(p('Contributing records: '+('; '.join(refs) if refs else 'None recorded')))
    if not case.findings.exists(): story.append(p('None recorded'))
    section('4. Timeline of suspicious events')
    qs=case.events.filter(findings__isnull=False).select_related('log_file').distinct().order_by('timestamp')
    total=qs.count(); rows=[['Time (UTC)','Account','Event','Status','Source reference']]
    for e in qs[:300]: rows.append([e.timestamp.strftime('%Y-%m-%d %H:%M:%S'),e.username or e.user_id or '—',f'{e.event_type}/{e.action}',e.status,f'{e.log_file.evidence.original_filename} #{e.record_number}'])
    table(rows,[34*mm,25*mm,35*mm,18*mm,65*mm]) if len(rows)>1 else story.append(p('None recorded'))
    if total>300: story.append(p(f'Showing first 300 of {total}.'))
    section('5. Evidence')
    rows=[['Evidence','Category','Size','Original SHA-256','Last verification']]
    for e in case.evidence.all(): rows.append([e.original_filename,e.get_category_display(),e.size_bytes,e.sha256_original,e.get_last_verification_result_display()])
    table(rows,[35*mm,22*mm,16*mm,75*mm,28*mm]) if len(rows)>1 else story.append(p('None recorded'))
    section('6. Chain of custody')
    any_custody=False
    for item in case.evidence.all():
        entries=item.custody_entries.order_by('timestamp','id')
        if entries.exists():
            any_custody=True; story.append(p(item.original_filename,'Heading3'))
            rows=[['Action','Timestamp (UTC)','Actor','Notes','Hash at action']]
            for c in entries: rows.append([c.action,c.timestamp.strftime('%Y-%m-%d %H:%M:%S'),c.actor,c.notes or '—',c.hash_at_action or '—'])
            table(rows,[23*mm,34*mm,31*mm,48*mm,40*mm])
    if not any_custody: story.append(p('None recorded'))
    section('7. Containment checklist')
    rows=[['Task','Status','Completed (UTC)','Notes']]
    for item in case.checklist_items.all(): rows.append([item.title,item.status,item.completed_at.strftime('%Y-%m-%d %H:%M:%S') if item.completed_at else '—',item.notes or '—'])
    table(rows,[65*mm,22*mm,35*mm,54*mm]) if len(rows)>1 else story.append(p('None recorded'))
    section('8. Analyst conclusion')
    story.append(p(case.conclusion or 'No conclusion entered'))
    section('9. Limitations')
    story.append(p('Findings are investigation leads, not proof of an attack. Shared or NAT addresses can cause password-spraying false positives. New devices or locations can be legitimate and may trigger suspicious-login findings. Every promotion to admin may be authorised. Custody is application-level and not a legally guaranteed chain of custody; analyst attribution is simulated.'))
    doc.build(story); return buf.getvalue()
