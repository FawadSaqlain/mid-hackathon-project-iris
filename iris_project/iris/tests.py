from pathlib import Path
from django.test import TestCase, Client
from django.core.files.uploadedfile import SimpleUploadedFile
from django.conf import settings
from .models import Investigation, ChecklistItem, Finding, EvidenceItem, CustodyEntry

SAMPLES=Path(settings.BASE_DIR)/'iris'/'static'/'iris'/'sample_data'
class IrisAcceptanceTests(TestCase):
    def setUp(self):
        self.client=Client()
        self.case=Investigation.objects.create(title='Acceptance test case')
        from .views import CHECKLIST
        ChecklistItem.objects.bulk_create([ChecklistItem(investigation=self.case,position=i+1,title=t) for i,t in enumerate(CHECKLIST)])
    def upload(self,name):
        return self.client.post(f'/i/{self.case.pk}/logs/upload/',{'log_file':SimpleUploadedFile(name,(SAMPLES/name).read_bytes())})
    def test_at01_case_has_eight_pending_checklist_items(self):
        self.assertEqual(self.case.checklist_items.count(),8)
        self.assertEqual(self.case.checklist_items.filter(status='pending').count(),8)
    def test_at02_csv_sample_produces_exact_eight_findings(self):
        self.upload('iris_sample.csv')
        self.assertEqual(self.case.findings.count(),8)
        self.assertEqual(self.case.findings.filter(rule_id='R01').count(),1)
        self.assertEqual(self.case.findings.filter(rule_id='R02').count(),1)
        self.assertEqual(self.case.findings.filter(rule_id='R03').count(),1)
        self.assertEqual(self.case.findings.filter(rule_id='R04').count(),3)
        self.assertEqual(self.case.findings.filter(rule_id='R05').count(),2)
    def test_at03_json_sample_produces_eight_findings(self):
        self.upload('iris_sample.json')
        self.assertEqual(self.case.findings.count(),8)
    def test_at04_missing_required_header_rejected_atomically(self):
        self.upload('invalid_headers.csv')
        self.assertEqual(self.case.log_files.count(),0)
        self.assertEqual(self.case.evidence.count(),0)
    def test_at05_invalid_rows_import_five_reject_five(self):
        self.upload('invalid_rows.csv')
        log=self.case.log_files.get()
        self.assertEqual((log.valid_records,log.rejected_records),(5,5))
    def test_at06_txt_rejected(self):
        self.client.post(f'/i/{self.case.pk}/logs/upload/',{'log_file':SimpleUploadedFile('no.txt',b'hello')})
        self.assertEqual(self.case.log_files.count(),0)
    def test_at07_insufficient_history_note(self):
        self.upload('insufficient_history.csv')
        self.case.refresh_from_db()

        self.assertEqual(self.case.findings.count(), 0)
        self.assertTrue(
            any(
                '2 successful logins were not evaluated' in note
                for note in self.case.analysis_notes
            )
        )
    def test_at10_to_11_evidence_hash_and_verify(self):
        self.client.post(f'/i/{self.case.pk}/evidence/upload/',{'evidence_file':SimpleUploadedFile('proof.txt',b'proof')})
        item=self.case.evidence.get()
        self.assertEqual(len(item.sha256_original),64)
        self.client.post(f'/i/{self.case.pk}/evidence/{item.pk}/verify/')
        item.refresh_from_db(); self.assertEqual(item.last_verification_result,'match')
        self.assertTrue(item.custody_entries.filter(action='verified_match').exists())
    def test_at13_custody_is_append_only(self):
        self.client.post(f'/i/{self.case.pk}/evidence/upload/',{'evidence_file':SimpleUploadedFile('proof.txt',b'proof')})
        item=self.case.evidence.get(); entry=item.custody_entries.get()
        with self.assertRaises(RuntimeError): entry.save()
        with self.assertRaises(RuntimeError): entry.delete()
        self.assertEqual(self.client.get('/admin/').status_code,404)
    def test_at15_checklist_persists_and_clears_completion_metadata(self):
        item=self.case.checklist_items.first()
        self.client.post(f'/i/{self.case.pk}/checklist/{item.pk}/',{'status':'completed','notes':'Reviewed'})
        item.refresh_from_db(); self.assertIsNotNone(item.completed_at)
        self.client.post(f'/i/{self.case.pk}/checklist/{item.pk}/',{'status':'pending','notes':'Reviewed'})
        item.refresh_from_db(); self.assertIsNone(item.completed_at); self.assertEqual(item.notes,'Reviewed')
    def test_at16_pdf_is_generated(self):
        self.upload('iris_sample.csv')
        response=self.client.post(f'/i/{self.case.pk}/report/pdf/',{'conclusion':'Test conclusion'})
        self.assertEqual(response.status_code,200); self.assertEqual(response['Content-Type'],'application/pdf')
    def test_at18_rerun_does_not_duplicate_findings(self):
        self.upload('iris_sample.csv'); self.client.post(f'/i/{self.case.pk}/logs/rerun/')
        self.assertEqual(self.case.findings.count(),8)
