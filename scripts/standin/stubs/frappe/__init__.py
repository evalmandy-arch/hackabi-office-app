"""TEST-ONLY minimal frappe stub so raven can be imported in the CI stand-in image."""

__version__ = "16.64.0"


def whitelist(*args, **kwargs):
    def decorator(fn):
        return fn

    return decorator


class _Empty:
    pass


request = _Empty()
response = _Empty()
db = _Empty()
