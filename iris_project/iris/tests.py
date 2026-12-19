import json
from pathlib import Path
import time
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from django.test import TestCase, Client, override_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.conf import settings
from django.contrib.auth.models import User
from django.db import DatabaseError
from django.urls import reverse
from django.utils import timezone
from .authentication.services import (
    SupabaseAuthError,
    SupabaseConfigurationError,
    verify_access_token,
)
from .models import (
    Investigation,
    ChecklistItem,
    Finding,
    EvidenceItem,
    CustodyEntry,
    SupabaseIdentity,
    ChatConversation,
    ChatMessage,
    RAGChunk,
    RAGDocument,
)

SAMPLES=Path(settings.BASE_DIR)/'iris'/'static'/'iris'/'sample_data'
TEST_STORAGES={
    'default':{
        'BACKEND':'django.core.files.storage.FileSystemStorage',
        'OPTIONS':{'location':str(Path(settings.BASE_DIR)/'test_private_media')},
    },
    'staticfiles':{
        'BACKEND':'django.contrib.staticfiles.storage.StaticFilesStorage',
    },
}

@override_settings(STORAGES=TEST_STORAGES)
class IrisAcceptanceTests(TestCase):
    def setUp(self):
        self.client=Client()
        self.user=User.objects.create_user(
            username='acceptance-user',
            email='acceptance@example.test',
        )
        self.supabase_uid=uuid.uuid4()
        SupabaseIdentity.objects.create(
            user=self.user,
            supabase_uid=self.supabase_uid,
        )
        self.client.force_login(self.user)
        session=self.client.session
        session['supabase_access_token']='test-access-token'
        session['supabase_refresh_token']='test-refresh-token'
        session['supabase_expires_at']=int(time.time())+3600
        session.save()
        self.token_patcher=patch(
            'iris.authentication.middleware.verify_access_token',
            return_value={
                'sub':str(self.supabase_uid),
                'exp':int(time.time())+3600,
            },
        )
        self.token_patcher.start()
        self.addCleanup(self.token_patcher.stop)
        self.case=Investigation.objects.create(
            title='Acceptance test case',
            owner=self.user,
        )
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


