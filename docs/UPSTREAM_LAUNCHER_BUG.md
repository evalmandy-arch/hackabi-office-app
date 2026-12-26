# Upstream bug: Flow launcher crashes when a response is None

Found while building the two-site OAuth test on stock Frappe `v16.64.0`
(`d5559331`). It is not our code, and it is still present in `v16.67.1`.

## Where

`frappe/flow/launcher.py`, the `after_request` hook:

```python
def add_to_page(request=None, response=None):
	if (
		request.method != "GET"
		or response.status_code != 200
		...
```

## Minimal reproduction

```python
from types import SimpleNamespace
from frappe.flow.launcher import add_to_page

add_to_page(request=SimpleNamespace(method="GET", path="/"), response=None)
# AttributeError: 'NoneType' object has no attribute 'status_code'
```

In a request it is reached during error handling: a page whose render already
failed runs the after-request hooks with `response=None`, and this hook raises
`AttributeError`, replacing the original error with a confusing one (and the
error page then fails again on missing bundled assets).

## Upstream issue (draft for review)

Title: **Flow launcher `add_to_page` crashes when `response` is None**

> When a request fails before a response exists, `run_after_request_hooks`
> calls `frappe.flow.launcher.add_to_page(request, response=None)`, which does
> `response.status_code` and raises `AttributeError: 'NoneType' object has no
> attribute 'status_code'`. This masks the original exception. Reproduced on
> v16.64.0 and still present on v16.67.1 by reading `launcher.py`.
>
> Steps: on a site with Flow installed, make an HTML request whose response is
> None in the after-request phase (for example an OAuth authorize request that
> errors while the error page cannot render). Observe the AttributeError.
>
> Expected: the hook skips when there is no response.

## Upstream PR (draft, for review)

```diff
--- a/frappe/flow/launcher.py
+++ b/frappe/flow/launcher.py
@@
 def add_to_page(request=None, response=None):
 	"""Inject the launcher into HTML pages when they can set it up."""
+	# after_request hooks also run while an error response is being built;
+	# there is nothing to inject into then.
+	if request is None or response is None:
+		return
 	if (
 		request.method != "GET"
 		or response.status_code != 200
```

With a regression test that calls `add_to_page(request=SimpleNamespace(method="GET", path="/"), response=None)` and expects no exception.

## Our guard and how we drop it

Until the fix is released, our patch series carries
`server/unified_office/patches/frappe-flow/0001-launcher-none-response.patch`.

`scripts/ci/check_flow_launcher_guard.py` reads `launcher.py`:

- bug pattern present (no `None` guard) -> exit 0, "keep the guard";
- guard or the `status_code` check gone -> exit 1, "upstream changed:
  re-evaluate the guard" (so a released fix is noticed instead of silently
  conflicting).

It runs against the scratch bench copy today; the same script can run against a
restored copy of the production bench once the fix is released.
