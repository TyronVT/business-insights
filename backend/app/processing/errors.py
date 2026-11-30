class Rejected(Exception):  # noqa: N818 - domain term, maps to status REJECTED
    """The file was read but cannot be accepted. The message is shown to the user."""


class ExtractionFailed(Exception):
    """The file cannot be read at all. The message is shown to the user."""
