from django.shortcuts import get_object_or_404

from iris.models import ChatConversation, Investigation


def get_owned_investigation(user, case_id):
    return get_object_or_404(
        Investigation.objects.filter(owner=user),
        pk=case_id,
    )


def get_owned_conversation(user, investigation, conversation_id):
    return get_object_or_404(
        ChatConversation.objects.filter(
            user=user,
            investigation=investigation,
        ),
        pk=conversation_id,
    )
