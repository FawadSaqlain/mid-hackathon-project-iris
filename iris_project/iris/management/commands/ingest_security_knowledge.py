from django.core.management.base import BaseCommand, CommandError

from iris.rag.exceptions import RAGConfigurationError, RAGProviderError
from iris.rag.ingestion import index_general_knowledge


class Command(BaseCommand):
    help = "Index the curated MITRE, NIST, OWASP, and CISA security summaries."

    def handle(self, *args, **options):
        try:
            count = index_general_knowledge()
        except (RAGConfigurationError, RAGProviderError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(
            self.style.SUCCESS(
                f"General cybersecurity knowledge indexed or already current "
                f"({count} documents updated)."
            )
        )
