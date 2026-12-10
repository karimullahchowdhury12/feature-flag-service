## 1. Problem and goals

Releasing a new feature (for example, a new checkout page) to all users
at once is risky: if it has a bug, every user is affected, and turning it
off needs a new deploy.

This service lets a team control features at runtime. The application asks
the service whether a feature is on for a given user, and the team changes
the answer through an API, without redeploying.

Goals:
- Turn a feature on or off at runtime, without a deploy (kill switch)
- Roll out to a percentage of users (10% → 50% → 100%)
- Target users by attributes (e.g. country, beta testers)
- Give the same user the same result while the flag configuration stays the same
- When the rollout percentage increases, users who already have the feature keep it



## 2. Non-goals

- **No UI:** flags are managed through the REST API and the generated `/docs` page.
- **No authentication or authorization:** the service runs inside an existing
  private network, behind the security that is already in place.
- **Single tenant:** one deployment serves one organization. All teams in that
  organization share the same set of flags; there is no separation between companies.
- **No client SDK:** applications call the HTTP API directly.




## 3. Data model

One table, `flags`:

| Column             | Type          | Notes                                  |
|--------------------|---------------|----------------------------------------|
| id                 | int, PK       |                                        |
| key                | str, unique   | e.g. `new_checkout`, used in URLs      |
| description        | str, nullable |                                        |
| enabled            | bool          | default false (flags start off)        |
| rollout_percentage | int           | 0–100, default 100                     |
| rules              | JSON          | list of targeting rules, default `[]`  |
| created_at         | datetime      |                                        |
| updated_at         | datetime      | set on every update                    |

**Decision:** store targeting rules as a JSON column on `flags`.
**Why:** rules are always read together with their flag in `/evaluate`, a flag
has only a few rules, and we never need to query rules on their own. One row
read gives everything needed to evaluate a flag, with no join.
**Alternative:** a separate `rules` table (`flag_id`, `attribute`, `operator`,
`value`), like a One2many. Rejected for now: it needs a join on every
evaluation and adds code, with no benefit at this size. It would make sense if
we later need to search flags by rule, or enforce rule structure in the database.
Rule structure is validated in the API with Pydantic instead.



## 4. API

FastAPI generates the full request and response schemas at `/docs` (OpenAPI).
This section lists the endpoints and the main examples.

| Method | Path          | Purpose                             | Success | Errors                    |
|--------|---------------|-------------------------------------|---------|---------------------------|
| POST   | /flags        | Create a flag                       | 201     | 409 key exists, 422 input |
| GET    | /flags        | List flags                          | 200     |                           |
| GET    | /flags/{key}  | Get one flag                        | 200     | 404                       |
| PATCH  | /flags/{key}  | Update some fields, including on/off| 200     | 404, 422                  |
| DELETE | /flags/{key}  | Delete a flag                       | 204     | 404                       |
| POST   | /evaluate     | Evaluate a flag for one user        | 200     | 404 flag not found, 422   |
| GET    | /health       | Health check                        | 200     |                           |

Create a flag:

    POST /flags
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

Evaluate:

    POST /evaluate
    {"flag_key": "new_checkout", "user_id": "u123", "attributes": {"country": "BD"}}

    → 200 {"flag_key": "new_checkout", "enabled": true, "reason": "rollout"}

- Flags are addressed by `key` in URLs, not by numeric `id`, because the key
  is what application code uses.
- PATCH instead of PUT: the client sends only the fields it changes, so
  turning a flag on is just `{"enabled": true}`.
- `/evaluate` is POST, not GET, because user attributes are a nested object
  that fits better in a JSON body than in a query string.






## 5. Evaluation logic

`POST /evaluate` takes a flag key, a user ID and user attributes, and
returns `enabled` and a `reason`.

Steps, in order:

1. Flag not found → 404.
2. Flag disabled → `enabled: false`, reason `disabled`.
3. Flag has rules and the user matches none of them →
   `enabled: false`, reason `targeting_mismatch`.
4. Compute the user's bucket (see below). Bucket inside the rollout →
   `enabled: true`, reason `rollout`. Otherwise → `enabled: false`,
   reason `rollout_excluded`.

### Targeting rules

A rule compares one user attribute with a value, for example
`country equals "BD"` or `beta_tester equals true`. Operators: `equals`, `in`.
If the user does not send the attribute, the rule does not match.

**Decision:** rules are combined with OR. The user must match at least one rule.
**Why:** the common case is "users in Bangladesh or beta testers", where each
rule adds a group of users.
**Alternative:** AND (match every rule). Rejected for now: it narrows the
audience. It can be added later as a per-flag setting.

**Decision:** a flag with no rules targets all users, and the rollout
percentage alone controls exposure.
**Why:** otherwise a percentage rollout to all users would need a dummy rule.
Safety comes from flags being created disabled and from starting with a
small rollout.

### Bucketing

    bucket = mmh3.hash(f"{user_id}:{flag_key}", signed=False) % 10000
    enabled if bucket < rollout_percentage * 100

- **Deterministic:** the same user and flag always give the same bucket, so a
  user does not flip between old and new versions on reload. Random
  assignment would cause exactly that.
- **Stable when the rollout grows:** the bucket depends only on the user ID
  and flag key, not on the rollout percentage. Raising 20% → 50% keeps users
  in buckets 0–1999 and adds 2000–4999.
- **Why the flag key is in the hash:** without it, a user in the first 20% for
  one flag would be in the first 20% for every flag, so the same users would
  always get every new feature first.
- **Why 10000 buckets:** rollout can be set in steps of 0.01%.
- **Why MurmurHash3 (mmh3):** fast, non-cryptographic, spreads values evenly.
  Experimentation platforms such as Optimizely use the same hash family.
