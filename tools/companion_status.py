"""Human-only output for the opt-in host companion, never protocol frames."""
import sys


def status(message, fallback=None, *, stream=None, end="\n", flush=False):
    """Keep Chinese on compatible terminals; avoid losing status on legacy pipes."""
    if stream is None:
        stream = sys.stdout
    text = message + end
    encoding = getattr(stream, "encoding", None)
    if encoding:
        try:
            text.encode(encoding, "strict")
        except UnicodeEncodeError:
            if fallback is not None:
                text = fallback + end
            # Preserve the exact remaining diagnostic, not a generic failure.
            text = text.encode(encoding, "backslashreplace").decode(encoding)
    stream.write(text)
    if flush:
        stream.flush()
