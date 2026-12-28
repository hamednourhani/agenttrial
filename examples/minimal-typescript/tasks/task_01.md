# Task 01: Health Check and Basic Items

Implement the initial program supporting these requests:

1. `{"op": "ping"}`
   - Returns `data = {"status": "ok"}`.
2. `{"op": "legacy_ping"}`
   - Returns `data = {"pong": true}`.
3. `{"op": "create_item", "id": "<str>"}`
   - Creates an item with integer `qty = 0`.
   - Returns `data = {"id": "<str>", "qty": 0}`.
4. `{"op": "get_item", "id": "<str>"}`
   - Returns `data = {"id": "<str>", "qty": <int>}`.
   - If the item does not exist, fails with error code `NOT_FOUND`.
5. Any unknown `op` fails with error code `UNKNOWN_OP`.
