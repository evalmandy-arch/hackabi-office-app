#!/usr/bin/env python3
"""Provision Tymeslot CalDAV integrations for Suite users with mailboxes.

Every Suite account gets a Frappe Mail mailbox whose app password is stored in
User Settings. Once that person has signed into Booking, we can create their
CalDAV integration automatically instead of asking them to copy a server URL
and password into onboarding.

Run on the Docker host (systemd timer or manually). It is idempotent: users
who already have a calendar integration are left alone.
"""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.parse

FRAPPE = "office-backend-1"
TYMESLOT = "office-tymeslot-1"
ENCRYPT_SCRIPT = "/app/data/tymeslot_encrypt_credentials.exs"
CRED_FILE = "/app/data/tc_creds.txt"
BENCH = "/home/frappe/frappe-bench"


def run(args: list[str], input_text: str | None = None) -> str:
    result = subprocess.run(args, input=input_text, text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError(f"{' '.join(args)}: {result.stderr.strip() or result.stdout.strip()}")
    return result.stdout


def frappe_credentials() -> dict[str, str]:
    raw = run([
        "docker", "exec", "-u", "0", FRAPPE, "sh", "-lc",
        f"cd {BENCH}/sites && {BENCH}/env/bin/python /tmp/frappe_caldav_credentials.py",
    ])
    return json.loads(raw.strip().splitlines()[-1])


def psql(query: str) -> str:
    return run([
        "docker", "exec", "-i", "-u", "0", TYMESLOT, "sh", "-c",
        "su postgres -c 'psql -d tymeslot -Atq'",
    ], input_text=query)


def encrypt(email: str, password: str) -> tuple[str, str]:
    run([
        "docker", "exec", "-i", "-u", "0", TYMESLOT, "sh", "-c",
        f"cat > {CRED_FILE}",
    ], input_text=f"{email}\n{password}\n")
    out = run([
        "docker", "exec", TYMESLOT, "/app/bin/tymeslot", "rpc",
        f'Code.require_file("{ENCRYPT_SCRIPT}")',
    ])
    lines = [line.strip() for line in out.splitlines() if line.strip() and not line.startswith("06:")]
    if len(lines) < 2:
        raise RuntimeError(f"encryption failed for {email}: {out[-300:]}")
    return lines[-2], lines[-1]


def sql_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def main() -> int:
    creds = frappe_credentials()
    users = {}
    for line in psql("select id,email from users order by id").splitlines():
        if "|" in line:
            uid, email = line.split("|", 1)
            users[email.lower()] = uid
    covered = set()
    for line in psql("select user_id from calendar_integrations").splitlines():
        if line.strip().isdigit():
            covered.add(line.strip())

    created = 0
    for email, password in creds.items():
        uid = users.get(email.lower())
        if not uid or uid in covered:
            continue
        user_enc, pass_enc = encrypt(email, password)
        path = "/dav/cal/{}/default/".format(urllib.parse.quote(email, safe="@"))
        base = "https://mail.hackabi.com/dav/cal/" + email
        sql = (
            "insert into calendar_integrations "
            "(user_id,name,provider,base_url,username_encrypted,password_encrypted,"
            "calendar_paths,is_active,inserted_at,updated_at,default_booking_calendar_id) "
            "values ({uid},'CalDAV Calendar','caldav',{base},decode({uenc},'base64'),"
            "decode({penc},'base64'),ARRAY[{path}]::varchar[],true,now(),now(),{path});"
        ).format(uid=uid, base=sql_quote(base), uenc=sql_quote(user_enc),
                 penc=sql_quote(pass_enc), path=sql_quote(path))
        psql(sql)
        print(f"provisioned {email} (tymeslot user {uid})")
        created += 1
    print(f"done; {created} integration(s) created")
    return 0


if __name__ == "__main__":
    sys.exit(main())
