"""Names that the longitudinal-python blueprint gives to its stages.

The treatment flags (--model, --base-url, --context ...), the report columns and the key alias
all assume a flow with these stage names and variables. A flow built differently (another
blueprint) still runs, validates and reports its stages; it just edits its treatment files by hand
instead of using those flags. Keeping the names here, in one place, is what a second blueprint
would replace.
"""

AGENT_STAGE = "agent"
GATE_STAGE = "gate"
KEY_ALIAS = "AGENT_API_KEY"  # the one name the agent stage reads its key from
