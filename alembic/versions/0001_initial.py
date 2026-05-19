"""Initial migration – create payments table

Revision ID: 0001_initial
Revises:
Create Date: 2026-05-18
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            CREATE TYPE payment_status AS ENUM ('PENDING', 'SUCCESS', 'FAILED', 'REFUNDED');
        EXCEPTION WHEN duplicate_object THEN null;
        END $$;
    """)
    op.execute("""
        DO $$ BEGIN
            CREATE TYPE payment_method AS ENUM ('CREDIT_CARD', 'DEBIT_CARD', 'UPI', 'NET_BANKING', 'WALLET');
        EXCEPTION WHEN duplicate_object THEN null;
        END $$;
    """)

    op.execute("""
        CREATE TABLE IF NOT EXISTS payments (
            id UUID PRIMARY KEY,
            idempotency_key VARCHAR(255) NOT NULL UNIQUE,
            order_id VARCHAR(255) NOT NULL,
            customer_id VARCHAR(255) NOT NULL,
            amount NUMERIC(12, 2) NOT NULL,
            currency VARCHAR(3) NOT NULL DEFAULT 'INR',
            status payment_status NOT NULL,
            payment_method payment_method NOT NULL,
            gateway_transaction_id VARCHAR(255),
            failure_reason VARCHAR(500),
            metadata VARCHAR(1000),
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            refunded_at TIMESTAMPTZ,
            refund_reason VARCHAR(500)
        )
    """)

    op.execute("CREATE INDEX IF NOT EXISTS ix_payments_order_id ON payments (order_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_payments_customer_id ON payments (customer_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_payments_created_at ON payments (created_at)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_payments_customer_order ON payments (customer_id, order_id)")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_order_success ON payments (order_id) WHERE status = 'SUCCESS'")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS payments")
    op.execute("DROP TYPE IF EXISTS payment_status")
    op.execute("DROP TYPE IF EXISTS payment_method")