from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth import get_user_model

from iris.models import Investigation
from iris.rag.exceptions import RAGConfigurationError, RAGIndexingError, RAGProviderError
from iris.rag.ingestion import index_investigation


class Command(BaseCommand):
    help = "Build the RAG semantic index for one explicitly selected investigation."

    def add_arguments(self, parser):
        parser.add_argument("--investigation-id", type=int, required=True)
        parser.add_argument(
            "--owner-email",
            required=True,
            help="Email of the Django account that owns the investigation.",
        )

    def handle(self, *args, **options):
        user_model = get_user_model()
        try:
            owner = user_model.objects.get(email__iexact=options["owner_email"])
        except user_model.DoesNotExist as exc:
            raise CommandError("No local account has that email address.") from exc
        try:
            investigation = Investigation.objects.get(
                pk=options["investigation_id"],
                owner=owner,
            )
        except Investigation.DoesNotExist as exc:
            raise CommandError(
                "The investigation does not exist or is not owned by that account."
            ) from exc
        try:
            count = index_investigation(investigation, owner)
        except (RAGConfigurationError, RAGIndexingError, RAGProviderError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(
            self.style.SUCCESS(
                f"Indexed or refreshed {count} investigation source documents."
            )
        )
