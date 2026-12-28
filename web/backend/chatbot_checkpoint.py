"""Short-lived answer checkpoints in a separate, shared PostgreSQL database."""

import os
from dataclasses import dataclass, field

from fastapi import HTTPException

TTL_SECONDS = 15 * 60


@dataclass(frozen=True)
class AnswerCheckpoint:
    dsn: str = field(repr=False)
    brand_id: int
    request_id: str

    @classmethod
    def for_request(cls, brand_id, request_id):
        dsn = os.getenv("PPA_CHAT_CHECKPOINT_DSN", "").strip()
        return cls(dsn, brand_id, str(request_id)) if dsn and request_id else None

    def _connect(self):
        import psycopg

        return psycopg.connect(
            self.dsn, connect_timeout=4, sslmode="verify-full",
            options="-c statement_timeout=3000 -c lock_timeout=2000",
        )

    def read(self, question_digest):
        with self._connect() as db:
            row = db.execute(
                """SELECT question_digest, response
                   FROM ppa_chat_checkpoint.answers
                   WHERE brand_id=%s AND request_id=%s AND expires_at > clock_timestamp()""",
                (self.brand_id, self.request_id),
            ).fetchone()
        if row is None:
            return None
        if row[0] != question_digest:
            raise HTTPException(409, "같은 요청 ID에 다른 질문을 사용할 수 없습니다.")
        return row[1]

    def write(self, question_digest, response):
        from psycopg.types.json import Jsonb

        with self._connect() as db:
            db.execute(
                """INSERT INTO ppa_chat_checkpoint.answers
                       (brand_id, request_id, question_digest, response, expires_at)
                   VALUES (%s, %s, %s, %s, clock_timestamp() + make_interval(secs => %s))
                   ON CONFLICT (brand_id, request_id) DO UPDATE
                   SET question_digest=EXCLUDED.question_digest, response=EXCLUDED.response,
                       expires_at=EXCLUDED.expires_at
                   WHERE answers.expires_at <= clock_timestamp()""",
                (self.brand_id, self.request_id, question_digest, Jsonb(response), TTL_SECONDS),
            )

    def discard(self):
        with self._connect() as db:
            db.execute(
                "DELETE FROM ppa_chat_checkpoint.answers WHERE brand_id=%s AND request_id=%s",
                (self.brand_id, self.request_id),
            )