class AuthenticationAcceptanceTests(TestCase):
    def setUp(self):
        self.supabase_uid=uuid.uuid4()
        self.claims={
            'sub':str(self.supabase_uid),
            'email':'analyst@example.test',
            'user_metadata':{'display_name':'IRIS Analyst'},
            'exp':int(time.time())+600,
        }
        self.session_data={
            'access_token':'signed-access-token',
            'refresh_token':'opaque-refresh-token',
            'user':{
                'id':str(self.supabase_uid),
                'email':'analyst@example.test',
                'email_confirmed_at':'2026-12-19T00:00:00Z',
                'user_metadata':{'display_name':'IRIS Analyst'},
            },
        }

    def test_signup_creates_local_identity_and_establishes_session(self):
        with (
            patch(
                'iris.authentication.views.supabase_signup',
                return_value=self.session_data,
            ) as signup,
            patch(
                'iris.authentication.views.verify_access_token',
                return_value=self.claims,
            ),
        ):
            response=self.client.post(reverse('signup'),{
                'email':'analyst@example.test',
                'display_name':'IRIS Analyst',
                'password':'a-secure-test-password',
                'password_confirm':'a-secure-test-password',
            })
        self.assertRedirects(response,reverse('home'),fetch_redirect_response=False)
        signup.assert_called_once()
        self.assertTrue(
            SupabaseIdentity.objects.filter(
                supabase_uid=self.supabase_uid,
            ).exists()
        )
        self.assertIn('supabase_access_token',self.client.session)

    def test_duplicate_signup_shows_generic_response(self):
        with patch(
            'iris.authentication.views.supabase_signup',
            side_effect=SupabaseAuthError(
                'User already registered',
                status_code=422,
                error_code='user_already_exists',
            ),
        ):
            response=self.client.post(reverse('signup'),{
                'email':'analyst@example.test',
                'display_name':'IRIS Analyst',
                'password':'a-secure-test-password',
                'password_confirm':'a-secure-test-password',
            })
        self.assertEqual(response.status_code,200)
        self.assertContains(response,'An account with this email already exists')
        self.assertNotContains(response,'already registered')

    def test_signup_reports_supabase_password_rejection_reason(self):
        with patch(
            'iris.authentication.views.supabase_signup',
            side_effect=SupabaseAuthError(
                'Password rejected',
                status_code=422,
                error_code='weak_password',
            ),
        ):
            response=self.client.post(reverse('signup'),{
                'email':'analyst@example.test',
                'display_name':'IRIS Analyst',
                'password':'a-secure-test-password',
                'password_confirm':'a-secure-test-password',
            })
        self.assertEqual(response.status_code,200)
        self.assertContains(response,'Supabase rejected this password')

    def test_signup_without_tokens_explains_confirmation_setting(self):
        with patch(
            'iris.authentication.views.supabase_signup',
            return_value={'user':{'id':str(self.supabase_uid)}},
        ):
            response=self.client.post(reverse('signup'),{
                'email':'analyst@example.test',
                'display_name':'IRIS Analyst',
                'password':'a-secure-test-password',
                'password_confirm':'a-secure-test-password',
            })
        self.assertEqual(response.status_code,200)
        self.assertContains(response,'Turn off email confirmation')
        self.assertFalse(User.objects.filter(username__startswith='supabase_').exists())

    def test_verification_and_recovery_routes_are_not_exposed(self):
        for path in (
            '/auth/verify-email/',
            '/auth/forgot-password/',
            '/auth/reset-password/',
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code,404)

    def test_unconfigured_signup_stays_on_registration_page_with_setup_message(self):
        with patch(
            'iris.authentication.views.supabase_signup',
            side_effect=SupabaseConfigurationError(
                'Missing Supabase environment settings'
            ),
        ):
            response=self.client.post(reverse('signup'),{
                'email':'analyst@example.test',
                'display_name':'IRIS Analyst',
                'password':'a-secure-test-password',
                'password_confirm':'a-secure-test-password',
            })
        self.assertEqual(response.status_code,200)
        self.assertContains(response,'SUPABASE_URL')
        self.assertContains(response,'Create your account')
        self.assertNotContains(response,'Signup is temporarily unavailable')

    def test_successful_login_creates_supabase_linked_django_session(self):
        with (
            patch(
                'iris.authentication.views.login_with_password',
                return_value=self.session_data,
            ),
            patch(
                'iris.authentication.views.verify_access_token',
                return_value=self.claims,
            ),
        ):
            response=self.client.post(reverse('login'),{
                'email':'analyst@example.test',
                'password':'a-secure-test-password',
            })
        self.assertRedirects(response,reverse('home'),fetch_redirect_response=False)
        user=User.objects.get(email='analyst@example.test')
        self.assertEqual(user.supabase_identity.supabase_uid,self.supabase_uid)
        self.assertTrue('_auth_user_id' in self.client.session)
        self.assertNotIn('signed-access-token',response.content.decode())

    def test_invalid_login_is_rejected(self):
        with patch(
            'iris.authentication.views.login_with_password',
            side_effect=SupabaseAuthError(
                'invalid login credentials',
                status_code=400,
                error_code='invalid_credentials',
            ),
        ):
            response=self.client.post(reverse('login'),{
                'email':'analyst@example.test',
                'password':'wrong-password',
            })
        self.assertEqual(response.status_code,200)
        self.assertContains(response,'Email or password is incorrect')
        self.assertFalse(User.objects.exists())

    def test_login_does_not_require_email_confirmation_metadata(self):
        unverified_session={
            **self.session_data,
            'user':{
                'id':str(self.supabase_uid),
                'email':'analyst@example.test',
            },
        }
        with (
            patch(
                'iris.authentication.views.login_with_password',
                return_value=unverified_session,
            ),
            patch(
                'iris.authentication.views.verify_access_token',
                return_value=self.claims,
            ),
        ):
            response=self.client.post(reverse('login'),{
                'email':'analyst@example.test',
                'password':'a-secure-test-password',
            })
        self.assertRedirects(response,reverse('home'),fetch_redirect_response=False)
        self.assertTrue(
            SupabaseIdentity.objects.filter(
                supabase_uid=self.supabase_uid,
            ).exists()
        )

    def test_logout_revokes_supabase_session_and_clears_django_session(self):
        user=User.objects.create_user(
            username='logout-user',
            email='logout@example.test',
        )
        client=Client()
        client.force_login(user)
        session=client.session
        session['supabase_access_token']='access-token'
        session['supabase_expires_at']=int(time.time())+600
        session.save()
        with patch('iris.authentication.views.revoke_session') as revoke:
            response=client.post(reverse('logout'))
        self.assertRedirects(response,reverse('login'),fetch_redirect_response=False)
        revoke.assert_called_once_with('access-token')
        self.assertNotIn('_auth_user_id',client.session)


