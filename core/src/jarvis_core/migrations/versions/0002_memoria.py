"""Memória persistente com busca de texto (FTS5).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-10
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "memories",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("subject", sa.String(100), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("conversation_id", sa.String(32), nullable=True),
        sa.Column("message_id", sa.String(32), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_memories_status", "memories", ["status"])
    # Índice de busca sem acentos, mantido por gatilhos.
    op.execute(
        "CREATE VIRTUAL TABLE memories_fts USING fts5("
        "content, subject, content='memories', content_rowid='rowid', "
        "tokenize='unicode61 remove_diacritics 2')"
    )
    op.execute(
        "CREATE TRIGGER memories_ai AFTER INSERT ON memories BEGIN "
        "INSERT INTO memories_fts(rowid, content, subject) "
        "VALUES (new.rowid, new.content, new.subject); END"
    )
    op.execute(
        "CREATE TRIGGER memories_ad AFTER DELETE ON memories BEGIN "
        "INSERT INTO memories_fts(memories_fts, rowid, content, subject) "
        "VALUES ('delete', old.rowid, old.content, old.subject); END"
    )
    op.execute(
        "CREATE TRIGGER memories_au AFTER UPDATE ON memories BEGIN "
        "INSERT INTO memories_fts(memories_fts, rowid, content, subject) "
        "VALUES ('delete', old.rowid, old.content, old.subject); "
        "INSERT INTO memories_fts(rowid, content, subject) "
        "VALUES (new.rowid, new.content, new.subject); END"
    )


def downgrade() -> None:
    for t in ("memories_ai", "memories_ad", "memories_au"):
        op.execute(f"DROP TRIGGER IF EXISTS {t}")
    op.execute("DROP TABLE IF EXISTS memories_fts")
    op.drop_table("memories")
