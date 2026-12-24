"""Product rules shared by validation and services. The frontend mirrors these
in frontend/src/lib/config.ts, but only the values here are enforced."""

from datetime import timedelta

ROOM_NAME_MAX = 40
CODE_MIN_LENGTH = 4
CODE_MAX_LENGTH = 16
CODE_PATTERN = rf"^[a-z0-9]{{{CODE_MIN_LENGTH},{CODE_MAX_LENGTH}}}$"
# Generated codes avoid look-alike characters (0/o, 1/l/i) so they can be read aloud.
GENERATED_CODE_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
GENERATED_CODE_LENGTH = 8

PASSWORD_MIN = 4
PASSWORD_MAX = 64
SENDER_MAX = 40
TEXT_MAX = 100_000

# The only lifetimes a client may ask for. Nothing lives longer than 24 hours.
EXPIRY_CHOICES_SECONDS = frozenset(
    int(d.total_seconds())
    for d in (
        timedelta(minutes=5),
        timedelta(minutes=30),
        timedelta(hours=1),
        timedelta(hours=6),
        timedelta(hours=12),
        timedelta(hours=24),
    )
)

# Polls. Only the room's creator can make them; everyone can vote.
POLL_QUESTION_MAX = 200
POLL_OPTION_MAX = 80
POLL_OPTIONS_MIN = 2
POLL_OPTIONS_MAX = 10
