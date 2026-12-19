from django.urls import path
from . import views
from .rag import views as rag_views
urlpatterns=[
 path('',views.home,name='home'),path('investigations/create/',views.create_investigation,name='create_investigation'),
 path('i/<int:case_id>/',views.overview,name='overview'),path('i/<int:case_id>/logs/',views.logs_page,name='logs'),path('i/<int:case_id>/logs/upload/',views.upload_log,name='upload_log'),path('i/<int:case_id>/logs/rerun/',views.rerun_analysis,name='rerun_analysis'),
 path('i/<int:case_id>/findings/<int:finding_id>/',views.finding_detail,name='finding_detail'),path('i/<int:case_id>/timeline/',views.timeline,name='timeline'),path('i/<int:case_id>/events/<int:event_id>/',views.event_detail,name='event_detail'),
 path('i/<int:case_id>/evidence/',views.evidence_list,name='evidence'),path('i/<int:case_id>/evidence/upload/',views.upload_evidence,name='upload_evidence'),path('i/<int:case_id>/evidence/<int:evidence_id>/',views.evidence_detail,name='evidence_detail'),path('i/<int:case_id>/evidence/<int:evidence_id>/verify/',views.verify_evidence,name='verify_evidence'),path('i/<int:case_id>/evidence/<int:evidence_id>/note/',views.add_custody_note,name='add_custody_note'),path('i/<int:case_id>/evidence/<int:evidence_id>/download/',views.download_evidence,name='download_evidence'),
 path('i/<int:case_id>/checklist/',views.checklist,name='checklist'),path('i/<int:case_id>/checklist/<int:item_id>/',views.update_checklist,name='update_checklist'),path('i/<int:case_id>/report/',views.report_page,name='report'),path('i/<int:case_id>/report/pdf/',views.generate_report,name='generate_report'),
 path('i/<int:case_id>/assistant/',rag_views.assistant_page,name='assistant'),path('i/<int:case_id>/assistant/new/',rag_views.new_conversation,name='assistant_new'),path('i/<int:case_id>/assistant/chat/',rag_views.chat_api,name='assistant_chat'),path('i/<int:case_id>/assistant/index/',rag_views.index_next_source,name='assistant_index'),
]
