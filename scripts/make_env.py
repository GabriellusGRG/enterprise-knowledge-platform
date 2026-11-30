"""Create a private, lab-only configuration outside the working tree."""
import argparse
import os
import secrets
import shlex
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("output", type=Path)
parser.add_argument("--native", action="store_true")
parser.add_argument("--offset", type=int, default=0)
args = parser.parse_args()
output = args.output.expanduser().resolve()
if Path(__file__).resolve().parents[1] in output.parents:
    parser.error("Keep generated credentials outside the project")
if not 0 <= args.offset <= 30000:
    parser.error("Offset must be between 0 and 30000")

passwords = {role: secrets.token_hex(24) for role in ("ADMIN", "OWNER", "READ", "WRITE")}
keys = {role: secrets.token_hex(12) for role in ("ADMIN", "READ", "WRITE")}
env = {f"EKP_PG_{role}_PASSWORD": secret for role, secret in passwords.items()}
for role, key in keys.items():
    env[f"EKP_S3_{role}_KEY"] = key
    env[f"EKP_S3_{role}_SECRET"] = secrets.token_hex(24)
for role in ("COAST", "RIDGE", "AUDITOR"):
    env[f"EKP_TOKEN_{role}"] = secrets.token_urlsafe(32)
env |= {
    "EKP_API_PORT": str(8765 + args.offset), "EKP_SOURCE_PORT": str(8766 + args.offset),
    "EKP_PG_PORT": str(8767 + args.offset), "EKP_S3_PORT": str(8768 + args.offset),
    "EKP_COMPANY_URL": f"http://127.0.0.1:{8765 + args.offset}",
}
if args.native:
    env["EKP_SOURCE_URL"] = f"http://127.0.0.1:{env['EKP_SOURCE_PORT']}"
    env["EKP_S3_ENDPOINT"] = f"http://127.0.0.1:{env['EKP_S3_PORT']}"
    for role, user in (("ADMIN", "ekp_admin"), ("OWNER", "ekp_owner"), ("READ", "ekp_reader"), ("WRITE", "ekp_worker")):
        env[f"EKP_{role}_DSN"] = f"postgresql://{user}:{passwords[role]}@127.0.0.1:{env['EKP_PG_PORT']}/ekp"
output.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
fd = os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
with open(fd, "w") as handle:
    for name, value in sorted(env.items()):
        handle.write(f"{name}={shlex.quote(value)}\n")
