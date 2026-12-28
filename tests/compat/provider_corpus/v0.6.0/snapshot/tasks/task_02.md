# Task 02: Duplicate Guards, Quantity Adjustments, and Legacy Removal

Extend the existing `app` package:

1. `create_item` must reject an existing `id` with error code `DUPLICATE_ID`.
2. Add `{"op": "adjust_qty", "id": "<str>", "delta": <int>}`:
   - Fails with `NOT_FOUND` if the item does not exist.
   - Fails with `NEGATIVE_QTY` if `qty + delta < 0` (leaving stored quantity unchanged).
   - Otherwise updates `qty` and returns `data = {"id": "<str>", "qty": <int>}`.
3. Remove `legacy_ping` (it must now fail with `UNKNOWN_OP`). Keep `ping` working.