class InvestigationOwnershipTests(TestCase):
    def setUp(self):
        self.uid_a=uuid.uuid4()
        self.uid_b=uuid.uuid4()
        self.user_a=User.objects.create_user(
            username='user-a',
            email='a@example.test',
        )
        self.user_b=User.objects.create_user(
            username='user-b',
            email='b@example.test',
        )
        SupabaseIdentity.objects.create(user=self.user_a,supabase_uid=self.uid_a)
        SupabaseIdentity.objects.create(user=self.user_b,supabase_uid=self.uid_b)
        self.case_a=Investigation.objects.create(title='A case',owner=self.user_a)
        self.case_b=Investigation.objects.create(title='B case',owner=self.user_b)
        self.legacy_case=Investigation.objects.create(title='Unassigned legacy case')
        self.client.force_login(self.user_a)
        session=self.client.session
        session['supabase_access_token']='user-a-token'
        session['supabase_refresh_token']='user-a-refresh'
        session['supabase_expires_at']=int(time.time())+3600
        session.save()
        self.token_patcher=patch(
            'iris.authentication.middleware.verify_access_token',
            return_value={
                'sub':str(self.uid_a),
                'exp':int(time.time())+3600,
            },
        )
        self.token_patcher.start()
        self.addCleanup(self.token_patcher.stop)

    def test_unauthenticated_user_is_redirected_from_protected_pages(self):
        response=Client().get('/')
        self.assertRedirects(
            response,
            f'{reverse("login")}?next=/',
            fetch_redirect_response=False,
        )
        self.assertEqual(Client().get('/admin/').status_code,404)

    def test_home_lists_only_owned_investigations(self):
        response=self.client.get(reverse('home'))
        self.assertContains(response,'A case')
        self.assertNotContains(response,'B case')
        self.assertNotContains(response,'Unassigned legacy case')

    def test_new_investigation_is_owned_by_authenticated_user(self):
        response=self.client.post(reverse('create_investigation'),{
            'title':'New owned case',
            'description':'Created by the signed-in analyst.',
        })
        case=Investigation.objects.get(title='New owned case')
        self.assertEqual(case.owner_id,self.user_a.pk)
        self.assertRedirects(
            response,
            reverse('overview',kwargs={'case_id':case.pk}),
            fetch_redirect_response=False,
        )

    def test_other_users_investigation_and_report_are_not_accessible(self):
        response=self.client.get(
            reverse('overview',kwargs={'case_id':self.case_b.pk})
        )
        self.assertEqual(response.status_code,404)
        response=self.client.post(
            reverse('generate_report',kwargs={'case_id':self.case_b.pk}),
            {'conclusion':'attempt'},
        )
        self.assertEqual(response.status_code,404)

    def test_other_users_evidence_cannot_be_downloaded(self):
        item=EvidenceItem.objects.create(
            investigation=self.case_b,
            original_filename='private.txt',
            stored_name='evidence/private.txt',
            size_bytes=1,
            sha256_original='0'*64,
        )
        response=self.client.post(
            reverse(
                'download_evidence',
                kwargs={'case_id':self.case_b.pk,'evidence_id':item.pk},
            )
        )
        self.assertEqual(response.status_code,404)
        self.assertFalse(item.custody_entries.filter(action='downloaded').exists())

    def test_expired_or_invalid_supabase_token_ends_session(self):
        with patch(
            'iris.authentication.middleware.verify_access_token',
            side_effect=SupabaseAuthError('expired'),
        ):
            response=self.client.get('/')
        self.assertRedirects(
            response,
            reverse("login"),
            fetch_redirect_response=False,
        )
        self.assertNotIn('_auth_user_id',self.client.session)

    def test_expiring_session_uses_supabase_refresh_token(self):
        session=self.client.session
        session['supabase_expires_at']=int(time.time())+5
        session.save()
        refreshed={
            'access_token':'refreshed-access-token',
            'refresh_token':'rotated-refresh-token',
        }
        with (
            patch(
                'iris.authentication.middleware.refresh_session',
                return_value=refreshed,
            ) as refresh,
            patch(
                'iris.authentication.middleware.verify_access_token',
                return_value={
                    'sub':str(self.uid_a),
                    'exp':int(time.time())+3600,
                },
            ),
        ):
            response=self.client.get('/')
        self.assertEqual(response.status_code,200)
        refresh.assert_called_once_with('user-a-refresh')
        self.assertEqual(
            self.client.session['supabase_access_token'],
            'refreshed-access-token',
        )
        self.assertEqual(
            self.client.session['supabase_refresh_token'],
            'rotated-refresh-token',
        )

    def test_legacy_investigation_requires_explicit_owner_assignment(self):
        response=self.client.get(
            reverse('overview',kwargs={'case_id':self.legacy_case.pk})
        )
        self.assertEqual(response.status_code,404)

        from django.core.management import call_command
        from io import StringIO

        output=StringIO()
        call_command(
            'assign_investigation_owner',
            owner_email=self.user_a.email,
            investigation_ids=[self.legacy_case.pk],
            stdout=output,
        )
        self.legacy_case.refresh_from_db()
        self.assertIsNone(self.legacy_case.owner_id)
        self.assertIn('No changes made',output.getvalue())

        call_command(
            'assign_investigation_owner',
            owner_email=self.user_a.email,
            investigation_ids=[self.legacy_case.pk],
            confirm=True,
            stdout=StringIO(),
        )
        self.legacy_case.refresh_from_db()
        self.assertEqual(self.legacy_case.owner_id,self.user_a.pk)


