# Online Library

The Library module adds a searchable book catalogue, hard-copy inventory, PDF/TXT/Markdown e-book access, public library updates, student book requests, circulation status, and return deadlines.

## Access and responsibilities

- Students can search the active catalogue, check current hard-copy availability, read available e-books, request hard copies, and view request/loan history.
- Admins retain full control. They assign or revoke Library Manager authority for faculty and can add/remove books, publish/remove updates, and issue, reject, or mark books returned.
- Assigned Library Managers can perform the same book, update, and circulation tasks after their campus credentials are re-verified.
- New book additions automatically publish a New Arrival update.
- Removing a book hides it from the active catalogue while preserving loan history. Books with pending requests or active loans must be resolved before removal.

## Storage and records

Library e-books are stored in `backend/uploads/library/`. The library catalogue, updates, librarian assignments, and loan lifecycle use separate SQLAlchemy tables created additively at startup. Existing campus data is not dropped.

## Current local-app boundary

Staff mutations re-verify the staff member's password and check active Library Manager authority. Student routes follow the existing project's client-supplied student ID pattern. Before production use, student identities should be derived from server-issued sessions or tokens. E-books are limited to PDF, TXT, or Markdown and 40 MB per file.
