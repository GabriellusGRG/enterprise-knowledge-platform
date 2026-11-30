# Engineering case studies

## Legacy system integration

Customer, contact, site and equipment references arrived through the simulated ERP. The field-service contract supplied work orders and technician assignments. Source authority stayed explicit while dependency ordering and foreign keys produced a coherent relational view. The intentionally incomplete asset never appeared in the Company API. The first integration run handled 154 source observations across the four contracts and produced a browseable 12-customer, 24-work-order projection.

## Document ingestion and data provenance

The initial cavitation report for WO-001 arrived through both archive and mailbox. Both observations were retained against one document version with the same SHA-256. The work order, two source identifiers and original download are visible in the interface. The browser test downloaded the actual synthetic PDF and matched its bytes to the displayed digest. The later archive revision added a different version while the mailbox retained the initial version.

## Knowledge retrieval and MCP

PostgreSQL text search returned a service report with its work-order link. A dependent call exposed the source observations and digest. An actual stdio MCP client initialized the server, enumerated the five tools, retrieved evidence and received errors for invalid input and a cross-branch identifier. Evaluation cases cover available evidence, a missing answer, a held association and instruction-like source content. The verification concerns deterministic retrieval and MCP calls.

## Data quality, failure handling and recovery

The simulator reproduced two transient failures before the worker recovered the requested file. It also supplied an unreadable PDF, two work-order candidates for one handover, and contradictory asset metadata. The first replay skipped all 154 current observations. An upstream reference correction later published a previously held note. The isolated Linux recovery drill restored and compared 14 tables, 566 rows and 75 objects, then repeated search, review and role checks.

## Security and access control

The coast role could retrieve a coast work order and was denied audit access. Ridge documents and their originals were unavailable through coast resource routes. Independent checks denied writes using the database reader and the S3 reader, and denied object deletion using the S3 writer. The live browser reproduced token rejection and the restriction on operational audit views. No inference or external system connectivity was required.

See [the verification record](test-evidence.md) for commands, environment and remaining limits.
