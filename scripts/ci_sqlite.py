"""Write only to a fresh SQLite deployment in the disposable CI project."""
import os
import sys

from reliable_ai.database.connection import configured_database
from reliable_ai.tools.order_tools import request_refund
from reliable_ai.tools.schemas import RefundRequestInput

if os.getenv("RELIABLEAI_DISPOSABLE_CI") != "yes" or os.getenv("RELIABLEAI_DATABASE_URL"):
    raise SystemExit("Requires the ephemeral SQLite CI service")

db = configured_database()
expected = sys.argv[1]
assert expected in {"REFUND_CREATED", "IDEMPOTENT_REPLAY"}
assert db.count_rows("refunds") == (1 if expected == "REFUND_CREATED" else 2)
result = request_refund(
    RefundRequestInput(
        order_id="ORD-DEMO-1001", customer_id="CUST-DEMO-ALPHA", idempotency_key="ci-restart"
    ),
    db,
)
assert result.reason_code == expected and db.count_rows("refunds") == 2
print("SQLite restart check", expected)
