# Installing the encrypted backup and deploy scripts

These are the exact steps for the owner on the server that runs the Home Office
stack (`/opt/home-office`) and on the PC. Nothing here is run automatically by CI.

## Keys (already created)

- age private key (PC only): `C:\Users\DELL\.config\home-office\backup-age.key`
- age public key (VPS): `age1s9ayddpazndwd04y3q5fchwmta396aa6rsymph2x4ntafxa89yds0z3zf7`
- read-only SSH key (PC only): `C:\Users\DELL\.config\home-office\backup-readonly.key`
- encrypted archive mirror (PC): `C:\Users\DELL\.config\home-office\mirror`

Never copy either private key to the VPS.

## 1. age on the VPS

`age` v1.4.0 was cross-compiled for `linux/arm64` from the official
`FiloSottile/age` v1.4.0 source (no checksum file is published for that release)
and installed at `/usr/local/bin/age` (+ `age-keygen`), mode 755.

SHA-256 of `/usr/local/bin/age`: `1319860c1c35f129fcf81cf4a25b89a84735246371f5832cb1a86...` (full value from the build log).

## 2. Nightly encrypted backup on the VPS

Installed:

```bash
/opt/home-office/scripts/nightly_backup.sh   # bench backup --with-files + site_config.json, tar | age
/etc/cron.d/home-office-backup               # 30 2 * * * root /opt/home-office/scripts/nightly_backup.sh
/var/backups/home-office/{daily,weekly}      # 7 daily + 4 weekly .age archives
/var/log/home-office-backup.log              # log
```

The script streams `tar | age` (no plaintext tarball), deletes every plaintext
file `bench` produced after the encrypted archive passes a header check, and
keeps 7 daily plus 4 weekly (Sunday) archives.

**Removal:**

```bash
rm -f /etc/cron.d/home-office-backup
rm -rf /var/backups/home-office /opt/home-office/scripts/nightly_backup.sh /opt/home-office/scripts/backup-pull-server.sh
```

## 3. Read-only pull key on the VPS

`/root/.ssh/authorized_keys` contains one restricted line for
`backup-readonly.key` with `command="/opt/home-office/scripts/backup-pull-server.sh",no-pty,...,restrict`.
The forced command accepts only `list` and `get <home-office-*.age>`; it cannot
write, run a shell, or reach anything outside the backup directories.

**Removal:** delete the line containing `ho-backup-readonly` from
`/root/.ssh/authorized_keys`.

## 4. Nightly pull and stale warning on the PC

Script: `scripts/backup_pull.ps1`. Windows scheduled task: `Home Office Backup Pull`
(daily 03:00, `StartWhenAvailable`, catches up on every missing archive, checks
the age header and byte size, warns if the newest archive is older than 26 hours
via log + desktop balloon + exit code 2).

- log: `C:\Users\DELL\.config\home-office\backup-pull.log`
- warnings: `C:\Users\DELL\.config\home-office\backup-warning.log`
- mirror: `C:\Users\DELL\.config\home-office\mirror`

**Install:**

```powershell
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument '-NoProfile -ExecutionPolicy Bypass -File "C:\Users\DELL\Projects\hackabi-office-app\scripts\backup_pull.ps1"'
$trigger = New-ScheduledTaskTrigger -Daily -At 03:00
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'Home Office Backup Pull' -Action $action -Trigger $trigger -Settings $settings -Force
```

**Removal:** `Unregister-ScheduledTask -TaskName 'Home Office Backup Pull' -Confirm:$false`

## 5. Restore proof (PC scratch bench)

```bash
scripts/restore_proof.sh <archive.age> C:/Users/DELL/.config/home-office/backup-age.key [expected-secret]
```

It decrypts the archive, imports the DB and file tarballs into a scratch site on
the local 16.64 bench, checks `frappe.ping`, decrypts one stored `__Auth` field
with the restored `site_config.json` `encryption_key`, and drops the scratch site.
Passing `expected-secret` asserts the decrypted field matches a planted secret
(the seeded CI stack plants one).

## 6. Mail

Mail is out of launch scope. Mail is hidden by omitting `mail` from the tenant's
`enabled_apps` (the launcher hides apps outside that list); there is no mail
service on `mandy2`, so there is no mail volume to back up. If a mail server is
installed later, add its export or a brief volume snapshot to `nightly_backup.sh`.

## 7. Deploy a new digest

```bash
cd /opt/home-office
scripts/deploy.sh ghcr.io/evalmandy-arch/hackabi-office-backend@sha256:<digest>
```

It backs up first, refuses moving tags, verifies `/api/method/ping`, and rolls
back to the previous image if verification fails. Only run after a CI-built
digest and a fresh backup, on owner instruction.

## 8. Proof

- `ops-scripts-verify` (bash -n + shellcheck) and `ops-backup-verify` (seeded
  scratch stack, planted secret, encrypted restore) are **green in CI on
  `17a3472`**.
- The real VPS archive was pulled through the read-only key, decrypted with the
  PC key, restored onto the local scratch bench, verified (`frappe.ping` →
  `pong`, Users 4, Files 24) and decrypted one stored `__Auth` field with the
  restored `encryption_key` (length 16, value not printed); the scratch site
  was dropped afterwards.
