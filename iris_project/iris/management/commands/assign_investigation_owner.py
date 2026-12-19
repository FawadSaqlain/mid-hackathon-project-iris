from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from iris.models import Investigation


class Command(BaseCommand):
    help = (
        "Explicitly assign selected legacy investigations to a Supabase-linked "
        "Django account."
    )

    def add_arguments(self, parser):
        parser.add_argument("--owner-email", required=True)
        parser.add_argument(
            "--investigation-ids",
            required=True,
            nargs="+",
            type=int,
        )
        parser.add_argument(
            "--confirm",
            action="store_true",
            help="Apply assignments. Without this flag the command is a dry run.",
        )

    def handle(self, *args, **options):
        User = get_user_model()
        ids = options["investigation_ids"]
        if len(ids) != len(set(ids)):
            raise CommandError("Investigation IDs must not be repeated.")
        if not options["confirm"]:
            owner = self._find_owner(User.objects, options["owner_email"])
            cases = self._get_unassigned_candidates(ids)
            self.stdout.write(
                f"Would assign {len(cases)} investigation(s) to "
                f"{owner.email or owner.username}."
            )
            self.stdout.write("No changes made. Re-run with --confirm to apply.")
            return

        with transaction.atomic():
            owner = self._find_owner(
                User.objects.select_for_update(),
                options["owner_email"],
            )
            cases = self._get_unassigned_candidates(
                ids,
                lock=True,
            )
            updated = Investigation.objects.filter(
                pk__in=[case.pk for case in cases],
                owner__isnull=True,
            ).update(owner=owner)
            if updated != len(cases):
                raise CommandError(
                    "Ownership changed during assignment; no updates were applied."
                )
        self.stdout.write(
            f"Assigning {len(cases)} investigation(s) to "
            f"{owner.email or owner.username}."
        )
        self.stdout.write(self.style.SUCCESS(f"Assigned {updated} investigation(s)."))

    @staticmethod
    def _find_owner(users, email):
        owner = (
            users.filter(email__iexact=email)
            .filter(supabase_identity__isnull=False)
            .first()
        )
        if owner is None:
            raise CommandError(
                "No Supabase-linked account exists for the supplied email."
            )
        return owner

    @staticmethod
    def _get_unassigned_candidates(ids, lock=False):
        queryset = Investigation.objects.filter(pk__in=ids).order_by("pk")
        if lock:
            queryset = queryset.select_for_update()
        cases = list(queryset)
        found_ids = {case.pk for case in cases}
        missing_ids = sorted(set(ids) - found_ids)
        if missing_ids:
            raise CommandError(
                "Unknown investigation ID(s): "
                + ", ".join(str(value) for value in missing_ids)
            )
        already_owned = [
            case.pk
            for case in cases
            if case.owner_id is not None
        ]
        if already_owned:
            raise CommandError(
                "Refusing to overwrite existing owner(s) for investigation ID(s): "
                + ", ".join(str(value) for value in already_owned)
            )
        return cases
