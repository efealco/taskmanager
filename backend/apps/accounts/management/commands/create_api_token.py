from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import ApiToken


class Command(BaseCommand):
    help = "Issue an API token for a user (used by the MCP server). The raw token is printed once."

    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument("--name", default="mcp", help="Label for the token.")

    def handle(self, *args, **options):
        User = get_user_model()
        try:
            user = User.objects.get(email=options["email"])
        except User.DoesNotExist as exc:
            raise CommandError(f"No user with email {options['email']}") from exc
        _, raw = ApiToken.issue(user, options["name"])
        self.stdout.write(raw)
        self.stderr.write("Store this token now; it cannot be shown again.")
