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
import re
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
    try:
        run([
            "docker", "exec", "-i", "-u", "0", TYMESLOT, "sh", "-c",
            f"cat > {CRED_FILE}",
        ], input_text=f"{email}\n{password}\n")
        out = run([
            "docker", "exec", TYMESLOT, "/app/bin/tymeslot", "rpc",
            f'Code.require_file("{ENCRYPT_SCRIPT}")',
        ])
    finally:
        # Never leave a plaintext mailbox password in the Tymeslot data volume.
        run(["docker", "exec", "-u", "0", TYMESLOT, "rm", "-f", CRED_FILE])
    lines = [line.strip() for line in out.splitlines() if line.strip() and not line.startswith("06:")]
    if len(lines) < 2:
        raise RuntimeError(f"encryption failed for {email}: {out[-300:]}")
    return lines[-2], lines[-1]


def sql_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "member"


def finalize(uid: str, info: dict, integration_id: str, taken: set[str]) -> bool:
    """Fill the rest of the Booking setup with Suite defaults."""
    done = psql(f"select onboarding_completed_at from users where id={uid}").strip()
    if done:
        return False

    profile = psql(
        f"select id from profiles where user_id={uid} order by id limit 1"
    ).strip()
    if not profile:
        psql(
            f"insert into profiles (user_id,timezone,inserted_at,updated_at) "
            f"values ({uid},{sql_quote(info['timezone'])},now(),now())"
        )
        profile = psql(f"select id from profiles where user_id={uid} limit 1").strip()

    full_name = info["full_name"]
    slug = slugify(full_name)
    if slug in taken:
        slug = f"{slug}-{uid}"
    taken.add(slug)

    psql(
        f"update profiles set username={sql_quote(slug)}, full_name={sql_quote(full_name)}, "
        f"timezone={sql_quote(info['timezone'])}, "
        f"primary_calendar_integration_id={integration_id}, "
        f"booking_page_published_at=coalesce(booking_page_published_at, now()), "
        f"updated_at=now() where id={profile}"
    )

    if not psql(f"select id from meeting_types where user_id={uid} limit 1").strip():
        psql(
            "insert into meeting_types (user_id,name,duration_minutes,is_active,allow_video,"
            "sort_order,inserted_at,updated_at) "
            f"values ({uid},'Intro call',30,true,false,0,now(),now())"
        )
    if not psql(f"select id from availability_schedules where profile_id={profile} limit 1").strip():
        psql(
            "insert into availability_schedules (profile_id,name,is_default,min_advance_hours,"
            "advance_booking_days,buffer_before_minutes,buffer_after_minutes,inserted_at,updated_at) "
            f"values ({profile},'Working hours',true,3,90,15,15,now(),now())"
        )
        schedule = psql(f"select id from availability_schedules where profile_id={profile} limit 1").strip()
        for day in range(1, 8):
            available = day <= 5
            start = "'09:00:00'" if available else "null"
            end = "'17:00:00'" if available else "null"
            psql(
                "insert into weekly_availability (schedule_id,day_of_week,is_available,start_time,"
                f"end_time,inserted_at,updated_at) values ({schedule},{day},{available},{start},{end},now(),now())"
            )
    for theme in ("1", "2"):
        if not psql(
            f"select id from theme_customizations where profile_id={profile} and theme_id={sql_quote(theme)} limit 1"
        ).strip():
            psql(
                "insert into theme_customizations (profile_id,theme_id,settings,inserted_at,updated_at) "
                f"values ({profile},{sql_quote(theme)},'{{\"color_scheme\":\"default\"}}'::jsonb,now(),now())"
            )
    psql(f"update users set onboarding_completed_at=now(), updated_at=now() where id={uid}")

    video = psql(f"select id from video_integrations where user_id={uid} order by id limit 1").strip()
    if not video:
        # Same provider the running deployment uses: Suite Meet at /meet.
        psql(
            "insert into video_integrations (user_id,name,provider,base_url,is_active,is_default,"
            "settings,inserted_at,updated_at) "
            f"values ({uid},'Suite Meet','linkroom',{sql_quote('https://desk.hackabi.com/meet')},true,true,"
            "'{}'::jsonb,now(),now())"
        )
        video = psql(f"select id from video_integrations where user_id={uid} order by id limit 1").strip()
    psql(
        f"update meeting_types set allow_video=true, video_integration_id={video}, updated_at=now() "
        f"where user_id={uid} and is_active"
    )
    print(f"completed Booking setup for {uid}")
    return True


def main() -> int:
    creds = frappe_credentials()
    users = {}
    for line in psql("select id,email from users order by id").splitlines():
        if "|" in line:
            uid, email = line.split("|", 1)
            users[email.lower()] = uid
    covered = {}
    for line in psql("select user_id,id from calendar_integrations order by id").splitlines():
        if "|" in line:
            uid, integration = line.split("|", 1)
            covered[uid] = integration
    taken = {
        line.strip()
        for line in psql("select username from profiles where username is not null and username <> ''").splitlines()
        if line.strip()
    }

    created = 0
    completed = 0
    for email, info in creds.items():
        uid = users.get(email.lower())
        if not uid:
            continue
        integration_id = covered.get(uid)
        if not integration_id:
            user_enc, pass_enc = encrypt(email, info["password"])
            path = "/dav/cal/{}/default/".format(urllib.parse.quote(email, safe="@"))
            base = "https://mail.hackabi.com/dav/cal/" + email
            psql(
                "insert into calendar_integrations "
                "(user_id,name,provider,base_url,username_encrypted,password_encrypted,"
                "calendar_paths,is_active,inserted_at,updated_at,default_booking_calendar_id) "
                "values ({uid},'CalDAV Calendar','caldav',{base},decode({uenc},'base64'),"
                "decode({penc},'base64'),ARRAY[{path}]::varchar[],true,now(),now(),{path})"
                .format(uid=uid, base=sql_quote(base), uenc=sql_quote(user_enc),
                        penc=sql_quote(pass_enc), path=sql_quote(path))
            )
            integration_id = psql(
                f"select id from calendar_integrations where user_id={uid} order by id desc limit 1"
            ).strip()
            covered[uid] = integration_id
            print(f"provisioned {email} (tymeslot user {uid})")
            created += 1
        if finalize(uid, info, integration_id, taken):
            completed += 1
    print(f"done; {created} integration(s) created, {completed} setup(s) completed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
