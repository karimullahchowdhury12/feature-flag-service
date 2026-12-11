# Feature Flag Service — Design

> Turn features on and off at runtime, roll them out gradually, and target
> specific users, without redeploying the application.

**Contents**

1. [Problem and goals](#1-problem-and-goals)
2. [Non-goals](#2-non-goals)
3. [Data model](#3-data-model)
4. [API](#4-api)
5. [Evaluation logic](#5-evaluation-logic)
   - [Targeting rules](#targeting-rules)
   - [Bucketing](#bucketing)

---

## 1. Problem and goals

Releasing a new feature (for example, a new checkout page) to all users at
once is risky: if it has a bug, every user is affected, and turning it off
needs a new deploy.

This service lets a team control features at runtime. The application asks
the service whether a feature is on for a given user, and the team changes
the answer through an API, without redeploying.

### Goals

- **Kill switch:** turn a feature on or off at runtime, without a deploy.
- **Gradual rollout:** roll out to a percentage of users (10% → 50% → 100%).
- **Targeting:** target users by attributes (e.g. country, beta testers).
- **Consistency:** give the same user the same result while the flag
  configuration stays the same.
- **Stable rollout:** when the rollout percentage increases, users who already
  have the feature keep it.

---

## 2. Non-goals

| Non-goal | Reason |
|----------|--------|
| **No UI** | Flags are managed through the REST API and the generated `/docs` page. |
| **No authentication or authorization** | The service runs inside an existing private network, behind the security that is already in place. |
| **Single tenant** | One deployment serves one organization. All teams in that organization share the same set of flags; there is no separation between companies. |
| **No client SDK** | Applications call the HTTP API directly. |

---

## 3. Data model

One table, `flags`:

| Column               | Type          | Notes                                   |
|----------------------|---------------|-----------------------------------------|
| `id`                 | int, PK       |                                         |
| `key`                | str, unique   | e.g. `new_checkout`, used in URLs       |
| `description`        | str, nullable |                                         |
| `enabled`            | bool          | default `false` (flags start off)       |
| `rollout_percentage` | int           | 0–100, default `100`                    |
| `rules`              | JSON          | list of targeting rules, default `[]`   |
| `created_at`         | datetime      |                                         |
| `updated_at`         | datetime      | set on every update                     |

> **Decision:** store targeting rules as a JSON column on `flags`.
>
> **Why:** rules are always read together with their flag in `/evaluate`, a
> flag has only a few rules, and we never need to query rules on their own.
> One row read gives everything needed to evaluate a flag, with no join.
>
> **Alternative:** a separate `rules` table (`flag_id`, `attribute`,
> `operator`, `value`), like a One2many.
>
> **Rejected for now:** it needs a join on every evaluation and adds code,
> with no benefit at this size. It would make sense if we later need to
> search flags by rule, or enforce rule structure in the database. Rule
> structure is validated in the API with Pydantic instead.

---

## 4. API

FastAPI generates the full request and response schemas at `/docs` (OpenAPI).
This section lists the endpoints and the main examples.

### Endpoints

| Method   | Path           | Purpose                              | Success | Errors                        |
|----------|----------------|--------------------------------------|:-------:|-------------------------------|
| `POST`   | `/flags`       | Create a flag                        | `201`   | `409` key exists, `422` input |
| `GET`    | `/flags`       | List flags                           | `200`   |                               |
| `GET`    | `/flags/{key}` | Get one flag                         | `200`   | `404`                         |
| `PATCH`  | `/flags/{key}` | Update some fields, including on/off | `200`   | `404`, `422`                  |
| `DELETE` | `/flags/{key}` | Delete a flag                        | `204`   | `404`                         |
| `POST`   | `/evaluate`    | Evaluate a flag for one user         | `200`   | `404` flag not found, `422`   |
| `GET`    | `/health`      | Health check                         | `200`   |                               |

### Examples

**Create a flag**

```http
POST /flags
Content-Type: application/json

{
  "key": "new_checkout",
  "description": "New checkout page",
  "enabled": false,
  "rollout_percentage": 20,
  "rules": [
    {"attribute": "country", "operator": "equals", "value": "BD"},
    {"attribute": "beta_tester", "operator": "equals", "value": true}
  ]
}
```

**Evaluate a flag**

```http
POST /evaluate
Content-Type: application/json

{"flag_key": "new_checkout", "user_id": "u123", "attributes": {"country": "BD"}}
```

Response `200 OK`:

```json
{"flag_key": "new_checkout", "enabled": true, "reason": "rollout"}
```

### Design notes

- **Key, not id, in URLs:** flags are addressed by `key`, not by numeric `id`,
  because the key is what application code uses.
- **`PATCH` instead of `PUT`:** the client sends only the fields it changes,
  so turning a flag on is just `{"enabled": true}`.
- **`/evaluate` is `POST`, not `GET`:** user attributes are a nested object
  that fits better in a JSON body than in a query string.

---

## 5. Evaluation logic

`POST /evaluate` takes a flag key, a user ID and user attributes, and returns
`enabled` and a `reason`.

Steps, in order:

1. Flag not found → `404`.
2. Flag disabled → `enabled: false`, reason `disabled`.
3. Flag has rules and the user matches none of them → `enabled: false`,
   reason `targeting_mismatch`.
4. Compute the user's bucket (see [Bucketing](#bucketing)). Bucket inside the
   rollout → `enabled: true`, reason `rollout`. Otherwise → `enabled: false`,
   reason `rollout_excluded`.

```mermaid
flowchart TD
    A([POST /evaluate]) --> B{Flag exists?}
    B -- No --> R404[404 Not Found]
    B -- Yes --> C{Flag enabled?}
    C -- No --> D[enabled: false<br/>reason: disabled]
    C -- Yes --> E{Has rules and<br/>user matches none?}
    E -- Yes --> F[enabled: false<br/>reason: targeting_mismatch]
    E -- No --> G{Bucket inside<br/>rollout?}
    G -- Yes --> H[enabled: true<br/>reason: rollout]
    G -- No --> I[enabled: false<br/>reason: rollout_excluded]
```

| `reason`             | `enabled` | Meaning                                   |
|----------------------|:---------:|-------------------------------------------|
| `disabled`           | `false`   | The flag is turned off                    |
| `targeting_mismatch` | `false`   | The flag has rules and the user matches none |
| `rollout`            | `true`    | The user's bucket is inside the rollout   |
| `rollout_excluded`   | `false`   | The user's bucket is outside the rollout  |

### Targeting rules

A rule compares one user attribute with a value, for example
`country equals "BD"` or `beta_tester equals true`.

- **Operators:** `equals`, `in`.
- **Missing attribute:** if the user does not send the attribute, the rule
  does not match.
- **Types:** values are compared with their JSON type, so `true` and `"true"`
  are different.

> **Decision:** rules are combined with **OR**. The user must match at least
> one rule.
>
> **Why:** the common case is "users in Bangladesh or beta testers", where
> each rule adds a group of users.
>
> **Alternative:** **AND** (match every rule).
>
> **Rejected for now:** it narrows the audience. It can be added later as a
> per-flag setting.

> **Decision:** a flag with no rules targets all users, and the rollout
> percentage alone controls exposure.
>
> **Why:** otherwise a percentage rollout to all users would need a dummy
> rule. Safety comes from flags being created disabled and from starting with
> a small rollout.

### Bucketing

```python
bucket = mmh3.hash(f"{user_id}:{flag_key}", signed=False) % 10000
enabled = bucket < rollout_percentage * 100
```

- **Deterministic:** the same user and flag always give the same bucket, so a
  user does not flip between old and new versions on reload. Random
  assignment would cause exactly that.
- **Stable when the rollout grows:** the bucket depends only on the user ID
  and flag key, not on the rollout percentage. Raising 20% → 50% keeps users
  in buckets 0–1999 and adds 2000–4999.
- **Why the flag key is in the hash:** without it, a user in the first 20% for
  one flag would be in the first 20% for every flag, so the same users would
  always get every new feature first.
- **Why 10000 buckets:** with an integer percentage, rollout moves in 1% steps.
  10000 buckets leave room for finer steps later (for example 0.5%) without
  changing how users are bucketed.
- **Why MurmurHash3 (`mmh3`):** fast, non-cryptographic, spreads values
  evenly. Experimentation platforms such as Optimizely use the same hash
  family.
