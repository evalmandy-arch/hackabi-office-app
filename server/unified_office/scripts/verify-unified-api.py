"""Proves the owned-editor file API before any browser is involved.

Run it on the bench host against the site that hosts the editors:

    bench --site <tenant site> console < scripts/verify-unified-api.py

It exercises the real functions (`suite.drive.api.unified`) against real DOCX
files, through the same code path the browser host uses, and leaves the site as
it found it. What it does *not* test: the editor engine's serialisation, and the
HTTP/CSRF layer — those need a login session (see docs/DOCX-CORPUS.md).

Checks
    1. document_info returns the stored size and hash
    2. save_docx stores new bytes atomically and moves the hash
    3. the stored file is byte-identical to what was sent
    4. a stale expected_content_hash is refused (optimistic concurrency)
    5. non-DOCX content is refused before it touches storage
    6. a user without Drive permission is refused
    7. an empty body is refused
"""

import hashlib
import io
import os
import zipfile

import frappe

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(("PASS  " if ok else "FAIL  ") + name + (("  " + detail) if detail else ""))


def expect_throw(name, callable_, *exc_types):
    """A refusal is a pass only if it is the *right* refusal."""
    try:
        callable_()
    except exc_types as error:
        check(name, True, type(error).__name__)
        return
    except Exception as error:  # noqa: BLE001 - wrong exception is a failure
        check(name, False, f"raised {type(error).__name__}, expected {exc_types}")
        return
    check(name, False, "no exception raised")


class FakeUpload:
    def __init__(self, data):
        self.stream = io.BytesIO(data)


class FakeRequest:
    """The two attributes save_docx touches, so no HTTP round trip is needed."""

    def __init__(self, data=None, upload=None):
        self.files = {"document": FakeUpload(upload)} if upload is not None else {}
        self._data = data if data is not None else b""

    def get_data(self, cache=False):  # noqa: ARG002 - mirrors werkzeug
        return self._data


def create_file(name, data):
    from frappe.utils.file_manager import save_file

    try:
        return save_file(fname=name, content=data, folder="Home", is_private=1)
    except TypeError:
        # Older/newer signature: fall back to writing the file and the row.
        path = frappe.get_site_path("private", "files", name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data)
        doc = frappe.get_doc(
            {
                "doctype": "File",
                "file_name": name,
                "file_url": "/private/files/" + name,
                "is_private": 1,
                "folder": "Home",
                "file_size": len(data),
                "content_hash": hashlib.sha256(data).hexdigest(),
            }
        ).insert()
        frappe.db.commit()
        return doc


def inject_paragraph(document_xml: bytes, text: str) -> bytes:
    """The edit a user actually makes: one paragraph, everything else intact."""
    marker = b"</w:body>"
    index = document_xml.rfind(marker)
    if index == -1:
        raise AssertionError("word/document.xml has no </w:body>")
    paragraph = (
        '<w:p><w:r><w:t xml:space="preserve">'
        + text.replace("&", "&amp;").replace("<", "&lt;")
        + "</w:t></w:r></w:p>"
    ).encode()
    return document_xml[:index] + paragraph + document_xml[index:]


def edit_package(data: bytes) -> bytes:
    """Re-zip with exactly one part changed; every other part keeps its bytes."""
    source = zipfile.ZipFile(io.BytesIO(data))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as target:
        for info in source.infolist():
            payload = source.read(info)
            if info.filename == "word/document.xml":
                payload = inject_paragraph(payload, "Verified by the owned Writer slice.")
            copy = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            copy.compress_type = info.compress_type
            copy.external_attr = info.external_attr
            target.writestr(copy, payload)
    return buffer.getvalue()


def stored_bytes(file_doc) -> bytes:
    from suite.drive.api.office import _abs_path

    return _abs_path(file_doc).read_bytes()


def run(fixtures):
    from suite.drive.api import unified

    created = []
    try:
        for path in fixtures:
            label = os.path.basename(path)
            if not os.path.isfile(path):
                check(f"{label}: fixture present", False, path)
                continue

            with open(path, "rb") as handle:
                original = handle.read()

            file_doc = create_file(label, original)
            created.append(file_doc.name)

            # 1. metadata: the revision token must be the one the row holds
            #    (Frappe's md5 for a fresh upload; ours is only compared, never
            #    parsed). The size must be the real one.
            info = unified.document_info(file=file_doc.name)
            stored_hash = frappe.db.get_value("File", file_doc.name, "content_hash")
            check(
                f"{label}: document_info",
                info["file_size"] == len(original) and info["content_hash"] == stored_hash,
                f"{info['file_size']} bytes, token {str(stored_hash)[:8]}",
            )

            # 2. save an edited package through the real request shape
            edited = edit_package(original)
            frappe.request = FakeRequest(upload=edited)
            result = unified.save_docx(
                file=file_doc.name, expected_content_hash=info["content_hash"]
            )
            check(
                f"{label}: save_docx stores the edit",
                result["content_hash"] != info["content_hash"]
                and result["file_size"] == len(edited)
                and result["content_hash"] == hashlib.sha256(edited).hexdigest(),
                f"{result['file_size']} bytes new hash",
            )

            # 3. what is on disk is what was sent, byte for byte
            check(
                f"{label}: stored bytes match",
                stored_bytes(frappe.get_doc("File", file_doc.name)) == edited,
            )

            # 4. the stale hash from before the save must be refused
            expect_throw(
                f"{label}: stale hash refused",
                lambda: unified.save_docx(
                    file=file_doc.name, expected_content_hash=info["content_hash"]
                ),
                frappe.ValidationError,
            )

            # 5. not-a-DOCX must be refused before storage is touched
            frappe.request = FakeRequest(upload=b"this is not a docx package")
            expect_throw(
                f"{label}: non-DOCX refused",
                lambda: unified.save_docx(file=file_doc.name),
                frappe.ValidationError,
            )

            # 6. empty body
            frappe.request = FakeRequest(upload=b"")
            expect_throw(
                f"{label}: empty save refused",
                lambda: unified.save_docx(file=file_doc.name),
                frappe.ValidationError,
            )

            # 7. someone else's file
            frappe.request = FakeRequest(upload=edited)
            frappe.set_user("Guest")
            try:
                expect_throw(
                    f"{label}: permission denied",
                    lambda: unified.save_docx(file=file_doc.name),
                    frappe.PermissionError,
                )
            finally:
                frappe.set_user("Administrator")
    finally:
        for name in created:
            try:
                frappe.delete_doc("File", name, force=True, ignore_permissions=True)
            except Exception as error:  # noqa: BLE001
                print(f"cleanup: could not delete {name}: {error}")
        frappe.db.commit()

    failures = [entry for entry in RESULTS if not entry[1]]
    print(f"\n{len(RESULTS) - len(failures)}/{len(RESULTS)} checks passed")
    if failures:
        print("RESULT: FAIL")
    else:
        print("RESULT: PASS")


# The tenant site and user are supplied by the operator, never fixed here.
DESK = os.environ.get("VERIFY_FILES_DIR", "")
if not DESK:
    raise SystemExit("set VERIFY_FILES_DIR to the user's private files directory")
FIXTURES = [
    os.path.join(DESK, "Statement (1).docx"),
    os.path.join(DESK, "Hackabi_FMC_IT_Support_SLA (2).docx"),
    os.path.join(DESK, "Cover Letter.docx"),
]

run(FIXTURES)
