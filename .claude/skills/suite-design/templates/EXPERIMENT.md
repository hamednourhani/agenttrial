# Experiment Brief

## 0. Decided for you
Every decision the assistant made without asking, each with its reason and how to change it (at most a few lines; the same list goes in the final feedback message).
-

> Kept by the suite-design skill (sections 1 to 9) and continued by the run-experiment skill (sections 10 to 13). Copy this file into **your own suites repository**, beside the suite, and update it as decisions are made, without asking. It is the source for the write-up.

## 1. Preflight
- How the tool is run (installed command or checkout):
- Runner version (`agenttrial --version`):
- Docker running (for container blueprints), and the blueprint folder used (the images are built by `agenttrial build`):
- Blueprint used (name and full path), and where it came from (catalog as it is, a copy of which blueprint, or new):
- What was changed from the catalog one, and why (or "nothing"):
- The flow in one picture, what the suite must supply (`needs`), and what the report shows:

## 2. Question
- Question (one sentence):
- Hypothesis and prediction:
- Variable (the one thing that differs):
- Primary outcome:
- Domain-fit verdict (supported or not, and why):

## 3. Domain, interface, and tests
- System to build:
- Operations (name, request fields and types, response data, error codes):
- Invariants (and whether an invariant hook is used):
- Scenario kinds that matter most:
- Brief file: `prompts/standing_brief.md`

## 4. Task sequence
| id | title | contract (one line) | pilot slice | kind (additive, cross-entity, reversal, cross-cutting, scale) |
| --- | --- | --- | --- | --- |
|  |  |  |  |  |

- Total tasks planned / pilot slice:

## 5. Paths (arms) and context
| path (arm) | what differs | context files in prompt order | replicates (run ids) |
| --- | --- | --- | --- |
|  |  |  |  |

- Claim strength wanted (exploration or publication):
- Fork used (source, task, and why), or none:

## 6. Model, provider, cost, limits
- Provider and endpoint (base URL):
- Name of the API key environment variable (never the value):
- Model:
- Temperature (or omitted) and max response tokens:
- Prices, USD per 1M tokens (uncached input / cached input / output) and date read, or `n/a` accepted:
- Budget ceiling (money, time):
- Limits for all paths (max tries / max task tokens):
- Identical across paths (list):

## 7. Locations
- Suite path:
- Results root (`--runs-root`):
- This brief:
- Path guide files folder:
- Experiment id:
- Suite committed in git (commit id):

## 8. Suite checks
- `validate` result:
- `inspect` task order matches section 4:

## 9. Proof
- Reference run result (every task passes):
- Wrong variants (rule, expected failing task, actual):
- Continued into run-experiment (yes, or run later):

## 10. Run plan (run-experiment)
- Run mode (default: one type of run at a time; or all at once, or in parallel):
- Who runs the commands (assistant or user):
- Pilot result (tries per task, cost per try, date):
- Estimate (paths x replicates x tasks x tries x cost per try) and approval:
- Approved commands (one per path and replicate, in order):

## 11. Run log (run-experiment)
- Start and end times, per path and replicate:
- Issues seen (warnings, stalls, provider errors) and what was decided:
- Resumes, limit changes, forks (each is a recorded deviation):

## 12. Results (run-experiment)
- Status per path and replicate (finished, stalled with reason, resumed):
- Report file path and results folder path:
- Recorded notes and deviations:
- Findings (descriptive):

## 13. Write-up
- Caveats:
- What this does not show:
- Next experiment (one changed variable):
