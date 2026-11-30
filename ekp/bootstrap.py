"""Privileged, one-shot provisioning for isolated lab instances."""

import json
import os
import time
import xml.etree.ElementTree as xml

import httpx
from botocore.auth import S3SigV4Auth
from botocore.awsrequest import AWSRequest
from botocore.credentials import Credentials
from botocore.exceptions import ClientError, EndpointConnectionError
from psycopg import OperationalError, sql

from .db import connect, migrate
from .objects import BUCKET, Objects


def database():
    for attempt in range(30):
        try:
            admin = connect("ADMIN")
            break
        except OperationalError:
            if attempt == 29:
                raise
            time.sleep(1)
    with admin as db:
        db.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC")
        db.execute(sql.SQL("REVOKE CONNECT, TEMPORARY ON DATABASE {} FROM PUBLIC").format(
            sql.Identifier(db.info.dbname)))
        for role, name in (("OWNER", "ekp_owner"), ("READ", "ekp_reader"), ("WRITE", "ekp_worker")):
            password = os.environ[f"EKP_PG_{role}_PASSWORD"]
            if not db.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (name,)).fetchone():
                db.execute(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(name)))
            db.execute(sql.SQL("ALTER ROLE {} PASSWORD {}").format(sql.Identifier(name), sql.Literal(password)))
            db.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                sql.Identifier(db.info.dbname), sql.Identifier(name)))
        db.execute("ALTER SCHEMA public OWNER TO ekp_owner")
        db.execute(sql.SQL("GRANT CREATE ON DATABASE {} TO ekp_owner").format(sql.Identifier(db.info.dbname)))
    with connect("OWNER") as db:
        migrate(db)


def create_user(role):
    addr = os.environ.get("EKP_S3_ADMIN_ENDPOINT", os.environ["EKP_S3_ENDPOINT"])
    account = xml.Element("Account")
    xml.SubElement(account, "Access").text = os.environ[f"EKP_S3_{role}_KEY"]
    xml.SubElement(account, "Secret").text = os.environ[f"EKP_S3_{role}_SECRET"]
    xml.SubElement(account, "Role").text = "user"
    body = xml.tostring(account)
    credentials = Credentials(os.environ["EKP_S3_ADMIN_KEY"], os.environ["EKP_S3_ADMIN_SECRET"])
    request = AWSRequest(method="PATCH", url=f"{addr}/create-user", data=body,
                         headers={"Content-Type": "application/xml"})
    S3SigV4Auth(credentials, "s3", "us-east-1").add_auth(request)
    response = httpx.patch(request.url, content=body, headers=dict(request.headers), timeout=5, trust_env=False)
    if response.status_code >= 400 and "XAdminUserExists" in response.text:
        return
    response.raise_for_status()


def storage():
    admin = Objects("ADMIN")
    for attempt in range(30):
        try:
            admin.client.list_buckets()
            break
        except (ClientError, EndpointConnectionError):
            if attempt == 29:
                raise
            time.sleep(1)
    for role in ("READ", "WRITE"):
        create_user(role)
    try:
        admin.client.head_bucket(Bucket=BUCKET)
    except ClientError as error:
        if error.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
            raise
        admin.client.create_bucket(Bucket=BUCKET)
    arn = f"arn:aws:s3:::{BUCKET}"
    statements = []
    for role, verbs in (("READ", ["s3:GetObject"]), ("WRITE", ["s3:GetObject", "s3:PutObject"])):
        principal = {"AWS": [os.environ[f"EKP_S3_{role}_KEY"]]}
        statements.append({"Effect": "Allow", "Principal": principal, "Action": ["s3:ListBucket"], "Resource": [arn]})
        statements.append({"Effect": "Allow", "Principal": principal, "Action": verbs, "Resource": [arn + "/*"]})
    admin.client.put_bucket_policy(Bucket=BUCKET, Policy=json.dumps({"Version": "2012-10-17", "Statement": statements}))
    # Fail configuration if the application's reader account cannot use the bucket.
    Objects().inventory()


def bootstrap():
    database()
    storage()
