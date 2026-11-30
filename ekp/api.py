"""Read-only HTTP projection with operation and branch-level authorization."""

import hmac
import os
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Path, Query, Response
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from .db import IDENTIFIER, ROOT, connect, sha
from .objects import Objects
from .queries import BRANCHES, Knowledge

app = FastAPI(title="Company Knowledge API", version="1.0", redoc_url=None)
bearer = HTTPBearer(auto_error=False)
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
Id = Annotated[str, Path(pattern=IDENTIFIER)]
Version = Annotated[int, Path(gt=0, le=9223372036854775807)]
Search = Annotated[str, Query(min_length=1, max_length=160)]
FilterId = Annotated[str | None, Query(pattern=IDENTIFIER)]
Format = Literal["pdf", "txt", "csv"]


class DocumentResult(BaseModel):
    version_id: int
    document_id: str
    title: str
    sha256: str
    format: Format
    byte_count: int
    work_orders: list[str]
    source_count: int
    excerpt: str
    rank: float


class SourceResult(BaseModel):
    id: int
    system: str
    external_id: str
    revision: int
    observed_at: datetime
    job_id: int
    work_order_id: str
    filename: str
    active: bool
    sha256: str


class OrderResult(BaseModel):
    id: str
    asset_id: str
    title: str
    status: str
    service_date: date
    asset: str
    site: str
    customer: str


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/v1/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def identity(credentials: Credentials):
    if credentials and len(credentials.credentials) <= 256:
        raw = credentials.credentials.encode()
        for role in BRANCHES:
            expected = os.environ.get(f"EKP_TOKEN_{role.upper()}")
            if expected and hmac.compare_digest(raw, expected.encode()):
                return role
    raise HTTPException(401, "Valid bearer token required", headers={"WWW-Authenticate": "Bearer"})


Role = Annotated[str, Depends(identity)]


def reader(role: Role):
    with connect() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        yield Knowledge(db, role)


def auditor(role: Role):
    if role != "auditor":
        raise HTTPException(403, "Auditor capability required")
    with connect() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        yield Knowledge(db, role)


Reader = Annotated[Knowledge, Depends(reader)]
Auditor = Annotated[Knowledge, Depends(auditor)]


def first(rows):
    if not rows:
        raise HTTPException(404, "Resource unavailable")
    return rows[0]


@app.get("/health")
def health():
    with connect() as db:
        db.execute("SELECT 1 FROM schema_migrations LIMIT 1")
    return {"state": "ready"}


@app.get("/v1/overview")
def overview(k: Reader):
    return k.overview()


@app.get("/v1/session")
def session(role: Role):
    return {"role": role, "branches": BRANCHES[role], "audit": role == "auditor"}


@app.get("/v1/customers")
def customers(k: Reader, q: Annotated[str, Query(max_length=160)] = ""):
    return k.customers(q=q)


@app.get("/v1/customers/{id}")
def customer(k: Reader, id: Id):
    row = first(k.customers(id=id))
    # Return named provenance for this single-authority projection.
    return row | {"contacts": k.contacts(id), "locations": k.sites(customer=id),
                  "source": {"system": "erp", "external_id": id}}


@app.get("/v1/sites")
def sites(k: Reader, customer_id: FilterId = None):
    return k.sites(customer=customer_id)


@app.get("/v1/assets")
def assets(k: Reader, site_id: FilterId = None):
    return k.assets(site=site_id)


@app.get("/v1/assets/{id}")
def asset(k: Reader, id: Id):
    return first(k.assets(id=id)) | {"work_orders": k.orders(asset=id),
                                    "source": {"system": "erp", "external_id": id}}


@app.get("/v1/work-orders", response_model=list[OrderResult])
def orders(k: Reader, asset_id: FilterId = None, status: Literal["active", "closed", "scheduled"] | None = None):
    return k.orders(asset=asset_id, status=status)


@app.get("/v1/work-orders/{id}")
def order(k: Reader, id: Id):
    return first(k.orders(id=id)) | k.order_details(id) | {"source": {"system": "field", "external_id": id}}


@app.get("/v1/documents", response_model=list[DocumentResult])
def documents(k: Reader, work_order: FilterId = None, format: Format | None = None):
    return k.documents(order=work_order, format=format)


@app.get("/v1/search", response_model=list[DocumentResult])
def search(k: Reader, q: Search, work_order: FilterId = None, format: Format | None = None,
           limit: Annotated[int, Query(ge=1, le=50)] = 20):
    return k.documents(q=q, order=work_order, format=format, limit=limit)


@app.get("/v1/documents/{version}", response_model=DocumentResult)
def document(k: Reader, version: Version):
    return first(k.documents(id=version))


@app.get("/v1/documents/{version}/sources", response_model=list[SourceResult])
def sources(k: Reader, version: Version):
    first(k.documents(id=version))
    return k.sources(version)


@app.get("/v1/documents/{version}/original", response_class=Response,
         responses={200: {"content": {"application/octet-stream": {}}}})
def original(k: Reader, version: Version):
    result = k.original(version, Objects())
    if result is None:
        raise HTTPException(404, "Resource unavailable")
    data, filename, digest = result
    # Consistent branch authorization and integrity check even for the raw download.
    if sha(data) != digest:
        raise HTTPException(503, "Stored original failed integrity verification")
    return Response(data, media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.get("/v1/jobs")
def jobs(k: Auditor):
    return k.jobs()


@app.get("/v1/review")
def review(k: Auditor):
    return k.review()


@app.get("/v1/audit")
def audit(k: Auditor, limit: Annotated[int, Query(ge=1, le=500)] = 50):
    return k.events(limit=limit)


@app.get("/", include_in_schema=False)
def home():
    html = (ROOT / "demo" / "index.html").read_text(encoding="utf-8")
    return HTMLResponse(html.replace('data-mode="static"', 'data-mode="live"', 1))


@app.get("/assets/{name}", include_in_schema=False)
def assets_web(name: str):
    if name not in {"app.js", "styles.css"}:
        raise HTTPException(404, "Asset unavailable")
    return FileResponse(ROOT / "demo" / "assets" / name)