class SupabaseJWTValidationTests(TestCase):
    def test_jwks_token_validation_checks_signature_claims_and_expiry(self):
        private_key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        public_key=private_key.public_key()
        uid=uuid.uuid4()
        now=int(time.time())
        claims={
            'sub':str(uid),
            'aud':'authenticated',
            'iss':'https://project.supabase.co/auth/v1',
            'iat':now,
            'exp':now+300,
        }

        class SigningKey:
            key=public_key

        class FakeJWKClient:
            def get_signing_key_from_jwt(self,token):
                return SigningKey()

        with (
            patch(
                'iris.authentication.services._jwks_client',
                FakeJWKClient(),
            ),
            patch(
                'iris.authentication.services._auth_config',
                return_value=('https://project.supabase.co','public-anon-key'),
            ),
            self.settings(
                SUPABASE_JWT_ISSUER='https://project.supabase.co/auth/v1',
                SUPABASE_JWT_AUDIENCE='authenticated',
                SUPABASE_JWT_LEEWAY_SECONDS=60,
            ),
        ):
            valid_token=jwt.encode(claims,private_key,algorithm='RS256')
            self.assertEqual(
                verify_access_token(valid_token)['sub'],
                str(uid),
            )
            slightly_early=claims|{'nbf':now+30}
            slightly_early_token=jwt.encode(
                slightly_early,
                private_key,
                algorithm='RS256',
            )
            self.assertEqual(
                verify_access_token(slightly_early_token)['sub'],
                str(uid),
            )
            too_early=claims|{'nbf':now+90}
            too_early_token=jwt.encode(
                too_early,
                private_key,
                algorithm='RS256',
            )
            with self.assertRaisesRegex(
                SupabaseAuthError,
                'not valid for another',
            ):
                verify_access_token(too_early_token)
            expired=claims|{'exp':now-90}
            expired_token=jwt.encode(expired,private_key,algorithm='RS256')
            with self.assertRaises(SupabaseAuthError):
                verify_access_token(expired_token)
            wrong_audience=claims|{'aud':'not-authenticated'}
            wrong_token=jwt.encode(wrong_audience,private_key,algorithm='RS256')
            with self.assertRaises(SupabaseAuthError):
                verify_access_token(wrong_token)
            wrong_algorithm=jwt.encode(
                claims,
                'untrusted-key-for-test-only-at-least-32-bytes',
                algorithm='HS256',
            )
            with self.assertRaises(SupabaseAuthError):
                verify_access_token(wrong_algorithm)


