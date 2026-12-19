import uuid
from django.db import models
from django.utils import timezone
from django.conf import settings

class Investigation(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='investigations',
        null=True,
        blank=True,
    )
    title = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    conclusion = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    last_analyzed_at = models.DateTimeField(null=True, blank=True)
    analysis_notes = models.JSONField(default=list, blank=True)
    def __str__(self): return self.title

class SupabaseIdentity(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='supabase_identity',
    )
    supabase_uid = models.UUIDField(unique=True)
    created_at = models.DateTimeField(default=timezone.now)

    def __str__(self): return str(self.supabase_uid)

class EvidenceItem(models.Model):
    CATEGORY_CHOICES = [('source_log','Source log'),('other','Other evidence')]
    VERIFY_CHOICES = [('none','Not verified'),('match','Match'),('mismatch','Mismatch')]
    investigation = models.ForeignKey(Investigation,on_delete=models.CASCADE,related_name='evidence')
    category = models.CharField(max_length=20,choices=CATEGORY_CHOICES,default='other')
    original_filename = models.CharField(max_length=255)
    stored_name = models.CharField(max_length=255, unique=True)
    size_bytes = models.PositiveBigIntegerField()
    description = models.TextField(blank=True)
    sha256_original = models.CharField(max_length=64)
    uploaded_at = models.DateTimeField(default=timezone.now)
    uploaded_by = models.CharField(max_length=80,default=settings.ANALYST_NAME)
    last_verified_at = models.DateTimeField(null=True,blank=True)
    last_verification_result = models.CharField(max_length=10,choices=VERIFY_CHOICES,default='none')
    last_verified_hash = models.CharField(max_length=64,blank=True)
    def __str__(self): return self.original_filename
    def delete(self,*args,**kwargs): raise RuntimeError('Evidence records cannot be deleted.')

class CustodyEntry(models.Model):
    ACTIONS = [('uploaded','uploaded'),('downloaded','downloaded'),('verified_match','verified_match'),('verified_mismatch','verified_mismatch'),('note_added','note_added')]
    evidence = models.ForeignKey(EvidenceItem,on_delete=models.PROTECT,related_name='custody_entries')
    action = models.CharField(max_length=24,choices=ACTIONS)
    actor = models.CharField(max_length=80,default=settings.ANALYST_NAME)
    timestamp = models.DateTimeField(default=timezone.now)
    notes = models.TextField(blank=True)
    hash_at_action = models.CharField(max_length=64,blank=True)
    def save(self,*args,**kwargs):
        if self.pk: raise RuntimeError('Custody history is append-only.')
        super().save(*args,**kwargs)
    def delete(self,*args,**kwargs): raise RuntimeError('Custody history is append-only.')

class LogFile(models.Model):
    investigation = models.ForeignKey(Investigation,on_delete=models.CASCADE,related_name='log_files')
    evidence = models.OneToOneField(EvidenceItem,on_delete=models.PROTECT,related_name='log_file')
    format = models.CharField(max_length=4,choices=[('csv','CSV'),('json','JSON')])
    total_records = models.PositiveIntegerField()
    valid_records = models.PositiveIntegerField()
    rejected_records = models.PositiveIntegerField()
    warnings = models.JSONField(default=list,blank=True)
    uploaded_at = models.DateTimeField(default=timezone.now)

class Event(models.Model):
    investigation = models.ForeignKey(Investigation,on_delete=models.CASCADE,related_name='events')
    log_file = models.ForeignKey(LogFile,on_delete=models.CASCADE,related_name='events')
    record_number = models.PositiveIntegerField()
    timestamp = models.DateTimeField(db_index=True)
    event_type = models.CharField(max_length=32)
    action = models.CharField(max_length=40)
    status = models.CharField(max_length=12)
    user_id = models.CharField(max_length=255,null=True,blank=True)
    username = models.CharField(max_length=255,null=True,blank=True)
    account_key = models.CharField(max_length=255,db_index=True)
    source_ip = models.GenericIPAddressField(null=True,blank=True)
    device_id = models.CharField(max_length=255,null=True,blank=True)
    old_role = models.CharField(max_length=32,null=True,blank=True)
    new_role = models.CharField(max_length=32,null=True,blank=True)
    target_user = models.CharField(max_length=255,null=True,blank=True)
    message = models.TextField(null=True,blank=True)
    raw_data = models.JSONField(default=dict)
    class Meta: indexes=[models.Index(fields=['investigation','timestamp'])]
    @property
    def highest_severity(self):
        rank={'Critical':3,'High':2,'Medium':1}
        values=[f.severity for f in self.findings.all()]
        return max(values,key=lambda x:rank.get(x,0)) if values else ''
    @property
    def rule_ids(self):
        return ', '.join(sorted({f.rule_id for f in self.findings.all()}))

class RejectedRecord(models.Model):
    log_file = models.ForeignKey(
        LogFile,
        on_delete=models.CASCADE,
        related_name='rejected_record_items'
    )
    record_number = models.PositiveIntegerField()
    reason = models.TextField()
    raw_content = models.JSONField(default=dict)

class Finding(models.Model):
    investigation = models.ForeignKey(Investigation,on_delete=models.CASCADE,related_name='findings')
    rule_id = models.CharField(max_length=8)
    title = models.CharField(max_length=120)
    severity = models.CharField(max_length=12,choices=[('Medium','Medium'),('High','High'),('Critical','Critical')])
    explanation = models.TextField()
    account_key = models.CharField(max_length=255,null=True,blank=True)
    source_ip = models.CharField(max_length=64,null=True,blank=True)
    first_seen = models.DateTimeField()
    last_seen = models.DateTimeField()
    events = models.ManyToManyField(Event,related_name='findings')
    class Meta: ordering=['severity','first_seen']

class ChecklistItem(models.Model):
    investigation = models.ForeignKey(Investigation,on_delete=models.CASCADE,related_name='checklist_items')
    position = models.PositiveSmallIntegerField()
    title = models.CharField(max_length=180)
    status = models.CharField(max_length=12,choices=[('pending','Pending'),('completed','Completed')],default='pending')
    completed_at = models.DateTimeField(null=True,blank=True)
    completed_by = models.CharField(max_length=80,blank=True)
    notes = models.TextField(blank=True)
    updated_at = models.DateTimeField(default=timezone.now)
    class Meta: ordering=['position']
