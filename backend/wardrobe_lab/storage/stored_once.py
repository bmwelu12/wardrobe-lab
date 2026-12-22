"""Store a computed record exactly once when several requests compute it at the same time.

Snapshots, outfit runs and the first rule set are computed on a GET and stored under a
unique key (a fingerprint, a version number). Two requests for the same key, as a browser
makes when a page loads its data twice, used to both compute and both insert; the second
insert broke the unique constraint and the request failed with HTTP 500. Now:

- in one process, `COMPUTE` serialises the check-compute-insert sequence, so the second
  request finds the first one's record;
- across processes, an insert that loses the race is rolled back and the winner's record,
  which is the same computation of the same inputs, is returned.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import TypeVar

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

T = TypeVar("T")

COMPUTE = threading.RLock()


def insert_or_existing(session: Session, record: T, find: Callable[[], T | None]) -> T:
    """Insert `record` and commit; if another writer stored the same key first, return
    theirs (found with `find`) instead."""
    session.add(record)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        existing = find()
        if existing is None:
            raise
        return existing
    return record