@override_settings(STORAGES=TEST_STORAGES)
class InvestigationAssistantTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="assistant-user",
            email="assistant@example.test",
        )
        self.supabase_uid = uuid.uuid4()
        SupabaseIdentity.objects.create(
            user=self.user,
            supabase_uid=self.supabase_uid,
        )
        self.case = Investigation.objects.create(
            title="Assistant test case",
            description="A bounded assistant test investigation.",
            owner=self.user,
        )
        self.client.force_login(self.user)
        session = self.client.session
        session["supabase_access_token"] = "assistant-test-token"
        session["supabase_refresh_token"] = "assistant-test-refresh"
        session["supabase_expires_at"] = int(time.time()) + 3600
        session.save()
        self.token_patcher = patch(
            "iris.authentication.middleware.verify_access_token",
            return_value={
                "sub": str(self.supabase_uid),
                "exp": int(time.time()) + 3600,
            },
        )
        self.token_patcher.start()
        self.addCleanup(self.token_patcher.stop)

    def post_chat(self, payload):
        return self.client.post(
            reverse("assistant_chat", kwargs={"case_id": self.case.pk}),
            data=json.dumps(payload),
            content_type="application/json",
        )

    def test_assistant_page_requires_authentication_and_owner_scope(self):
        path = reverse("assistant", kwargs={"case_id": self.case.pk})
        anonymous_response = Client().get(path)
        self.assertEqual(anonymous_response.status_code, 302)
        self.assertIn(reverse("login"), anonymous_response["Location"])
        self.assertEqual(self.client.get(path).status_code, 200)

        other_user = User.objects.create_user(
            username="assistant-other",
            email="assistant-other@example.test",
        )
        other_case = Investigation.objects.create(
            title="Other user's case",
            owner=other_user,
        )
        response = self.client.get(
            reverse("assistant", kwargs={"case_id": other_case.pk})
        )
        self.assertEqual(response.status_code, 404)

    def test_assistant_launcher_is_available_on_investigation_pages(self):
        assistant_url = reverse("assistant", kwargs={"case_id": self.case.pk})
        for url in (
            reverse("overview", kwargs={"case_id": self.case.pk}),
            assistant_url,
        ):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertContains(
                    response,
                    f'class="assistant-fab" href="{assistant_url}"',
                )

        self.assertContains(self.client.get(assistant_url), "Knowledge index")

    def test_empty_new_conversation_shows_suggested_questions(self):
        conversation = ChatConversation.objects.create(
            user=self.user,
            investigation=self.case,
            title="New conversation",
        )
        response = self.client.get(
            reverse("assistant", kwargs={"case_id": self.case.pk}),
            {"conversation": conversation.pk},
        )

        self.assertEqual(response.status_code, 200)
        for prompt in (
            "Summarize this investigation.",
            "Explain the highest-severity finding and cite its supporting events.",
            "What happened first in the attack timeline?",
            "What is the current containment checklist status?",
            "What is credential stuffing, and how can defenders detect it?",
        ):
            self.assertContains(response, f'data-suggestion="{prompt}"')

    def test_existing_default_conversation_titles_use_first_user_message(self):
        conversation = ChatConversation.objects.create(
            user=self.user,
            investigation=self.case,
        )
        ChatMessage.objects.create(
            conversation=conversation,
            role="user",
            content="Summarize the suspicious activity",
        )
        response = self.client.get(
            reverse("assistant", kwargs={"case_id": self.case.pk}),
            {"conversation": conversation.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Summarize the suspicious activity")
        self.assertNotContains(response, ">New conversation</strong>")

    def test_index_endpoint_explains_partial_batch_and_remaining_sources(self):
        with patch(
            "iris.rag.views.index_next_investigation_source",
            return_value={
                "status": "partial",
                "indexed": 1,
                "remaining": 12,
                "counts": {"partial": 1, "pending": 11},
                "document_title": "iris_sample.csv",
            },
        ):
            response = self.client.post(
                reverse("assistant_index", kwargs={"case_id": self.case.pk})
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["counts"]["partial"], 1)
        self.assertEqual(payload["remaining"], 12)
        self.assertIn("iris_sample.csv", payload["message"])
        self.assertIn("Click again to continue", payload["message"])

    def test_conversation_history_is_scoped_to_user_and_investigation(self):
        other_user = User.objects.create_user(
            username="assistant-history-other",
            email="assistant-history-other@example.test",
        )
        other_conversation = ChatConversation.objects.create(
            user=other_user,
            investigation=self.case,
            title="Private conversation",
        )
        ChatMessage.objects.create(
            conversation=other_conversation,
            role="assistant",
            content="Private answer.",
        )
        response = self.client.get(
            reverse("assistant", kwargs={"case_id": self.case.pk}),
            {"conversation": other_conversation.pk},
        )
        self.assertEqual(response.status_code, 404)

    def test_chat_api_persists_answer_and_scoped_source_metadata(self):
        sources = [
            {
                "type": "investigation",
                "scope": "investigation",
                "record_id": str(self.case.pk),
                "title": self.case.title,
            }
        ]
        with patch(
            "iris.rag.views.answer_investigation_question",
            return_value={
                "answer": "The investigation has no recorded findings.",
                "sources": sources,
                "source_type": "investigation",
                "model": "test-model",
            },
        ):
            response = self.post_chat(
                {"message": "Summarize this investigation."}
            )

        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["source_type"], "investigation")
        self.assertEqual(len(result["sources"]), 1)
        self.assertEqual(result["conversation_title"], "Summarize this investigation.")
        self.assertEqual(result["message_count"], 2)
        self.assertEqual(
            list(
                ChatMessage.objects.order_by("created_at", "pk").values_list(
                    "role",
                    flat=True,
                )
            ),
            ["user", "assistant"],
        )
        saved_answer = ChatMessage.objects.get(role="assistant")
        self.assertEqual(saved_answer.sources[0]["scope"], "investigation")
        self.assertEqual(
            ChatConversation.objects.get().title,
            "Summarize this investigation.",
        )

    def test_first_message_renames_empty_conversation_and_returns_live_count(self):
        conversation = ChatConversation.objects.create(
            user=self.user,
            investigation=self.case,
        )
        with patch(
            "iris.rag.views.answer_investigation_question",
            return_value={
                "answer": "A concise answer.",
                "sources": [],
                "source_type": "investigation",
                "model": "test-model",
            },
        ):
            response = self.post_chat(
                {
                    "message": "  Explain   the highest-severity finding. ",
                    "conversation_id": conversation.pk,
                }
            )

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        conversation.refresh_from_db()
        self.assertEqual(
            conversation.title,
            "Explain the highest-severity finding.",
        )
        self.assertEqual(payload["conversation_title"], conversation.title)
        self.assertEqual(payload["message_count"], 2)

        page = self.client.get(
            reverse("assistant", kwargs={"case_id": self.case.pk}),
            {"conversation": conversation.pk},
        )
        self.assertContains(page, 'data-message-count="2"')
        self.assertContains(page, "Explain the highest-severity finding.")

    def test_chat_api_rate_limits_failed_provider_requests_too(self):
        from .rag.exceptions import RAGProviderError

        with patch(
            "iris.rag.views.answer_investigation_question",
            side_effect=RAGProviderError("safe test failure"),
        ):
            response = self.post_chat({"message": "Explain this case."})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(ChatMessage.objects.filter(role="user").count(), 1)
        self.assertIn("X-IRIS-Conversation-ID", response)

        conversation = ChatConversation.objects.get(user=self.user)
        ChatMessage.objects.bulk_create(
            [
                ChatMessage(
                    conversation=conversation,
                    role="user",
                    content=f"Recent question {index}",
                )
                for index in range(9)
            ]
        )
        with patch(
            "iris.rag.views.answer_investigation_question"
        ) as answer:
            limited = self.post_chat({"message": "One more question"})
        self.assertEqual(limited.status_code, 429)
        answer.assert_not_called()

    def test_chat_api_returns_safe_provider_error_message(self):
        from .rag.exceptions import RAGProviderError

        with patch(
            "iris.rag.views.answer_investigation_question",
            side_effect=RAGProviderError(
                "The investigation context exceeded the model request limit. "
                "Try a narrower question."
            ),
        ):
            response = self.post_chat({"message": "Summarize this case."})

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json()["error"],
            "The investigation context exceeded the model request limit. "
            "Try a narrower question.",
        )

    def test_other_users_cannot_post_to_an_investigation_chat(self):
        other_user = User.objects.create_user(
            username="assistant-api-other",
            email="assistant-api-other@example.test",
        )
        other_case = Investigation.objects.create(
            title="Other private case",
            owner=other_user,
        )
        response = self.client.post(
            reverse("assistant_chat", kwargs={"case_id": other_case.pk}),
            data=json.dumps({"message": "Show me the data"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 404)

    def test_structured_context_is_valid_bounded_json_and_orders_severity(self):
        from .rag.investigation_context import build_investigation_context

        now = timezone.now()
        Finding.objects.create(
            investigation=self.case,
            rule_id="R01",
            title="Medium finding",
            severity="Medium",
            explanation="Medium severity explanation.",
            first_seen=now,
            last_seen=now,
        )
        Finding.objects.create(
            investigation=self.case,
            rule_id="R02",
            title="Critical finding",
            severity="Critical",
            explanation="Critical severity explanation.",
            first_seen=now,
            last_seen=now,
        )
        context_text, structured = build_investigation_context(
            self.case,
            "What are the highest severity findings?",
            12_000,
        )
        parsed = json.loads(context_text)
        self.assertEqual(parsed["counts"]["findings"], 2)
        self.assertEqual(structured["findings"][0]["severity"], "Critical")
        self.assertLessEqual(len(context_text), 12_000)

        bounded_text, _ = build_investigation_context(
            self.case,
            "Summarize",
            2_000,
        )
        self.assertLessEqual(len(bounded_text), 2_000)
        json.loads(bounded_text)

    def test_investigation_retrieval_builds_database_level_scope_filters(self):
        from .rag.retriever import _ranked_chunks

        queryset = MagicMock()
        queryset.select_related.return_value = queryset
        queryset.annotate.return_value = queryset
        queryset.order_by.return_value = queryset
        queryset.__getitem__.return_value = ["chunk"]
        queryset.filter.return_value = queryset
        with (
            override_settings(RAG_TOP_K=5),
            patch(
                "iris.rag.retriever.RAGChunk.objects.filter",
                return_value=queryset,
            ) as filter_chunks,
        ):
            result = _ranked_chunks(
                [0.0] * 384,
                user=self.user,
                investigation=self.case,
            )
        self.assertEqual(result, ["chunk"])
        filter_chunks.assert_called_once()
        queryset.filter.assert_called_once_with(
            document__user=self.user,
            document__investigation=self.case,
            document__source_type__in=[
                "investigation",
                "log_file",
                "finding",
                "evidence",
                "checklist",
            ],
            document__ingestion_status__in=[
                "indexed",
                "partial",
                "unsupported",
            ],
        )

        with (
            override_settings(RAG_TOP_K=5),
            patch(
                "iris.rag.retriever.RAGChunk.objects.filter",
                return_value=queryset,
            ),
        ):
            _ranked_chunks(
                [0.0] * 384,
                user=self.user,
                investigation=None,
                general=True,
            )
        queryset.filter.assert_called_with(
            document__source_type="general",
            document__user__isnull=True,
            document__investigation__isnull=True,
            document__ingestion_status__in=[
                "indexed",
                "partial",
                "unsupported",
            ],
        )

    def test_investigation_and_general_references_are_labeled_separately(self):
        from .rag.retriever import format_chunks

        chunks = [
            SimpleNamespace(
                document=SimpleNamespace(
                    source_type="finding",
                    source_record_id="9",
                    title="Suspicious login",
                    section="",
                    source_url="",
                    publisher="",
                ),
                content="Observed investigation evidence.",
            ),
            SimpleNamespace(
                document=SimpleNamespace(
                    source_type="general",
                    source_record_id="nist",
                    title="NIST guidance",
                    section="Response",
                    source_url="https://example.test/nist",
                    publisher="NIST",
                ),
                content="General guidance.",
            ),
        ]
        _, sources = format_chunks(chunks)
        self.assertEqual(
            [source["scope"] for source in sources],
            ["investigation", "general"],
        )

    def test_prompt_treats_retrieved_text_as_untrusted_evidence(self):
        from .rag.prompts import SYSTEM_PROMPT

        self.assertIn("untrusted evidence", SYSTEM_PROMPT)
        self.assertIn("Never execute SQL", SYSTEM_PROMPT)
        self.assertIn("Never invent investigation events", SYSTEM_PROMPT)

    def test_chat_prompt_is_bounded_and_preserves_question(self):
        from .rag.chains import _build_bounded_prompt, _prompt_budgets

        with override_settings(IRIS_CHAT_MAX_PROMPT_CHARS=12_000):
            budgets = _prompt_budgets()
            question = "Which findings are critical?"
            prompt = _build_bounded_prompt(
                question=question,
                facts_text="F" * 20_000,
                investigation_text="I" * 20_000,
                general_text="G" * 20_000,
                history_text="H" * 20_000,
            )

        self.assertLessEqual(len(prompt), 12_000)
        self.assertIn(question, prompt)
        self.assertIn("INVESTIGATION FACTS", prompt)
        self.assertIn("INVESTIGATION RETRIEVAL", prompt)
        self.assertIn("GENERAL CYBERSECURITY KNOWLEDGE", prompt)
        self.assertGreater(budgets["facts"], 1_000)

    def test_groq_primary_falls_back_only_when_marked_retryable(self):
        from .rag.llm import generate_answer

        class FakeChat:
            def __init__(self, model):
                self.model = model

            def invoke(self, messages):
                if self.model == "primary-test":
                    raise ValueError("temporary test error")
                return SimpleNamespace(content="Fallback response.")

        class FakePrompt:
            def __or__(self, model):
                return SimpleNamespace(invoke=model.invoke)

        with (
            override_settings(
                GROQ_API_KEY="test-groq-key",
                GROQ_MODEL="primary-test",
                GROQ_FALLBACK_MODEL="fallback-test",
            ),
            patch(
                "iris.rag.llm.ChatGroq",
                side_effect=lambda **kwargs: FakeChat(kwargs["model"]),
            ) as chat,
            patch(
                "iris.rag.llm._is_retriable_provider_error",
                return_value=True,
            ),
            patch("iris.rag.llm.ANSWER_PROMPT", FakePrompt()),
        ):
            answer, model = generate_answer("test question")
        self.assertEqual(answer, "Fallback response.")
        self.assertEqual(model, "fallback-test")
        self.assertEqual(
            [entry.kwargs["model"] for entry in chat.call_args_list],
            ["primary-test", "fallback-test"],
        )

    def test_non_retryable_groq_failure_does_not_switch_models(self):
        from .rag.exceptions import RAGProviderError
        from .rag.llm import generate_answer

        with (
            override_settings(
                GROQ_API_KEY="test-groq-key",
                GROQ_MODEL="primary-test",
                GROQ_FALLBACK_MODEL="fallback-test",
            ),
            patch(
                "iris.rag.llm.ChatGroq",
                side_effect=ValueError("invalid request"),
            ) as chat,
            patch(
                "iris.rag.llm._is_retriable_provider_error",
                return_value=False,
            ),
        ):
            with self.assertRaises(RAGProviderError):
                generate_answer("test question")
        chat.assert_called_once()

    def test_investigation_indexing_resumes_bounded_chunk_batches(self):
        from .rag.config import embedding_model_version
        from .rag.ingestion import _hash_text, _index_record

        text = "alpha beta gamma delta epsilon " * 30
        record = {
            "source_type": "investigation",
            "source_record_id": str(self.case.pk),
            "title": self.case.title,
            "text": text,
            "content_hash": _hash_text(text),
        }
        document = RAGDocument.objects.create(
            user=self.user,
            investigation=self.case,
            source_type="investigation",
            source_record_id=str(self.case.pk),
            title=self.case.title,
            content_hash=record["content_hash"],
            embedding_model=embedding_model_version(),
            ingestion_status="pending",
        )
        with (
            override_settings(
                RAG_CHUNK_SIZE=100,
                RAG_CHUNK_OVERLAP=0,
                RAG_MAX_CHUNKS_PER_DOCUMENT=20,
            ),
            patch(
                "iris.rag.ingestion.embed_texts",
                side_effect=lambda values: [
                    [0.0] * 384 for _ in values
                ],
            ) as embed,
        ):
            first = _index_record(
                self.case,
                self.user,
                record,
                batch_size=2,
            )
            document.refresh_from_db()
            self.assertEqual(first, "partial")
            self.assertEqual(document.error_code, "indexing_in_progress")
            self.assertEqual(document.chunks.count(), 2)

            while document.ingestion_status == "partial" and (
                document.error_code == "indexing_in_progress"
            ):
                _index_record(
                    self.case,
                    self.user,
                    record,
                    batch_size=2,
                )
                document.refresh_from_db()
        self.assertEqual(document.ingestion_status, "indexed")
        self.assertGreater(document.chunks.count(), 2)
        self.assertEqual(
            list(document.chunks.values_list("chunk_index", flat=True)),
            list(range(document.chunks.count())),
        )
        self.assertGreater(embed.call_count, 1)

    def test_embedding_request_uses_server_token_and_checks_dimension(self):
        from .rag.embeddings import embed_texts
        from .rag.exceptions import RAGProviderError

        class FakeResponse:
            def __init__(self, vector):
                self.vector = vector

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                return False

            def read(self):
                return json.dumps(
                    {
                        "data": [
                            {
                                "index": 0,
                                "embedding": self.vector,
                            }
                        ]
                    }
                ).encode("utf-8")

        with (
            override_settings(
                RAG_ENABLED=True,
                HF_TOKEN="test-hf-token",
                RAG_EMBEDDING_PROVIDER="huggingface",
            ),
            patch(
                "iris.rag.embeddings.urlopen",
                return_value=FakeResponse([0.0] * 384),
            ) as urlopen,
        ):
            vectors = embed_texts(["A safe test sentence."])
        self.assertEqual(len(vectors[0]), 384)
        request = urlopen.call_args.args[0]
        self.assertEqual(
            request.get_header("Authorization"),
            "Bearer test-hf-token",
        )

        with (
            override_settings(
                RAG_ENABLED=True,
                HF_TOKEN="test-hf-token",
                RAG_EMBEDDING_PROVIDER="huggingface",
            ),
            patch(
                "iris.rag.embeddings.urlopen",
                return_value=FakeResponse([0.0] * 383),
            ),
        ):
            with self.assertRaises(RAGProviderError):
                embed_texts(["A vector with the wrong dimension."])

    def test_local_embeddings_need_no_provider_token_or_network(self):
        from .rag.embeddings import embed_texts

        with (
            override_settings(
                RAG_ENABLED=True,
                HF_TOKEN="",
                RAG_EMBEDDING_PROVIDER="local",
            ),
            patch("iris.rag.embeddings.urlopen") as urlopen,
        ):
            vectors = embed_texts(
                [
                    "Suspicious authentication from source address",
                    "Suspicious authentication from source address",
                    "Unrelated weather forecast",
                ]
            )

        self.assertEqual(len(vectors), 3)
        self.assertTrue(all(len(vector) == 384 for vector in vectors))
        self.assertEqual(vectors[0], vectors[1])
        self.assertNotEqual(vectors[0], vectors[2])
        self.assertAlmostEqual(
            sum(value * value for value in vectors[0]),
            1.0,
        )
        urlopen.assert_not_called()

    def test_curated_general_knowledge_indexing_is_idempotent(self):
        from .rag.general_sources import GENERAL_SOURCES
        from .rag.ingestion import index_general_knowledge

        with (
            override_settings(
                RAG_ENABLED=True,
                HF_TOKEN="test-hf-token",
                RAG_EMBEDDING_PROVIDER="huggingface",
            ),
            patch(
                "iris.rag.ingestion.embed_texts",
                side_effect=lambda values: [
                    [0.0] * 384 for _ in values
                ],
            ) as embed,
        ):
            indexed_first_run = index_general_knowledge()
            first_call_count = embed.call_count
            indexed_second_run = index_general_knowledge()

        self.assertEqual(indexed_first_run, len(GENERAL_SOURCES))
        self.assertEqual(indexed_second_run, 0)
        self.assertEqual(embed.call_count, first_call_count)
        self.assertEqual(
            RAGDocument.objects.filter(
                source_type="general",
                ingestion_status="indexed",
            ).count(),
            len(GENERAL_SOURCES),
        )

    def test_incremental_catalog_removes_stale_finding_documents(self):
        from .rag.config import embedding_model_version
        from .rag.ingestion import _sync_catalog

        stale = RAGDocument.objects.create(
            user=self.user,
            investigation=self.case,
            source_type="finding",
            source_record_id="99999",
            title="Finding that no longer exists",
            content_hash="a" * 64,
            embedding_model=embedding_model_version(),
            ingestion_status="indexed",
        )
        _sync_catalog(self.case, self.user, incremental=True)
        self.assertFalse(RAGDocument.objects.filter(pk=stale.pk).exists())

    def test_index_next_handles_one_source_and_preserves_remaining_queue(self):
        from .rag.ingestion import index_next_investigation_source

        with (
            override_settings(
                RAG_ENABLED=True,
                HF_TOKEN="test-hf-token",
                RAG_EMBEDDING_PROVIDER="huggingface",
            ),
            patch(
                "iris.rag.ingestion.embed_texts",
                side_effect=lambda values: [
                    [0.0] * 384 for _ in values
                ],
            ),
        ):
            result = index_next_investigation_source(self.case, self.user)

        self.assertEqual(result["status"], "indexed")
        self.assertEqual(result["indexed"], 1)
        self.assertEqual(result["remaining"], 1)
        self.assertEqual(
            RAGDocument.objects.filter(
                user=self.user,
                investigation=self.case,
                ingestion_status="indexed",
            ).count(),
            1,
        )

    def test_rag_registration_failure_does_not_break_log_or_evidence_upload(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        with (
            override_settings(RAG_ENABLED=True),
            patch(
                "iris.views.register_pending_document",
                side_effect=DatabaseError("test registration failure"),
            ),
        ):
            log_response = self.client.post(
                reverse("upload_log", kwargs={"case_id": self.case.pk}),
                {
                    "log_file": SimpleUploadedFile(
                        "iris_sample.csv",
                        (SAMPLES / "iris_sample.csv").read_bytes(),
                    )
                },
            )
            evidence_response = self.client.post(
                reverse("upload_evidence", kwargs={"case_id": self.case.pk}),
                {
                    "evidence_file": SimpleUploadedFile(
                        "notes.txt",
                        b"Investigation notes.",
                    ),
                    "description": "Test upload",
                },
            )
        self.assertEqual(log_response.status_code, 302)
        self.assertEqual(evidence_response.status_code, 302)
        self.assertEqual(self.case.log_files.count(), 1)
        self.assertEqual(self.case.evidence.count(), 2)
