"""Generate VAPID EC P-256 keys for optional Web Push notifications."""

from cryptography.hazmat.primitives import serialization
from django.core.management.base import BaseCommand
from py_vapid import Vapid
from py_vapid.utils import b64urlencode


class Command(BaseCommand):
    help = "Generate a VAPID public/private keypair formatted for .env configuration."

    def handle(self, *args, **options):
        vapid = Vapid()
        vapid.generate_keys()

        public_bytes = vapid.public_key.public_bytes(
            serialization.Encoding.X962,
            serialization.PublicFormat.UncompressedPoint,
        )
        private_bytes = vapid.private_key.private_numbers().private_value.to_bytes(
            32,
            "big",
        )
        public_key = b64urlencode(public_bytes)
        private_key = b64urlencode(private_bytes)

        self.stdout.write("# Add these values to your .env file (keep VAPID_PRIVATE_KEY secret):")
        self.stdout.write(f"VAPID_PUBLIC_KEY={public_key}")
        self.stdout.write(f"VAPID_PRIVATE_KEY={private_key}")
        self.stdout.write("VAPID_SUBJECT=mailto:admin@example.com")
