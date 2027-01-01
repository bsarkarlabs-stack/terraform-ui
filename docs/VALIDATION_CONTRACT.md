# Validation result contract (M1 · F02, F04)

Owner of the API side: Main developer (`api/app/services/validation.py`). Owner of the validator side: Integrator
(`validator/`). Changing any value below needs both owners.

## Outcome classes

| Class | Meaning | Status stored | Consumes a correction attempt |
|---|---|---|---|
| Customer error | Correctable findings from the submitted code | `failed` | Yes |
| Policy violation | Rule the platform refuses (provider block, path outside stack, rejected source) | `failed` with a policy finding | Yes for correctable rules; stop for `PROVIDER_NOT_APPROVED` |
| Infrastructure | Dependency not prepared, tool crash, timeout, missing output | `unavailable` | No |
| Pass | All required checks passed | `passed` | n/a |

## Validator exit codes (`candidate.exit` in `result.json`)

| Exit | Meaning | API status |
|---|---|---|
| 0 | Pass, every required phase reported zero | `passed` (subject to the base-side check) |
| 1 | Findings: at least one phase (`fmt`, `init`, `validate`) returned non-zero | `failed` |
| 3 | Tool or job problem | `unavailable` |
| 4 | Source problem (not accepted) | `unavailable` |
| 5 | Source rejected by policy | `failed`, finding `validator-source-rejected` |
| **6** | **A required provider or module is not in the prepared offline set** | **`unavailable`, finding `provider-not-prepared`** |
| 124 and above | Step killed by the time limit | `unavailable` |

Exit 6 is checked before the phase markers are read. The validator must not run `terraform init` when it
returns 6, and it must not write a `terraform-init` marker for that case.

## Dependency-missing marker

When it returns 6, the validator writes `out/dependency-missing.txt` in the job folder, one line per missing
dependency:

```
provider <namespace/name> <version> <os_arch>
module <source>
```

The API reads the marker only to show the message. It does not store it as a finding text. The finding stays
`provider-not-prepared` (identifier only, no raw content).

## Result shape (unchanged)

`result.json` keeps `job_id`, `candidate.exit`, `base.exit` and the per-side digests. Findings still come only from
the phase markers and the fixed finding codes above. The API never copies free text from the validator.

## Bounded retry

An `unavailable` outcome is retryable and uses no attempt. The same immutable submission is retried only after
readiness or a bounded backoff (`retry_after_seconds`, with a maximum count from config). Retries are idempotent:
a retry for the same submission digest returns the stored result and does not create a new run.

## Fixtures

- Exit 6 fixture: `api/tests/unit/test_validation_dependency_not_prepared.py` (judge only, no Docker).
- Validator side: the integrator writes a fixture that removes the provider from the mirror and expects exit 6 with
  the marker file and no `terraform-init` marker.
