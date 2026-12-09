# LendFlow Explained: A Beginner's Lecture Series

*Jamie Rowe · November 2026*

This guide teaches you every part of the LendFlow project, starting from zero. When you finish it, you should be able to explain each file, change it with confidence, and rebuild the project yourself.

---

## How to use this guide

**Who it's for:** you know a little Python (variables, `if`, loops, functions) and have never built a backend service.

**How it's organised:** 14 lectures and a glossary. Each lecture has:

- **Concepts:** the idea in plain words, with an everyday comparison
- **The code:** the real LendFlow code, broken into small pieces
- **Line by line:** what each piece does and *why* it was written that way
- **Write it yourself:** a small exercise to type out from memory
- **Check yourself:** questions an interviewer might ask

**How to study:**

1. Have the project open in VS Code next to this guide.
2. Read a lecture, then find the same code in the real file.
3. Do the "Write it yourself" exercise *without looking*. Then compare.
4. Answer "Check yourself" out loud. If you can't, reread that part.

Do one or two lectures per sitting. Lectures 1–4 are the foundation; don't skip them.

**Reading order:**

| Lecture | Topic | File(s) |
| --- | --- | --- |
| 1 | Foundations: HTTP, JSON, APIs, microservices | (none) |
| 2 | Project tour and the life of a request | all |
| 3 | Python building blocks | (examples) |
| 4 | Settings and business rules | `config.py`, `decision.py` |
| 5 | Validating input | `models.py` |
| 6 | Logins and security | `auth.py` |
| 7 | Databases and SQL | `db.py` |
| 8 | Calling another service safely | `bureau_client.py` |
| 9 | Logs and metrics | `observability.py` |
| 10 | The web API itself | `main.py` |
| 11 | Go for beginners | `main.go`, `server.go` |
| 12 | Automated testing | `tests/`, `server_test.go` |
| 13 | Docker and CI/CD | `Dockerfile`, `docker-compose.yml`, `ci.yml` |
| 14 | Rebuild it from scratch | (all) |

---

## Lecture 1: Foundations

### 1.1 Client and server

A **server** is a program that waits for requests and answers them. A **client** is anything that sends requests: a browser, a phone app, the `curl` command, or another server.

Compare it to a restaurant. You (the client) give an order to the kitchen (the server). The kitchen doesn't come looking for you. It waits for orders, makes the food, and sends it back.

In LendFlow:

- **application-service** is a server. Applicants and underwriters are its clients.
- **credit-bureau** is also a server. Its client is application-service.

So one program can be a server *and* a client at the same time. application-service answers requests from people, and also sends requests to the bureau.

### 1.2 HTTP: the language of the web

Clients and servers talk using **HTTP**. Every HTTP request has:

| Part | Example | Meaning |
| --- | --- | --- |
| Method | `POST` | What kind of action |
| Path | `/v1/applications` | Which thing you're acting on |
| Headers | `Authorization: Bearer eyJ...` | Extra information (who you are, the data format) |
| Body | `{"amount": "15000.00", ...}` | The data you're sending (optional) |

The common **methods**:

| Method | Means | LendFlow example |
| --- | --- | --- |
| `GET` | Read something | `GET /v1/applications/APP-123`: show me this application |
| `POST` | Create something, or trigger an action | `POST /v1/applications`: submit a new application |
| `PUT` / `PATCH` | Replace / update something | (not used in LendFlow) |
| `DELETE` | Remove something | (not used: banks keep records) |

Every HTTP **response** has a **status code**, a three-digit number that says how it went:

| Code | Name | When LendFlow returns it |
| --- | --- | --- |
| 200 | OK | Request worked |
| 201 | Created | A new application was saved |
| 400 | Bad Request | The JSON is broken |
| 401 | Unauthorized | No login token, or a fake one |
| 403 | Forbidden | You're logged in but not allowed (wrong role) |
| 404 | Not Found | It doesn't exist, *or it's not yours* |
| 409 | Conflict | The action doesn't make sense right now (e.g. changing a final decision) |
| 422 | Unprocessable | The JSON is fine but the values are wrong (negative amount) |
| 500 | Internal Server Error | Our code crashed |
| 502 | Bad Gateway | A service we depend on gave a bad answer |
| 503 | Service Unavailable | The service is temporarily down |

**Memory trick:** 2xx = success, 4xx = *the client* made a mistake, 5xx = *the server* had a problem. That one rule explains half of the retry logic in Lecture 8.

### 1.3 JSON: the data format

**JSON** (JavaScript Object Notation) is how the services send data. It looks almost exactly like a Python dictionary:

```json
{
  "amount": "15000.00",
  "term_months": 36,
  "postal_code": "M3J 1P3",
  "reasons": ["MEETS_AUTO_APPROVAL_CRITERIA"]
}
```

- `{ }` holds key–value pairs (an *object*, like a Python `dict`)
- `[ ]` holds a list (an *array*)
- Strings use double quotes. Numbers, `true`, `false` and `null` don't.

Notice `"amount"` is sent as a **string** `"15000.00"`, not the number `15000.00`. That's on purpose; Lecture 4 explains why money should never be a floating-point number.

### 1.4 What an API is

An **API** (Application Programming Interface) is a list of requests a server promises to understand, and what it will send back. It's the restaurant's *menu*: you can only order what's on it.

LendFlow's API menu:

| Request | What it does |
| --- | --- |
| `POST /auth/token` | Log in, get a token |
| `POST /v1/applications` | Submit an application |
| `GET /v1/applications` | List applications |
| `GET /v1/applications/{id}` | Get one application |
| `POST /v1/applications/{id}/retry` | Try the credit check again |
| `POST /v1/applications/{id}/decision` | Underwriter approves/declines |
| `GET /v1/applications/{id}/audit` | See the history |
| `GET /healthz`, `/readyz`, `/metrics` | Health checks and numbers for the operations team |

`{id}` is a **path parameter**: a placeholder. `/v1/applications/APP-7F3A` fills it with `APP-7F3A`.

The `v1` means "version 1". If the API ever changes in a way that would break existing clients, you make `/v2/...` and leave `/v1` working.

### 1.5 REST

**REST** is a popular style for designing APIs. The main ideas:

- URLs name **things** (nouns): `/applications`, not `/submitApplication`
- HTTP methods say the **action**: `POST /applications` creates one
- Each request carries everything needed (like the login token), so the server doesn't need to remember you between requests. This is called being **stateless**.

LendFlow mostly follows REST. `/retry` and `/decision` are actions rather than things, which is a common, practical exception.

### 1.6 Microservices

A **monolith** is one big program that does everything. **Microservices** split the work into several small programs that talk over HTTP.

LendFlow has two:

| Service | Language | Job |
| --- | --- | --- |
| application-service | Python | Logins, applications, decisions, database |
| credit-bureau | Go | Pretends to be an outside company that gives credit scores |

Why split them? In a real bank, the credit bureau *is* a different company (like Equifax or TransUnion). You don't control it, it can be slow, and it can go down. Building it as a separate service lets you practise the hardest part of the job description: "partner integrations" that must keep working when the partner misbehaves.

### Check yourself

1. What's the difference between a 401 and a 403?
2. Why might a 404 be safer than a 403 when someone asks for another person's application?
3. Is a 422 the client's fault or the server's?
4. Why is application-service both a server and a client?
5. What does "stateless" mean?

---

## Lecture 2: Project tour

### 2.1 The folders

```
lendflow/
├── .github/workflows/ci.yml        # the CI/CD pipeline (Lecture 13)
├── docker-compose.yml              # runs both services together (Lecture 13)
├── scripts/demo.sh                 # a walkthrough you can run
├── docs/LECTURES.md                # this guide
└── services/
    ├── application-service/        # PYTHON
    │   ├── app/
    │   │   ├── __init__.py         # empty; marks "app" as a Python package
    │   │   ├── config.py           # settings from environment variables
    │   │   ├── decision.py         # the credit rules (pure logic)
    │   │   ├── models.py           # shapes of incoming/outgoing data
    │   │   ├── auth.py             # passwords, tokens, roles
    │   │   ├── db.py               # all database code
    │   │   ├── bureau_client.py    # how we call the credit bureau
    │   │   ├── observability.py    # logs and metrics
    │   │   └── main.py             # the web API; wires everything together
    │   ├── tests/                  # automated tests
    │   ├── requirements.txt        # libraries needed to run
    │   ├── requirements-dev.txt    # extra libraries for testing/linting
    │   ├── pyproject.toml          # settings for pytest and ruff
    │   └── Dockerfile
    └── credit-bureau/              # GO
        ├── go.mod                  # Go's project file
        ├── main.go                 # starts the server
        ├── server.go               # the request handlers
        ├── server_test.go
        └── Dockerfile
```

### 2.2 The most important design idea: layers

Each Python file has **one job**, and the files are arranged in layers:

| Layer | File | Knows about HTTP? | Knows about the database? |
| --- | --- | --- | --- |
| Web layer | `main.py` | Yes | Through `db.py` only |
| Validation | `models.py` | No | No |
| Business rules | `decision.py` | No | No |
| Data access | `db.py` | No | Yes |
| Outside services | `bureau_client.py` | Yes (as a client) | No |
| Security | `auth.py` | A little | No |

Why bother? Because each piece can be **understood, tested and changed alone**. For example, `decision.py` has no web or database code at all, so you can test the credit rules with plain function calls in milliseconds. If the bank switches from SQLite to PostgreSQL, only `db.py` changes. This idea is called **separation of concerns**, and interviewers love hearing it.

### 2.3 The life of one request

Follow Alice submitting a $15,000 loan. Find each step in the code as you read.

1. **Alice logs in.** She sends `POST /auth/token` with her username and password. `auth.authenticate()` checks the password; `auth.issue_token()` returns a signed token.
2. **She submits.** She sends `POST /v1/applications` with the token in the `Authorization` header and the loan details as JSON.
3. **Middleware runs first.** `observe()` in `main.py` gives the request a correlation ID and starts a timer.
4. **FastAPI checks the token.** `require_role(Role.APPLICANT)` decodes the token and confirms she's an applicant.
5. **FastAPI checks the body.** It turns the JSON into an `ApplicationCreate` object, running every rule in `models.py`. Any problem → 422, and our code never runs.
6. **Idempotency check.** If she sent an `Idempotency-Key` she already used, we return the existing application.
7. **Save it.** `repo.create()` inserts a row with status `SUBMITTED` and writes a `CREATED` audit event.
8. **Credit check.** `process()` calls `bureau.get_report()`, which sends an HTTP request to the Go service, with retries if it fails.
9. **Decide.** `decide()` in `decision.py` calculates the rate, payment and debt ratio, and returns APPROVED, DECLINED or REFERRED.
10. **Save the decision.** `repo.update()` stores the result and writes another audit event.
11. **Respond.** `ApplicationOut.from_row()` builds the safe response (no date of birth), and FastAPI turns it into JSON with status 201.
12. **Middleware finishes.** It records metrics, adds the `X-Correlation-ID` header and writes one log line.

If you can tell this story without notes, you can answer "walk me through your project."

### Check yourself

1. Which file would you change to add a new credit rule? Which file would you *not* need to touch?
2. At which step does a negative loan amount get rejected?
3. What happens at step 8 if the bureau is down? (Preview of Lecture 8.)

---
## Lecture 3: Python building blocks

Before reading the real files, learn the nine Python features they use. Each one gets a tiny example you can run in a Python shell (`py` in PowerShell).

### 3.1 Imports and packages

```python
import json                       # a whole module
from decimal import Decimal       # one name from a module
from .config import Settings      # the dot means "from this same package"
```

`app/` has an `__init__.py` file, which makes it a **package**: a folder Python can import from. Inside `app/main.py`, `from .db import Repository` means "the `db.py` next to me."

### 3.2 Type hints

```python
def monthly_payment_cents(principal_cents: int, apr: Decimal, term_months: int) -> int:
```

`principal_cents: int` says "this should be an int." `-> int` says "this returns an int." Python does **not** enforce hints when the program runs. They're for people, for VS Code's autocomplete, and for tools like FastAPI and Pydantic, which *do* read them to validate data.

`str | None` means "a string, or nothing." You'll see it for optional values.

`from __future__ import annotations` at the top of each file is a technical detail: it lets type hints refer to classes defined later in the file. Include it and move on.

### 3.3 Dataclasses

A **dataclass** is a quick way to make a class that just holds data:

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class User:
    username: str
    role: str

u = User("alice", "applicant")
print(u.username)      # alice
u.username = "bob"     # ERROR: frozen=True makes it read-only
```

Without `@dataclass` you'd have to write an `__init__` method by hand. `frozen=True` makes objects **immutable** (they can't change after creation), which prevents a whole class of bugs. Nobody can accidentally change who a user is halfway through a request.

### 3.4 Enums

An **enum** is a fixed set of named values:

```python
from enum import Enum

class Status(str, Enum):
    APPROVED = "APPROVED"
    DECLINED = "DECLINED"

Status.APPROVED            # use like this
Status("DECLINED")         # turn a string back into the enum
Status("MAYBE")            # ValueError: not a valid status
```

Why not just use strings? A typo like `"APROVED"` in plain text would silently create a bug. With an enum, `Status.APROVED` crashes immediately and VS Code underlines it. The `str` in `class Status(str, Enum)` makes each value behave like a string too, so it converts to JSON easily.

### 3.5 Decorators

A **decorator** is the `@something` line above a function. It wraps or registers the function:

```python
@app.get("/healthz")
def health():
    return {"status": "ok"}
```

This means: "FastAPI, when a `GET /healthz` request arrives, call `health()`." You'll use decorators constantly but rarely write your own.

### 3.6 Context managers (`with`)

```python
with open("notes.txt") as f:
    text = f.read()
# the file is closed here automatically, even if read() crashed
```

A **context manager** runs setup code before the block and cleanup code after, *always*, even after an error. `db.py` makes its own context manager so that every database connection is closed and every change is either saved or undone. You'll see how in Lecture 7.

### 3.7 Exceptions

```python
class BureauUnavailable(Exception):
    """The bureau is down. Safe to try again later."""

try:
    report = client.get_report(...)
except BureauUnavailable:
    # handle it: park the application
    ...
```

You can **define your own exception types** by subclassing `Exception`. That lets the caller react differently to different problems. LendFlow has two: `BureauError` (our request was wrong; don't retry) and `BureauUnavailable` (they're down; retry later).

`raise X from None` hides the original error from the traceback. Use it when the original detail is irrelevant or sensitive.

### 3.8 Decimal: money without rounding errors

Try this in Python:

```python
>>> 0.1 + 0.2
0.30000000000000004
```

Normal decimal numbers (`float`) are stored in binary and can't represent most cents exactly. Over thousands of loan payments, tiny errors add up to real money. Banks never use floats for money.

LendFlow uses two fixes together:

```python
from decimal import Decimal
Decimal("0.1") + Decimal("0.2")    # Decimal('0.3'), exact
```

1. **Store money as whole cents** (`int`): $15,000.00 is stored as `1500000`.
2. **Calculate with `Decimal`** when you need fractions, like interest rates.

Always create a Decimal from a **string**: `Decimal("6.99")`, never `Decimal(6.99)`, because the float would carry its error in.

### 3.9 f-strings and comprehensions

```python
name = "alice"
f"Hello {name}"                          # 'Hello alice'

[x * 2 for x in [1, 2, 3]]               # [2, 4, 6], a list comprehension
{k: v for k, v in d.items() if v}        # dict comprehension, keeps truthy values
```

### Write it yourself

Without looking, write:

1. A frozen dataclass `Loan` with `amount_cents: int` and `term_months: int`.
2. An enum `Role` with `APPLICANT` and `UNDERWRITER`.
3. A function `to_cents(d: Decimal) -> int` that turns `Decimal("15.50")` into `1550`. (Answer: `int(d * 100)`. The real code uses `int((d * 100).to_integral_value())` to be safe with odd inputs.)

### Check yourself

1. Why does `0.1 + 0.2` not equal `0.3` with floats?
2. What does `frozen=True` prevent?
3. Why use an enum instead of plain strings for status?

---

## Lecture 4: Settings and business rules (`config.py`, `decision.py`)

### 4.1 `config.py`: settings from the environment

```python
@dataclass(frozen=True)
class Settings:
    db_path: str = field(default_factory=lambda: os.getenv("DB_PATH", "lendflow.db"))
    jwt_secret: str = field(default_factory=lambda: os.getenv("JWT_SECRET", "dev-only-change-me-0123456789abcdef"))
    jwt_ttl_minutes: int = field(default_factory=lambda: int(os.getenv("JWT_TTL_MINUTES", "15")))
    bureau_url: str = field(default_factory=lambda: os.getenv("BUREAU_URL", "http://localhost:8081"))
    ...
```

**Concept: environment variables.** These are settings given to a program from outside, like `BUREAU_URL=http://credit-bureau:8081`. The same code then runs on your laptop, in Docker, and in Azure, with different settings each time, and **secrets never get written into the code** (or into Git). This is part of a well-known guideline called the *12-factor app*.

**Line by line:**

- `os.getenv("DB_PATH", "lendflow.db")`: read the variable `DB_PATH`; if it isn't set, use `"lendflow.db"`.
- `int(...)`: environment variables are always strings, so numbers must be converted.
- `field(default_factory=lambda: ...)`: a `lambda` is a tiny unnamed function. `default_factory` means "call this each time a `Settings` is created." Without it, the value would be read *once* when Python first loads the file, and tests couldn't change it.
- `frozen=True`: settings can't be changed after start-up.

Tests create their own settings: `Settings(db_path="test.db", jwt_secret="test-secret...")`. That's why settings are a class instead of global variables.

### 4.2 `decision.py`: the credit rules

This is the "business logic," the reason the system exists. It's written as **pure functions**: same input → same output, no database, no network, no clock. That makes it the easiest file to test and to explain.

#### The constants

```python
MIN_SCORE = 600
MAX_DTI = Decimal("0.44")         # hard decline above this
AUTO_APPROVE_DTI = Decimal("0.36")
AUTO_APPROVE_SCORE = 700
MAX_DELINQUENCIES = 3
```

Putting thresholds in named constants at the top, instead of writing `600` deep inside an `if`, means a risk manager's change ("raise the minimum to 620") is a one-line edit that anyone can find. Numbers with no name in code are called *magic numbers*; avoid them.

**Banking vocabulary:**

- **Credit score:** 300–900 in Canada. Higher = more reliable borrower.
- **DTI (debt-to-income ratio):** monthly debt payments ÷ monthly income. 0.36 means 36% of income already goes to debt. Lenders commonly use limits around 36% and 44%.
- **Delinquency:** a missed or late payment.
- **APR:** annual percentage rate, the yearly interest rate.

#### The statuses and the state machine

```python
class Status(str, Enum):
    SUBMITTED = "SUBMITTED"
    PENDING_BUREAU = "PENDING_BUREAU"
    REFERRED = "REFERRED"
    APPROVED = "APPROVED"
    DECLINED = "DECLINED"

TRANSITIONS: dict[Status, set[Status]] = {
    Status.SUBMITTED: {Status.PENDING_BUREAU, Status.REFERRED, Status.APPROVED, Status.DECLINED},
    Status.PENDING_BUREAU: {Status.PENDING_BUREAU, Status.REFERRED, Status.APPROVED, Status.DECLINED},
    Status.REFERRED: {Status.APPROVED, Status.DECLINED},
    Status.APPROVED: set(),
    Status.DECLINED: set(),
}

def can_transition(current: Status, new: Status) -> bool:
    return new in TRANSITIONS[current]
```

**Concept: a state machine.** An application is always in exactly one *state*, and only certain moves between states are allowed. `TRANSITIONS` is a dictionary: for each state, the set of states it may move to.

Read it like a map:

- `APPROVED: set()` means an approved application can go **nowhere**. Final decisions can't be quietly changed. In a bank, that's a compliance requirement.
- `REFERRED` can only become `APPROVED` or `DECLINED` (by an underwriter).
- `PENDING_BUREAU` can move to itself, because a retry can fail again.

`can_transition` is one line: "is the new state in the allowed set?" In `main.py`, a disallowed move returns **409 Conflict**.

#### The result types

```python
@dataclass(frozen=True)
class DecisionInput:
    credit_score: int
    delinquencies: int
    amount_cents: int
    term_months: int
    annual_income_cents: int
    monthly_debt_cents: int

@dataclass(frozen=True)
class Decision:
    status: Status
    apr: Decimal
    monthly_payment_cents: int
    dti: Decimal
    reasons: list[str] = field(default_factory=list)
```

Instead of a function with six loose parameters, the inputs are bundled into one object. That's easier to pass around and to build in tests. `reasons` uses `default_factory=list` because a plain `= []` default would be **shared by every object**, a classic Python trap.

#### Risk-based pricing

```python
def apr_for_score(score: int) -> Decimal:
    if score >= 760:
        return Decimal("6.99")
    if score >= 700:
        return Decimal("8.99")
    if score >= 650:
        return Decimal("11.99")
    return Decimal("14.99")
```

Better credit = lower interest rate. The checks go **from highest to lowest**, and each `return` exits the function, so a score of 800 returns at the first line and never reaches the others. If you reversed the order, everyone with 650+ would get 11.99%. The tests check the exact edges (760, 759, 700, 650, 649) for that reason.

#### The loan payment formula

```python
def monthly_payment_cents(principal_cents: int, apr: Decimal, term_months: int) -> int:
    principal = Decimal(principal_cents)
    r = apr / Decimal(100) / Decimal(12)
    if r == 0:
        payment = principal / term_months
    else:
        payment = principal * r / (1 - (1 + r) ** -term_months)
    return int(payment.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
```

This is the standard **amortization formula**, the one every bank uses for fixed monthly payments:

```
payment = P × r / (1 − (1 + r)^−n)

P = amount borrowed
r = monthly interest rate (APR ÷ 100 ÷ 12)
n = number of months
```

- `apr / 100 / 12`: 12% APR → 0.12 per year → 0.01 per month.
- `if r == 0`: avoids dividing by zero for a 0% loan; just split it evenly.
- `** -term_months`: `**` is "to the power of."
- `quantize(Decimal("1"), rounding=ROUND_HALF_UP)`: round to a whole number of cents, with .5 rounding up (the rounding people expect).

The test proves it: $10,000 over 12 months at 12% = $888.49, a textbook value.

#### The decision itself

```python
def decide(inp: DecisionInput) -> Decision:
    apr = apr_for_score(inp.credit_score)
    payment = monthly_payment_cents(inp.amount_cents, apr, inp.term_months)
    monthly_income = Decimal(inp.annual_income_cents) / 12
    dti = ((Decimal(inp.monthly_debt_cents) + payment) / monthly_income).quantize(Decimal("0.0001"))

    decline_reasons = []
    if inp.credit_score < MIN_SCORE:
        decline_reasons.append("CREDIT_SCORE_BELOW_MINIMUM")
    if inp.delinquencies >= MAX_DELINQUENCIES:
        decline_reasons.append("RECENT_DELINQUENCIES")
    if dti > MAX_DTI:
        decline_reasons.append("DEBT_TO_INCOME_TOO_HIGH")
    if decline_reasons:
        return Decision(Status.DECLINED, apr, payment, dti, decline_reasons)

    if inp.credit_score >= AUTO_APPROVE_SCORE and dti <= AUTO_APPROVE_DTI and inp.delinquencies == 0:
        return Decision(Status.APPROVED, apr, payment, dti, ["MEETS_AUTO_APPROVAL_CRITERIA"])

    refer_reasons = []
    ...
    return Decision(Status.REFERRED, apr, payment, dti, refer_reasons)
```

The logic has three stages:

1. **Calculate** the rate, payment and DTI. Note the DTI includes the *new* loan's payment, since that's what the person will actually owe.
2. **Decline checks.** All of them run, and every failure is collected in a list *before* deciding. This matters: banks need to be able to explain every decline, to the customer and to auditors, so you want every reason, not just the first.
3. **Approve** only when everything is clearly good. Otherwise, **refer** to a human, with the reasons it wasn't automatic.

This "decline / approve / refer the middle" pattern is how real automated underwriting works: machines handle the clear cases, people handle the judgment calls.

### Write it yourself

Close the file. Write `apr_for_score` and `monthly_payment_cents` from memory, then run the tests: `pytest tests/test_decision.py`. If they pass, you've written it correctly.

Then add a rule: decline if `term_months == 60` and the score is below 650 (reason `LONG_TERM_LOW_SCORE`). Write a test for it first.

### Check yourself

1. Why does `decide()` collect all decline reasons instead of returning at the first one?
2. What would break if `apr_for_score` checked `>= 650` first?
3. What does `TRANSITIONS[Status.APPROVED] = set()` guarantee?
4. Why is `decision.py` the easiest file to test?

---
## Lecture 5: Validating input (`models.py`)

### 5.1 Concept: never trust input

Anything that arrives over the network could be wrong, by accident or on purpose: a missing field, a negative loan, a 900-year-old applicant, a field called `"is_admin": true`. The rule is: **check everything at the edge**, the moment data enters, so the rest of your code can assume it's clean.

LendFlow uses **Pydantic**, a library where you describe the shape of valid data as a class, and it does all the checking for you.

### 5.2 A simple model

```python
class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)
```

- `BaseModel`: inheriting from it makes this a Pydantic model.
- `username: str`: the field must exist and be a string.
- `Field(min_length=1, max_length=64)`: extra rules. The maximum length stops someone sending a 10 MB "username" to slow the server down.

When FastAPI receives `{"username": "alice", "password": "alice-pass"}`, it builds a `LoginRequest`. If the data doesn't fit, it returns 422 with a message explaining which field failed, and your function never runs.

### 5.3 The loan application model

```python
class ApplicationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # reject unexpected fields

    amount: Decimal = Field(gt=0, le=Decimal("50000"), decimal_places=2,
                            description="Requested loan amount in CAD")
    term_months: Literal[12, 24, 36, 48, 60]
    annual_income: Decimal = Field(gt=0, le=Decimal("10000000"), decimal_places=2)
    monthly_debt_payments: Decimal = Field(ge=0, le=Decimal("1000000"), decimal_places=2)
    date_of_birth: date
    postal_code: str
```

| Code | Meaning |
| --- | --- |
| `extra="forbid"` | Any field we didn't list is an error. Stops people sneaking in extra data (the tests try `"sin"`). |
| `gt=0` / `ge=0` | Greater than 0 / greater than or equal to 0 |
| `le=Decimal("50000")` | At most $50,000 |
| `decimal_places=2` | No fractions of a cent |
| `Literal[12, 24, 36, 48, 60]` | Only these exact values are allowed |
| `date_of_birth: date` | Must be a real date like `"1995-04-12"`; Pydantic converts it to a Python `date` |
| `description=...` | Shows up in the `/docs` page |

### 5.4 Custom validators

Some rules can't be expressed with `Field`. For those, write a validator method:

```python
POSTAL_RE = re.compile(r"^[A-Za-z]\d[A-Za-z][ -]?\d[A-Za-z]\d$")

    @field_validator("postal_code")
    @classmethod
    def valid_postal(cls, v: str) -> str:
        if not POSTAL_RE.match(v):
            raise ValueError("must be a Canadian postal code, e.g. M3J 1P3")
        return v.upper()
```

**Regular expressions (regex)** describe text patterns. Read this one piece by piece:

| Piece | Matches |
| --- | --- |
| `^` | start of the text |
| `[A-Za-z]` | one letter |
| `\d` | one digit |
| `[A-Za-z]` | one letter |
| `[ -]?` | an optional space or dash |
| `\d[A-Za-z]\d` | digit, letter, digit |
| `$` | end of the text |

So `M3J 1P3`, `m3j1p3` and `M3J-1P3` pass; `90210` fails. The validator also **returns** `v.upper()`, so the stored value is always uppercase. Validators can clean data, not just reject it.

The age validator works the same way:

```python
        today = date.today()
        age = today.year - v.year - ((today.month, today.day) < (v.month, v.day))
```

The trick: `(today.month, today.day) < (v.month, v.day)` compares tuples. It's `True` (which counts as 1) if this year's birthday hasn't happened yet, so we subtract one year. Under 18 → rejected. Over 120 → rejected as implausible.

### 5.5 The response model: data minimization

```python
class ApplicationOut(BaseModel):
    """Response model. Note what is NOT here: date of birth and full postal code
    are never sent back out (data minimization)."""
    id: str
    owner: str
    status: str
    amount: Decimal
    ...
    postal_area: str
```

**Concept:** only send back what the client needs. The database holds the date of birth (needed for the credit check), but the response never includes it, and only shows the first 3 characters of the postal code. If a response is ever logged or leaked, less personal data is exposed. Privacy laws like Canada's PIPEDA expect this.

```python
    @classmethod
    def from_row(cls, row: dict) -> "ApplicationOut":
        cents = lambda v: None if v is None else (Decimal(v) / 100).quantize(Decimal("0.01"))
        return cls(
            id=row["id"], owner=row["owner"], status=row["status"],
            amount=cents(row["amount_cents"]), ...
            postal_area=row["postal_code"][:3],
```

`from_row` converts a database row (cents, full postal code) into the public shape (dollars, postal area). `@classmethod` means you call it on the class itself: `ApplicationOut.from_row(row)`. `row["postal_code"][:3]` is **slicing**: the first three characters.

### Write it yourself

Write an `UnderwriterDecision` model from memory: `decision` must be `"APPROVED"` or `"DECLINED"`, `note` must be 5–500 characters, and extra fields are forbidden. Compare with the real one.

### Check yourself

1. What status code does FastAPI return when Pydantic validation fails?
2. Why `extra="forbid"`?
3. Why does the response leave out the date of birth?

---

## Lecture 6: Logins and security (`auth.py`)

Security questions come up in almost every bank interview. This lecture covers the three parts: **storing passwords**, **proving who you are (authentication)**, and **checking what you're allowed to do (authorization)**.

### 6.1 Never store passwords

If a database of plain passwords leaks, every account is compromised, and people reuse passwords on other sites. Instead, store a **hash**: the output of a one-way function. You can turn a password into a hash, but not a hash back into a password.

```python
PBKDF2_ITERATIONS = 200_000

def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return f"{salt.hex()}${digest.hex()}"
```

- **Salt:** 16 random bytes, different for every user. Without it, two people with the password `password1` would have identical hashes, and attackers could use pre-computed tables. With a salt, every hash is unique.
- `secrets.token_bytes(16)`: the `secrets` module gives *cryptographically secure* randomness. Never use `random` for security.
- **PBKDF2 with 200,000 iterations:** it runs the hash 200,000 times on purpose. That takes a fraction of a second for one login, but makes guessing billions of passwords far too slow.
- `password.encode()`: hashing works on bytes, so the string is converted.
- The stored value is `salt$hash` in hex text, so we can recover the salt later.
- `200_000`: underscores in numbers are just for readability.

### 6.2 Checking a password

```python
def verify_password(password: str, stored: str) -> bool:
    salt_hex, digest_hex = stored.split("$")
    candidate = hash_password(password, bytes.fromhex(salt_hex)).split("$")[1]
    return hmac.compare_digest(candidate, digest_hex)
```

Split the stored value, hash the attempt **with the same salt**, and compare. `hmac.compare_digest` compares in **constant time**: it always takes the same time whether the first character differs or the last. A normal `==` stops at the first mismatch, and an attacker timing millions of attempts could learn the hash bit by bit. This is called a *timing attack*.

### 6.3 Authenticate: who are you?

```python
def authenticate(username: str, password: str) -> User | None:
    record = _USERS.get(username)
    if record is None:
        verify_password(password, hash_password("dummy"))
        return None
    stored, role = record
    return User(username, role) if verify_password(password, stored) else None
```

Look at the unknown-user branch. It does a pointless hash before returning. Why? If unknown usernames returned instantly and known ones took 0.2 seconds, an attacker could find out which usernames exist just by timing. Doing the same work either way hides that.

`_USERS` is a hard-coded dictionary of demo users. The leading underscore is a Python convention for "private to this file." In a real bank, users come from an **identity provider** like Microsoft Entra ID; the README says so.

### 6.4 Tokens: staying logged in

After logging in, the client shouldn't send the password with every request. Instead it gets a **token**: a signed note saying who you are.

LendFlow uses **JWT** (JSON Web Token). A JWT has three parts separated by dots: `header.payload.signature`.

```python
def issue_token(user: User, secret: str, ttl_minutes: int) -> str:
    now = datetime.now(timezone.utc)
    claims = {
        "sub": user.username,          # subject: who this is about
        "role": user.role.value,
        "iat": now,                    # issued at
        "exp": now + timedelta(minutes=ttl_minutes),   # expires
        "iss": "lendflow-application-service",          # issuer
    }
    return jwt.encode(claims, secret, algorithm="HS256")
```

The payload (the **claims**) is readable by anyone: it's only encoded, not encrypted, so **never put secrets in a JWT**. What stops someone editing `"role": "applicant"` to `"underwriter"` is the **signature**: a hash of the contents made with a secret key only the server knows. Change one character and the signature no longer matches.

The token expires after 15 minutes (`exp`), so a stolen token is only useful briefly.

### 6.5 Checking the token on each request

```python
_bearer = HTTPBearer(auto_error=False)

def current_user(request: Request, creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> User:
    unauthorized = HTTPException(status.HTTP_401_UNAUTHORIZED, detail="invalid or missing access token",
                                 headers={"WWW-Authenticate": "Bearer"})
    if creds is None:
        raise unauthorized
    try:
        claims = jwt.decode(
            creds.credentials,
            request.app.state.settings.jwt_secret,
            algorithms=["HS256"],
            issuer="lendflow-application-service",
            options={"require": ["exp", "sub", "role"]},
        )
        return User(claims["sub"], Role(claims["role"]))
    except (jwt.PyJWTError, ValueError):
        raise unauthorized from None
```

- `HTTPBearer` reads the header `Authorization: Bearer <token>`.
- `Depends(...)` is FastAPI's **dependency injection** (fully explained in Lecture 10). For now: "before running, get this value."
- `jwt.decode` checks the signature, the expiry and the issuer. Any problem raises an error → 401.
- `algorithms=["HS256"]`: **pinning the algorithm**. Some JWT libraries once trusted the token's own header to choose the algorithm, and attackers sent tokens saying `"alg": "none"` (no signature). Saying exactly which algorithm you accept closes that hole.
- `Role(claims["role"])` raises `ValueError` if the role is unknown, and that's caught too.
- `raise unauthorized from None`: one generic error for every failure. Don't tell attackers *why* their token failed.

### 6.6 Authorization: what may you do?

```python
def require_role(role: Role):
    def checker(user: User = Depends(current_user)) -> User:
        if user.role is not role:
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail=f"requires role '{role.value}'")
        return user
    return checker
```

This is a function that **builds and returns another function**. `require_role(Role.UNDERWRITER)` creates a checker that first gets the current user (401 if not logged in), then checks the role (403 if wrong). Routes use it like this:

```python
user: User = Depends(auth.require_role(Role.UNDERWRITER))
```

The pattern of a function returning a function is called a **closure**: `checker` "remembers" the `role` it was created with.

**Authentication vs. authorization, once more:** authentication = *who are you?* (401 if it fails). Authorization = *are you allowed?* (403 if it fails).

### Write it yourself

Write `hash_password` and `verify_password` from memory. Test them in a Python shell:

```python
h = hash_password("secret")
verify_password("secret", h)   # True
verify_password("wrong", h)    # False
```

### Check yourself

1. What is a salt and what attack does it prevent?
2. Why 200,000 iterations?
3. Can anyone read the contents of a JWT? What stops them changing it?
4. Why pin `algorithms=["HS256"]`?
5. What's a timing attack, and where does LendFlow defend against one? (Two places in Python, one in Go.)

---

## Lecture 7: Databases and SQL (`db.py`)

### 7.1 Concept: why a database

Variables vanish when a program stops. A **database** keeps data on disk, lets many requests read and write safely at once, and can search quickly.

LendFlow uses **SQLite**: a full SQL database stored in one file (`lendflow.db`), built into Python, nothing to install. Banks use bigger databases (PostgreSQL, SQL Server, DB2), but the SQL language is nearly identical.

### 7.2 Tables and the schema

A **table** is like a spreadsheet: columns are fields, rows are records. The **schema** defines the tables:

```sql
CREATE TABLE IF NOT EXISTS applications (
    id                    TEXT PRIMARY KEY,
    owner                 TEXT NOT NULL,
    idempotency_key       TEXT,
    status                TEXT NOT NULL,
    amount_cents          INTEGER NOT NULL CHECK (amount_cents > 0),
    ...
    reasons               TEXT NOT NULL DEFAULT '[]',
    created_at            TEXT NOT NULL,
    updated_at            TEXT NOT NULL,
    UNIQUE (owner, idempotency_key)
);
CREATE INDEX IF NOT EXISTS idx_applications_status ON applications (status);
```

| SQL | Meaning |
| --- | --- |
| `IF NOT EXISTS` | Safe to run every start-up; does nothing if the table is there |
| `PRIMARY KEY` | Unique ID for each row |
| `NOT NULL` | Must have a value |
| `CHECK (amount_cents > 0)` | The database itself refuses bad data, a second line of defence after Pydantic |
| `DEFAULT '[]'` | Value used if none is given |
| `UNIQUE (owner, idempotency_key)` | The same user can't use the same key twice. This is what makes idempotency reliable. |
| `CREATE INDEX ... (status)` | Like a book's index: makes "find all REFERRED" fast without reading every row |

`reasons` is a list, but SQLite has no list type, so it's stored as JSON text (`'["DTI_IN_REVIEW_BAND"]'`) and converted with `json.dumps` / `json.loads`.

The second table, `audit_events`, records every change: who, what, when. `REFERENCES applications (id)` is a **foreign key**: each event must belong to a real application. Banks must be able to show regulators exactly who decided what, and when.

### 7.3 The four basic SQL commands

```sql
INSERT INTO applications (id, owner, status) VALUES ('APP-1', 'alice', 'SUBMITTED');
SELECT * FROM applications WHERE owner = 'alice';
UPDATE applications SET status = 'APPROVED' WHERE id = 'APP-1';
DELETE FROM applications WHERE id = 'APP-1';
```

Together these are called **CRUD**: Create, Read, Update, Delete.

### 7.4 SQL injection, and how to prevent it

Never build SQL by gluing in user text:

```python
# DANGEROUS — never do this
c.execute(f"SELECT * FROM applications WHERE id = '{app_id}'")
```

If someone sends the ID `x' OR '1'='1`, the query becomes `WHERE id = 'x' OR '1'='1'`, which is true for every row, so they see everyone's applications. This is **SQL injection**, one of the most common real-world attacks.

The fix is **parameterized queries**. Put `?` placeholders in the SQL and pass the values separately:

```python
c.execute("SELECT * FROM applications WHERE id = ?", (app_id,))
```

The database treats the value as **data, never as SQL**, no matter what it contains. `(app_id,)` is a one-item tuple; the comma is required.

In `create()` and `update()` you'll see f-strings in SQL, which looks like it breaks the rule. Look closely: the f-string only inserts **column names**, which come from our own code, never from users. Values still go through `:name` placeholders. The comment in the code says so, because a reviewer would ask.

### 7.5 Connections and transactions

```python
    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=5)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
```

This is a home-made context manager (Lecture 3.6). `@contextmanager` turns a function with one `yield` into something you can use with `with`:

1. Everything **before `yield`** runs at the start of the `with` block: open the connection.
2. `yield conn` hands the connection to the code inside the `with` block.
3. If that code finishes, `conn.commit()` **saves** all changes.
4. If it raises an error, `conn.rollback()` **undoes** them all, and `raise` passes the error on.
5. `finally` always runs: close the connection.

**Concept: a transaction** is a group of changes that succeed or fail *together*. In `update()`, the status change and its audit event are written inside the same `with` block, so you can never end up with a decision that has no audit record, or the reverse. That's the "same transaction" point in the README.

Other details:

- `row_factory = sqlite3.Row`: rows behave like dictionaries (`row["status"]`) instead of tuples (`row[3]`).
- `PRAGMA foreign_keys = ON`: SQLite has foreign-key checks switched off by default; this switches them on.
- `timeout=5`: if another request is writing, wait up to 5 seconds instead of failing immediately.

### 7.6 The repository pattern

All SQL lives in the `Repository` class. The rest of the app calls plain methods like `repo.get(app_id)` and never sees SQL. This is the **repository pattern**: if you move to PostgreSQL, only this file changes.

The `list()` method shows how to build a query with optional filters safely:

```python
        clauses, params = [], []
        if owner:
            clauses.append("owner = ?")
            params.append(owner)
        if status:
            clauses.append("status = ?")
            params.append(status)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
```

It builds only the fixed text `owner = ?` in code, and collects the values separately, so injection is still impossible. `LIMIT ? OFFSET ?` gives **pagination**: 20 results at a time instead of a million.

### Write it yourself

Write a `get(app_id)` method and a `list_by_status(status)` method from memory, both parameterized. Then, in a Python shell, try the injection string against the safe version and confirm it returns nothing.

### Check yourself

1. What is SQL injection, and how do parameterized queries stop it?
2. What's a transaction? Why are the update and the audit event in the same one?
3. What does the `UNIQUE (owner, idempotency_key)` constraint guarantee?
4. Why are f-strings acceptable in `create()` but not for values?

---

## Lecture 8: Calling another service safely (`bureau_client.py`)

This is the most important lecture for this job. The posting mentions "partner integrations" and "reliability." Interviewers will ask what happens when a partner fails.

### 8.1 Concept: networks fail

When application-service calls the bureau, many things can go wrong: the bureau is restarting, the network drops a packet, the bureau is overloaded and takes 30 seconds, or it's completely down for an hour. Your code must **expect** all of these.

The client uses five techniques:

| Technique | Protects against |
| --- | --- |
| Timeout | A slow partner freezing our service |
| Retry | Brief, one-off failures |
| Backoff with jitter | Retries making an overloaded partner worse |
| No retry on 4xx | Wasting time repeating a request that can never work |
| Circuit breaker | Hammering a partner that's clearly down |

### 8.2 The two error types

```python
class BureauError(Exception):
    """Non-retryable error: our request was wrong (bug or bad data)."""

class BureauUnavailable(Exception):
    """Transient: partner is down or the circuit is open. Safe to retry later."""
```

The caller (`main.py`) reacts differently: `BureauUnavailable` → save the application as `PENDING_BUREAU`; `BureauError` → return 502, because something is genuinely wrong.

### 8.3 The HTTP client and the timeout

```python
        self._http = httpx.Client(base_url=base_url, timeout=timeout_s, transport=transport,
                                  headers={"X-Partner-Key": api_key})
```

- **httpx** is a library for sending HTTP requests (like the older `requests` library).
- `base_url`: every request path is added to this, so `.post("/v1/credit-reports")` goes to `http://credit-bureau:8081/v1/credit-reports`.
- `timeout=2.0`: give up after 2 seconds. Without a timeout, a stuck bureau would make our requests wait forever, and soon every worker in our service would be stuck waiting, so our service would go down too. This is called a **cascading failure**.
- `headers={"X-Partner-Key": ...}`: the API key sent with every request; it's how the bureau knows we're a real customer.
- `transport=transport`: normally `None`. Tests pass in a fake transport so no real network is used (Lecture 12).

### 8.4 The retry loop

```python
        for attempt in range(1, self.max_attempts + 1):
            try:
                resp = self._http.post("/v1/credit-reports", json=payload,
                                       headers={"X-Correlation-ID": correlation_id})
            except httpx.TransportError as exc:
                last_error = type(exc).__name__
            else:
                if resp.status_code == 200:
                    self.breaker.record_success()
                    ...
                    return CreditReport(body["report_id"], body["score"], ...)
                if resp.status_code < 500 and resp.status_code != 429:
                    raise BureauError(...)
                last_error = f"HTTP {resp.status_code}"

            if attempt < self.max_attempts:
                delay = self.backoff_base_s * (2 ** (attempt - 1))
                self._sleep(delay + random.uniform(0, delay / 2))

        self.breaker.record_failure()
        raise BureauUnavailable(...)
```

Walk through it slowly:

- `range(1, max_attempts + 1)` → attempts 1, 2, 3.
- `try / except / else`: the `else` block runs **only if no exception happened**. Network-level errors (timeout, connection refused) land in `except`; real HTTP responses land in `else`.
- **200** → success: reset the breaker and return the report.
- **Under 500 and not 429** (so 400, 401, 404, 422) → our request is wrong. Retrying would get the same answer, so raise `BureauError` immediately.
- **500+ or 429** ("too many requests") → temporary, so fall through to retry.
- After all attempts fail → count one failure on the breaker and raise `BureauUnavailable`.

**Exponential backoff:** wait 0.2s, then 0.4s, then 0.8s: `0.2 × 2^(attempt−1)`. Each wait doubles, giving a struggling partner more time to recover.

**Jitter:** `random.uniform(0, delay / 2)` adds a small random amount. If 1,000 clients all failed at the same moment and all retried at exactly 0.2s, they'd hit the partner at the same instant again. Randomness spreads them out.

`self._sleep` is `time.sleep` normally. Tests swap in `lambda s: None` so they don't actually wait.

### 8.5 The circuit breaker

Compare it to the breaker in your home's electrical panel: when something goes badly wrong, it cuts the power so things don't get worse.

```python
class CircuitBreaker:
    def __init__(self, failure_threshold: int = 5, reset_after_s: float = 30.0,
                 clock: Callable[[], float] = time.monotonic):
        self.failure_threshold = failure_threshold
        self.reset_after_s = reset_after_s
        self._clock = clock
        self._failures = 0
        self._opened_at: float | None = None
        self._lock = threading.Lock()
```

It has three states:

| State | Meaning | What happens to calls |
| --- | --- | --- |
| **closed** | Everything normal | Calls go through |
| **open** | 5 failures in a row; the partner looks down | Calls fail **instantly**, without contacting the partner |
| **half-open** | 30 seconds have passed since it opened | The next call is allowed through as a test |

```python
    @property
    def state(self) -> str:
        with self._lock:
            if self._opened_at is None:
                return "closed"
            if self._clock() - self._opened_at >= self.reset_after_s:
                return "half-open"
            return "open"
```

- `@property` lets you write `breaker.state` instead of `breaker.state()`.
- `self._opened_at` records *when* it opened. `None` means closed.
- If 30 seconds have passed → half-open. If the test call succeeds, `record_success()` sets `_opened_at = None` (closed). If it fails, `record_failure()` sets a new `_opened_at` (open again for another 30 seconds).
- `time.monotonic` is a clock that only moves forward. The normal clock can jump when the computer adjusts its time.
- `clock` is a parameter so tests can pass a fake clock and "move time forward" instantly.
- `threading.Lock()`: FastAPI runs several requests at the same time in different threads. Without a lock, two threads updating `_failures` at the same moment could lose a count. `with self._lock:` lets only one thread in at a time.

**Why it matters:** when the bureau is down, each application would otherwise wait through 3 attempts and backoff (about a second) before failing. With the breaker open, it fails in microseconds, the application is saved as `PENDING_BUREAU`, and the partner gets breathing room to recover.

### Write it yourself

This is the best exercise in the whole series. Write `CircuitBreaker` from memory: the `state` property, `allow()`, `record_success()` and `record_failure()`. Then run `pytest tests/test_bureau_client.py`.

### Check yourself

1. Why is a timeout essential? What's a cascading failure?
2. Why doesn't the client retry a 422?
3. What does jitter prevent?
4. Describe the three circuit-breaker states and what moves it between them.
5. Why does the breaker need a lock?

---
## Lecture 9: Logs and metrics (`observability.py`)

### 9.1 Concept: you can't fix what you can't see

When something breaks in production, you can't attach a debugger to a bank's live system. You rely on:

- **Logs:** a written record of what happened ("decision: DECLINED for APP-123")
- **Metrics:** counts and numbers over time ("12 bureau failures in the last minute")
- **Traces / correlation IDs:** a way to connect the log lines of one request across many services

Together these are called **observability**. The posting's "debug and resolve issues using logs, metrics" is exactly this.

### 9.2 Structured (JSON) logs

A normal log line is free text: `Decision made for APP-123: DECLINED`. A **structured** log is JSON:

```json
{"ts": "2026-11-13T05:05:13-0500", "level": "INFO", "msg": "decision", "correlation_id": "demo-trace-1", "application_id": "APP-A6E8", "decision": "DECLINED"}
```

Log tools (Splunk, Azure Monitor, Elasticsearch) can then search by field: "show me every DECLINED decision for correlation ID X." That's impossible to do reliably with free text.

```python
class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "correlation_id": correlation_id_var.get(),
        }
        entry.update({k: v for k, v in record.__dict__.items() if k not in _STD_ATTRS})
        return json.dumps(entry, default=str)
```

Python's built-in `logging` module calls `format()` for each log line. This version builds a dictionary and returns it as JSON.

The `entry.update(...)` line is what lets code add its own fields. In `main.py`:

```python
log.info("decision", extra={"application_id": row["id"], "decision": d.status.value})
```

The `extra` values become attributes on the log record. The comprehension copies every attribute that *isn't* one of Python's standard ones (`_STD_ATTRS`) into the JSON. `default=str` converts anything JSON can't handle (like a Decimal) to text instead of crashing.

**Log levels:** `DEBUG` < `INFO` < `WARNING` < `ERROR`. LendFlow logs normal events at INFO, bureau retries at WARNING, and crashes at ERROR (with `log.exception`, which also records the traceback).

### 9.3 Never log personal data

```python
def mask_postal(postal: str) -> str:
    return postal[:3].upper() + " ***"
```

Logs are copied to many systems and read by many people. LendFlow never logs dates of birth or full postal codes; only the area (`M3J ***`). This is the same data-minimization idea as Lecture 5.5.

### 9.4 Correlation IDs with `contextvars`

```python
correlation_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("correlation_id", default="")
```

**The problem:** many requests are handled at the same time. When `bureau_client.py` writes a log line deep inside a request, how does it know *which* request it's working for, without passing the ID through every function?

**The solution:** a **context variable**. It's like a global variable, except each request gets its own copy. The middleware in `main.py` sets it at the start of each request; anything that runs during that request can read it with `correlation_id_var.get()`; and the formatter automatically adds it to every log line.

The ID is also sent to the Go bureau in the `X-Correlation-ID` header, and the Go service logs it too. That's why, in Lab Part 7, one search finds lines from both services.

### 9.5 Metrics

```python
class Metrics:
    def __init__(self) -> None:
        self._counters: dict[tuple[str, tuple[tuple[str, str], ...]], int] = defaultdict(int)
        self._lock = threading.Lock()

    def inc(self, name: str, **labels: str) -> None:
        key = (name, tuple(sorted(labels.items())))
        with self._lock:
            self._counters[key] += 1
```

A **counter** is a number that only goes up: total requests, total approvals, total bureau failures. Monitoring systems sample it every few seconds and draw graphs, and alert when, say, failures spike.

- `**labels` collects keyword arguments into a dictionary: `metrics.inc("bureau_calls_total", outcome="success")` gives `labels = {"outcome": "success"}`.
- The key combines the name and the **sorted** labels, so `inc("x", a="1", b="2")` and `inc("x", b="2", a="1")` count as the same thing. Dictionaries can't be keys, so labels become a tuple.
- `defaultdict(int)` returns 0 for keys that don't exist yet, so `+= 1` works the first time.
- The lock again protects against two threads incrementing at once.

`render()` outputs the **Prometheus** text format, the standard that monitoring tools read:

```
bureau_calls_total{outcome="success"} 19
bureau_calls_total{outcome="unavailable"} 2
```

### Check yourself

1. Why JSON logs instead of plain text?
2. How does a log line written inside `bureau_client.py` get the right correlation ID?
3. What's the difference between a log and a metric?

---

## Lecture 10: The web API (`main.py`)

`main.py` connects every piece you've learned. Read it after the others.

### 10.1 What FastAPI does

**FastAPI** is a web framework: it handles receiving HTTP requests, finding the right function, converting JSON to Python objects and back, validating with Pydantic, and generating the `/docs` page. You write ordinary Python functions; FastAPI turns them into an API.

**uvicorn** is the **server** that actually listens on a network port and passes requests to FastAPI. That's why the run command is `uvicorn app.main:app`: "run the object called `app` in the module `app/main.py`."

### 10.2 The app factory

```python
def create_app(settings: Settings | None = None, bureau: BureauClient | None = None) -> FastAPI:
    settings = settings or Settings()
    ...
    return app

app = create_app()
```

Instead of creating the app at the top of the file with fixed settings, a function **builds** it. Real runs call `create_app()` with defaults. Tests call `create_app(test_settings, fake_bureau)` to get an app with a temporary database and a fake partner. This is the **factory pattern**, and it's what makes the API tests in Lecture 12 possible.

`settings or Settings()` means "use what was passed in; if nothing, make the default."

### 10.3 Lifespan: start-up and shutdown

```python
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configure_logging()
        app.state.settings = settings
        app.state.repo = Repository(settings.db_path)
        app.state.bureau = bureau or BureauClient(...)
        yield
        app.state.bureau.close()
```

Same `yield` pattern as the database context manager: code before `yield` runs once when the server starts; code after it runs when the server stops. `app.state` is a place to keep shared objects (settings, database, bureau client) so every request can reach them.

`async` means this function can pause while waiting, letting the server do other work. You don't need to master async for this project; the route functions are normal (`def`), and FastAPI runs them in a pool of threads.

### 10.4 Middleware: code that runs around every request

```python
    @app.middleware("http")
    async def observe(request: Request, call_next):
        cid = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
        token = correlation_id_var.set(cid)
        start = time.perf_counter()
        try:
            response = await call_next(request)
            route = request.scope.get("route")
            path = getattr(route, "path", "unmatched")
            metrics.inc("http_requests_total", method=request.method, path=path,
                        status=str(response.status_code))
            response.headers["X-Correlation-ID"] = cid
            log.info("request", extra={...})
            return response
        finally:
            correlation_id_var.reset(token)
```

**Middleware** is like airport security: everyone passes through it on the way in and out, whatever their destination.

1. Use the caller's correlation ID if they sent one; otherwise create a random one (`uuid.uuid4()`).
2. Store it in the context variable for this request.
3. Start a timer. `perf_counter()` is a precise stopwatch.
4. `await call_next(request)`: run the actual route function and wait for its response.
5. Record a metric. Note it uses the route **template** (`/v1/applications/{app_id}`), not the real path (`/v1/applications/APP-7F3A`). Otherwise every application ID would create a new metric line, and the monitoring system would fill up. That's called *unbounded cardinality*.
6. Add the ID to the response so the client can quote it when reporting a problem.
7. `finally: reset(...)`: clean up the context variable, always.

### 10.5 Hiding crashes from clients

```python
    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log.exception("unhandled error")
        return JSONResponse({"detail": "internal error", "correlation_id": correlation_id_var.get()},
                            status_code=500)
```

If any code crashes, the full error goes to the **logs** (for engineers), and the client only gets "internal error" plus the correlation ID. Stack traces can reveal file paths, library versions and logic that help attackers. Support staff can still find the exact error using the ID.

### 10.6 Dependency injection

```python
    def repo(request: Request) -> Repository:
        return request.app.state.repo

    @app.get("/v1/applications/{app_id}", response_model=ApplicationOut)
    def get_application(app_id: str,
                        user: User = Depends(auth.current_user),
                        r: Repository = Depends(repo)):
        return ApplicationOut.from_row(load_visible(r, app_id, user))
```

**Dependency injection** means a function *declares* what it needs, and someone else provides it. `Depends(auth.current_user)` says "before calling me, run `current_user` and give me the result." FastAPI runs the dependencies first, in order; if one raises an error (401, 403), the route never runs.

The benefits: security checks can't be forgotten (they're in the function signature), and code isn't repeated in every route.

FastAPI fills every parameter automatically, based on where it comes from:

| Parameter | Filled from |
| --- | --- |
| `app_id: str` | The `{app_id}` in the path |
| `body: ApplicationCreate` | The JSON body, validated by Pydantic |
| `status_filter: ... = Query(alias="status")` | The URL query: `?status=REFERRED` |
| `idempotency_key: ... = Header(...)` | The `Idempotency-Key` header |
| `user = Depends(...)` | A dependency function |
| `request: Request` | The raw request object |

`response_model=ApplicationOut` tells FastAPI the shape of the response. It filters the output to only those fields: a second safeguard against leaking data.

### 10.7 The submit route

```python
    @app.post("/v1/applications", response_model=ApplicationOut, status_code=201)
    def submit(body: ApplicationCreate, request: Request, response: Response,
               user: User = Depends(auth.require_role(Role.APPLICANT)),
               r: Repository = Depends(repo),
               idempotency_key: str | None = Header(default=None, max_length=64)):
        if idempotency_key:
            existing = r.find_by_idempotency_key(user.username, idempotency_key)
            if existing:
                response.status_code = status.HTTP_200_OK
                return ApplicationOut.from_row(existing)
        ...
        row = r.create({...}, actor=user.username)
        return ApplicationOut.from_row(process(request, row, actor="system"))
```

**Concept: idempotency.** An action is *idempotent* if doing it twice has the same effect as doing it once. Picture Alice's phone: she taps Submit, the request reaches the server and the application is saved, but the network drops before the response arrives. Her app retries. Without protection, she now has two loan applications. With an `Idempotency-Key`, the second request finds the first and returns it (200 instead of 201). Payment systems use exactly this.

`f"APP-{uuid.uuid4().hex[:12].upper()}"` makes a random, hard-to-guess ID. Sequential IDs like `APP-1`, `APP-2` would let people guess other applications' IDs.

### 10.8 `process()`: orchestration

`process()` calls the bureau, handles its two failure types (Lecture 8), runs `decide()` (Lecture 4), updates metrics and logs (Lecture 9), and saves the result (Lecture 7). It contains almost no logic of its own: it **coordinates** the other modules. That's what a well-layered design looks like.

### 10.9 `load_visible()`: ownership check

```python
    def load_visible(r: Repository, app_id: str, user: User) -> dict:
        row = r.get(app_id)
        if row is None or (user.role is Role.APPLICANT and row["owner"] != user.username):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "application not found")
        return row
```

Applicants can only see their own applications; underwriters can see all. "Doesn't exist" and "isn't yours" give the **same** 404, so nobody can test IDs to find out which exist. Forgetting this kind of ownership check is one of the most common real API security bugs (it's called *broken object-level authorization*).

### 10.10 Health, readiness and metrics

- `/healthz` (**liveness**): "is the process alive?" If it fails, Kubernetes or Azure restarts the container.
- `/readyz` (**readiness**): "can it do useful work?" It checks the database and reports the circuit-breaker state. If it fails, traffic is sent elsewhere but the container isn't restarted.
- `/metrics`: for the monitoring system.

### Write it yourself

Add a new route: `GET /v1/applications/{app_id}/status` that returns only `{"id": ..., "status": ...}`. It must require login and use `load_visible`. Write a test for it (after Lecture 12).

### Check yourself

1. What is middleware? Name three things LendFlow's middleware does.
2. Explain dependency injection in one sentence.
3. Why use an app factory?
4. What's idempotency, and how does LendFlow guarantee it?
5. What's the difference between `/healthz` and `/readyz`?

---

## Lecture 11: Go for beginners (the credit-bureau service)

### 11.1 Why Go

**Go** (or Golang) was created at Google for network services. It compiles to a single small program file with no dependencies, starts instantly, handles many requests at once easily, and has an excellent HTTP library built in. It is widely used for cloud services and APIs.

### 11.2 Go vs. Python: a quick translation table

| Idea | Python | Go |
| --- | --- | --- |
| Variable | `x = 5` | `x := 5` (new) / `x = 6` (change) |
| Function | `def add(a: int, b: int) -> int:` | `func add(a int, b int) int {` |
| Blocks | indentation | `{ }` braces |
| Class with data | `@dataclass class User:` | `type User struct { ... }` |
| Method | `def health(self, ...)` | `func (s *Server) health(...)` |
| None | `None` | `nil` |
| Errors | `raise` / `try` | functions *return* an `error`; check `if err != nil` |
| Public / private | `_name` is private by convention | **Capitalized** names are public; lowercase are private |
| Imports | `import json` | `import "encoding/json"` |
| Formatting | `black` / `ruff` | `gofmt` (built in, everyone uses it) |

Go is **statically typed**: every variable's type is fixed, and the compiler checks it *before* the program runs. Many mistakes Python only finds when the code runs, Go finds when you build it.

### 11.3 `main.go`: starting the server

```go
package main
```

Every Go file starts with its package. `main` is special: it's a program you can run, and it must have a `func main()`.

```go
func main() {
	logger := slog.New(slog.NewJSONHandler(os.Stdout, nil))

	cfg := Config{
		APIKey:      getenv("PARTNER_API_KEY", "dev-partner-key"),
		FailureRate: getenvFloat("FAILURE_RATE", 0.0),
		Latency:     time.Duration(getenvInt("LATENCY_MS", 0)) * time.Millisecond,
	}
	addr := ":" + getenv("PORT", "8081")
```

- `slog` is Go's built-in structured logger, here outputting JSON, just like the Python side.
- `Config{...}` creates a struct, naming each field.
- `time.Duration(...) * time.Millisecond`: Go has a real type for durations, so you can't accidentally mix up seconds and milliseconds.

```go
	srv := &http.Server{
		Addr:              addr,
		Handler:           NewServer(cfg, logger, nil).Routes(),
		ReadHeaderTimeout: 5 * time.Second,
	}
```

`&` creates a **pointer**: a reference to the value rather than a copy. `ReadHeaderTimeout` protects the bureau from clients that connect and then send data extremely slowly (an attack called *Slowloris*).

```go
	go func() {
		if err := srv.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			logger.Error("server error", "err", err)
			os.Exit(1)
		}
	}()
```

The `go` keyword starts a **goroutine**: a function running alongside the rest of the program, very cheaply. Here the server runs in the background so `main` can carry on and wait for a shutdown signal. `if err := ...; err != nil` is Go's standard error check: do something, and if it returned an error, handle it.

```go
	stop := make(chan os.Signal, 1)
	signal.Notify(stop, syscall.SIGINT, syscall.SIGTERM)
	<-stop
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	_ = srv.Shutdown(ctx)
```

**Graceful shutdown:**

- A **channel** (`chan`) is a pipe goroutines use to send values to each other. `signal.Notify` sends a value into `stop` when you press Ctrl+C (SIGINT) or Docker stops the container (SIGTERM).
- `<-stop` waits until something arrives.
- `srv.Shutdown(ctx)` stops accepting new requests but lets in-flight ones finish, for up to 10 seconds. Without it, deploying a new version would cut off requests halfway.
- `defer cancel()` runs `cancel()` when `main` returns, like Python's `finally`.
- `_ =` explicitly ignores a return value. Go makes you say so on purpose.

### 11.4 `server.go`: structs with JSON tags

```go
type CreditReportRequest struct {
	ApplicantID string `json:"applicant_id"`
	DateOfBirth string `json:"date_of_birth"`
	PostalCode  string `json:"postal_code"`
}
```

The text in backticks is a **struct tag**. It tells Go's JSON library that the field `ApplicantID` is called `applicant_id` in JSON. Fields are capitalized because only public fields can be converted to JSON.

### 11.5 The server and its routes

```go
type Server struct {
	cfg    Config
	log    *slog.Logger
	random func() float64
}

func (s *Server) Routes() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /healthz", s.health)
	mux.Handle("POST /v1/credit-reports", s.requireAPIKey(http.HandlerFunc(s.creditReport)))
	return s.logRequests(mux)
}
```

- `func (s *Server) Routes()` is a **method** on `Server`. `s` is like Python's `self`.
- `random func() float64`: a field holding a function. Tests replace it with one that always returns a chosen number, the same trick as the fake clock in Python.
- A **mux** (multiplexer) is a router: it matches `"POST /v1/credit-reports"` to a handler function. Method-plus-path patterns are supported since Go 1.22.
- Middleware is built by **wrapping**: `logRequests(mux)` wraps everything; `requireAPIKey(...)` wraps only the credit-report route. Each wrapper does its job and then calls the next.

### 11.6 A handler

```go
func (s *Server) creditReport(w http.ResponseWriter, r *http.Request) {
	if s.cfg.Latency > 0 {
		select {
		case <-time.After(s.cfg.Latency):
		case <-r.Context().Done():
			return
		}
	}
	if s.random() < s.cfg.FailureRate {
		writeJSON(w, http.StatusServiceUnavailable,
			apiError{"BUREAU_UNAVAILABLE", "upstream bureau temporarily unavailable"})
		return
	}
```

Every Go HTTP handler has the same two parameters: `w` to **write** the response, and `r`, the **request**.

- **Fake slowness:** `select` waits on whichever channel delivers first: the timer (`time.After`) or the caller giving up (`r.Context().Done()`, which fires when application-service hits its 2-second timeout). If the caller gave up, stop working; nobody is waiting for the answer.
- **Fake failures:** `random()` returns a number from 0 to 1. With `FailureRate` 0.2, about 20% of requests get a 503. This is **failure injection**: breaking things on purpose to prove the other side copes.

```go
	r.Body = http.MaxBytesReader(w, r.Body, 1<<16)
	var req CreditReportRequest
	dec := json.NewDecoder(r.Body)
	dec.DisallowUnknownFields()
	if err := dec.Decode(&req); err != nil {
		writeJSON(w, http.StatusBadRequest, apiError{"INVALID_JSON", "request body is not valid JSON"})
		return
	}
```

- `MaxBytesReader(..., 1<<16)`: refuse bodies over 64 KB (`1<<16` = 2^16 = 65,536). Stops memory-exhaustion attacks.
- `var req CreditReportRequest` declares an empty struct.
- `DisallowUnknownFields()`: the Go version of Pydantic's `extra="forbid"`.
- `Decode(&req)` fills the struct; `&req` passes a pointer so the decoder can change it.

### 11.7 Deterministic scores

```go
func buildReport(req CreditReportRequest) CreditReport {
	sum := sha256.Sum256([]byte(req.ApplicantID + "|" + req.DateOfBirth))
	n := binary.BigEndian.Uint64(sum[:8])
	return CreditReport{
		Score: 300 + int(n%601), // 300..900
		...
```

A real bureau looks up your history. The fake one turns your ID and birthdate into a score using a hash: **the same person always gets the same score**, which makes demos and tests repeatable.

- `sha256.Sum256(...)` makes a 32-byte fingerprint of the text.
- `binary.BigEndian.Uint64(sum[:8])` reads the first 8 bytes as one big whole number.
- `n % 601` gives 0–600 (`%` is the remainder after division); adding 300 gives 300–900.

### 11.8 API-key check with constant-time comparison

```go
func (s *Server) requireAPIKey(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		got := r.Header.Get("X-Partner-Key")
		if subtle.ConstantTimeCompare([]byte(got), []byte(s.cfg.APIKey)) != 1 {
			writeJSON(w, http.StatusUnauthorized, apiError{"UNAUTHORIZED", "missing or invalid partner key"})
			return
		}
		next.ServeHTTP(w, r)
	})
}
```

This middleware takes the next handler, and returns a new handler that checks the key first. `subtle.ConstantTimeCompare` is Go's version of Python's `hmac.compare_digest`: it prevents timing attacks (Lecture 6.2). If the key is right, `next.ServeHTTP(w, r)` passes the request along.

### 11.9 Recording the status code

```go
type statusRecorder struct {
	http.ResponseWriter
	status int
}

func (r *statusRecorder) WriteHeader(code int) {
	r.status = code
	r.ResponseWriter.WriteHeader(code)
}
```

Go's response writer doesn't let you read back which status code was sent. This struct **embeds** the real writer (`http.ResponseWriter` with no field name), so it has all the same methods, and overrides just `WriteHeader` to remember the code before passing it on. The logging middleware then logs the status. Embedding is Go's version of inheritance.

### Write it yourself

Write the `/healthz` handler and `writeJSON` from memory:

```go
func (s *Server) health(w http.ResponseWriter, _ *http.Request) {
	writeJSON(w, http.StatusOK, map[string]string{"status": "ok"})
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}
```

Note the order: headers must be set **before** `WriteHeader`, and the status before the body. After the body starts, headers can't change.

### Check yourself

1. How does Go handle errors differently from Python?
2. What's a goroutine? Where does `main.go` use one?
3. What does graceful shutdown protect against?
4. What are struct tags for?
5. Why does the handler check `r.Context().Done()`?

---
## Lecture 12: Automated testing

### 12.1 Concept: why test

A test is code that runs your code and checks the result. With 33 tests, you can change anything and know within one second whether you broke something. That's what makes it safe to work fast, and why CI runs them on every push.

The three kinds of test in LendFlow:

| Kind | Tests | Example | Speed |
| --- | --- | --- | --- |
| **Unit** | One function on its own | `decide()` with a low score | Microseconds |
| **Integration** | Several pieces together through HTTP | Submit, then underwriter approves | Milliseconds |
| **Resilience** | Behaviour when things fail | Bureau down → `PENDING_BUREAU` | Milliseconds |

### 12.2 pytest basics

```python
def test_low_score_is_declined():
    d = decide(make(credit_score=550))
    assert d.status is Status.DECLINED
    assert "CREDIT_SCORE_BELOW_MINIMUM" in d.reasons
```

- pytest finds files named `test_*.py` and runs every function named `test_*`.
- `assert` checks something is true. If not, the test fails and pytest shows both values.
- **Name tests as sentences** describing the behaviour. A failure report reading `test_low_score_is_declined FAILED` tells you what broke without opening the file.

The pattern inside almost every test is **Arrange, Act, Assert**: set up the input, run the code, check the result.

### 12.3 A helper for building inputs

```python
def make(**overrides) -> DecisionInput:
    base = dict(credit_score=780, delinquencies=0, amount_cents=1_500_000, term_months=36,
                annual_income_cents=8_500_000, monthly_debt_cents=40_000)
    return DecisionInput(**{**base, **overrides})
```

`make()` returns a "good" applicant, and each test changes only what it's testing: `make(credit_score=550)`. `{**base, **overrides}` merges two dictionaries, with the second winning. This keeps each test short and makes the one thing that matters stand out.

### 12.4 Testing many cases at once

```python
@pytest.mark.parametrize("score,apr", [(900, "6.99"), (760, "6.99"), (759, "8.99"),
                                       (700, "8.99"), (650, "11.99"), (649, "14.99")])
def test_risk_based_pricing_boundaries(score, apr):
    assert apr_for_score(score) == Decimal(apr)
```

`parametrize` runs the same test once per pair. Notice the values: 760 *and* 759, 650 *and* 649. Bugs hide at **boundaries** (`>` vs `>=`), so you test both sides of every edge. This is called *boundary value testing*. The planted bug in the lab was exactly a boundary mistake.

### 12.5 Fixtures

```python
@pytest.fixture
def client(tmp_path, fake_bureau):
    metrics.reset()
    settings = Settings(db_path=str(tmp_path / "test.db"), jwt_secret="test-secret-...", ...)
    bureau = BureauClient("http://bureau", "test-key", max_attempts=3,
                          transport=httpx.MockTransport(fake_bureau.handler),
                          breaker=CircuitBreaker(failure_threshold=2), sleep=lambda s: None)
    with TestClient(create_app(settings, bureau)) as c:
        yield c
```

A **fixture** is setup code that tests ask for by name. A test written as `def test_x(client):` automatically receives a ready-made client. pytest builds it fresh for **every** test, so tests never affect each other.

- `tmp_path` is a built-in fixture: a new empty folder per test. Each test gets its own database.
- `fake_bureau` is another fixture; fixtures can use other fixtures.
- `metrics.reset()` clears the counters so one test's numbers don't leak into the next.
- `create_app(settings, bureau)`: the app factory from Lecture 10.2, used exactly as intended.
- `TestClient` sends requests straight into the app without starting a real server or using the network.
- `yield c` hands the client to the test; code after `yield` would be cleanup.
- `sleep=lambda s: None`: retries don't actually wait, so tests stay fast.

Fixtures live in `conftest.py`, a special file pytest loads automatically.

### 12.6 Fakes: controlling the partner

```python
class FakeBureau:
    def __init__(self):
        self.score = 780
        self.delinquencies = 0
        self.fail_next = 0
        self.calls = 0

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        if self.fail_next > 0:
            self.fail_next -= 1
            return httpx.Response(503, json={"code": "BUREAU_UNAVAILABLE"})
        return httpx.Response(200, json={"report_id": "CR-TEST", "score": self.score, ...})
```

Tests shouldn't depend on a real network or a real partner. They'd be slow, and they'd fail when the partner is down. A **fake** is a simple stand-in you control. `httpx.MockTransport(fake_bureau.handler)` makes the real `BureauClient` send its requests to this function instead of the network, so the client code being tested is the real thing.

Tests then set up a scenario and check the behaviour:

```python
def test_transient_bureau_failure_is_retried_transparently(client, fake_bureau):
    fake_bureau.fail_next = 2   # client makes 3 attempts
    r = client.post("/v1/applications", json=VALID_APPLICATION, headers=login(client, "alice"))
    assert r.json()["status"] == "APPROVED"
    assert fake_bureau.calls == 3
```

"Fail twice, then work" → the application is still approved, and the fake proves the client tried exactly 3 times.

### 12.7 Testing security

```python
def test_tampered_token_is_rejected(client):
    forged = jwt.encode({"sub": "alice", "role": "underwriter", "exp": 9999999999,
                         "iss": "lendflow-application-service"},
                        "attacker-guessed-secret-0123456789abcdef", algorithm="HS256")
    r = client.get("/v1/applications", headers={"Authorization": f"Bearer {forged}"})
    assert r.status_code == 401
```

Good tests include **attacks**. This one plays an attacker making their own underwriter token with a guessed secret. It must be rejected. Write tests for what should *fail*, not only for what should work.

### 12.8 Go tests

```go
func TestCreditReport(t *testing.T) {
	tests := []struct {
		name   string
		key    string
		body   any
		status int
	}{
		{"valid request", testKey, validReq, http.StatusOK},
		{"missing key", "", validReq, http.StatusUnauthorized},
		...
	}
	h := newTestServer(0, 1)
	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			rr := post(t, h, tc.key, tc.body)
			if rr.Code != tc.status {
				t.Fatalf("status = %d, want %d (body: %s)", rr.Code, tc.status, rr.Body)
			}
		})
	}
}
```

- Go test files end in `_test.go`; test functions start with `Test` and take `t *testing.T`.
- This is a **table-driven test**, the standard Go style: a list of cases (an anonymous struct per row), then one loop. Adding a case is one line. It's the same idea as pytest's `parametrize`.
- `t.Run(tc.name, ...)` makes each row a named sub-test, so failures say which case broke.
- `httptest.NewRecorder()` (inside `post`) is a fake response writer that captures what the handler wrote, with no network.
- `t.Fatalf` fails the test with a formatted message. Go has no `assert`; you write the `if` yourself.
- `newTestServer(0, 1)` passes failure rate 0 and a fixed "random" number, so results never vary.

Run with `go test -cover ./...` (`./...` means "this folder and every folder under it").

### 12.9 Coverage

`pytest --cov=app` reports which lines the tests ran: about 98% here. Coverage shows what's **untested**, but 100% doesn't prove correctness: a test can run a line without checking its result. Treat it as a warning light, not a goal. CI fails the build below 90%.

### Write it yourself

Write these tests from memory:

1. A unit test: an applicant with 1 delinquency and a score of 780 is REFERRED.
2. An API test: Bob gets 404 for Alice's application.
3. A Go test case: an empty postal code returns 422.

### Check yourself

1. What's the difference between a unit and an integration test?
2. Why does every test get a fresh database?
3. What is a fake, and why not call the real bureau in tests?
4. Why test 759 *and* 760?
5. Does 100% coverage mean the code has no bugs?

---

## Lecture 13: Docker, docker-compose and CI/CD

### 13.1 Concept: "it works on my machine"

Your code needs a specific Python version, specific libraries, specific settings. A colleague's laptop, the CI server and Azure might all differ. A **container** packages your app *with* everything it needs, so it runs the same everywhere.

- An **image** is the package: a read-only snapshot of a small Linux system plus your app. It's like a recipe, already cooked and frozen.
- A **container** is a running copy of an image.
- A **Dockerfile** is the instructions for building an image.

### 13.2 The Python Dockerfile

```dockerfile
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

RUN useradd --create-home --uid 10001 appuser && mkdir /data && chown appuser /data
USER appuser
ENV DB_PATH=/data/lendflow.db

EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/healthz')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
```

| Line | Meaning |
| --- | --- |
| `FROM python:3.12-slim` | Start from an official small image with Python installed |
| `ENV PYTHONUNBUFFERED=1` | Print logs immediately instead of holding them in a buffer |
| `WORKDIR /app` | Work in the `/app` folder inside the image |
| `COPY requirements.txt .` then `RUN pip install` | Install libraries **before** copying the code. Docker caches each step, so changing your code doesn't reinstall every library. Builds go from minutes to seconds. |
| `COPY app ./app` | Copy your code in |
| `useradd ... USER appuser` | Don't run as `root`. If an attacker breaks in, they get a powerless user. |
| `EXPOSE 8080` | Documents the port the app listens on |
| `HEALTHCHECK` | Docker regularly calls `/healthz` to know if the app is healthy |
| `CMD [...]` | The command run when a container starts. `--host 0.0.0.0` listens on all network interfaces; `127.0.0.1` would only accept connections from inside the container. |

### 13.3 The Go Dockerfile: multi-stage builds

```dockerfile
FROM golang:1.22-alpine AS build
WORKDIR /src
COPY go.mod ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /out/credit-bureau .

FROM gcr.io/distroless/static-debian12:nonroot
COPY --from=build /out/credit-bureau /credit-bureau
EXPOSE 8081
USER nonroot:nonroot
ENTRYPOINT ["/credit-bureau"]
```

There are **two** `FROM` lines. Stage 1 (`build`) has the whole Go compiler (hundreds of MB) and compiles the program. Stage 2 starts from **distroless**, an image with almost nothing in it (no shell, no package manager), and copies in only the finished program. The final image is a few MB, and an attacker who breaks in finds no tools to use.

`CGO_ENABLED=0` builds a fully self-contained program. `-ldflags="-s -w"` strips debugging info to make it smaller.

### 13.4 docker-compose: running several containers

```yaml
services:
  credit-bureau:
    build: ./services/credit-bureau
    environment:
      PARTNER_API_KEY: ${PARTNER_API_KEY:-dev-partner-key}
      FAILURE_RATE: ${FAILURE_RATE:-0.2}
      LATENCY_MS: ${LATENCY_MS:-150}
    ports: ["8081:8081"]

  application-service:
    build: ./services/application-service
    depends_on: [credit-bureau]
    environment:
      BUREAU_URL: http://credit-bureau:8081
      ...
    ports: ["8080:8080"]
    volumes: ["app-data:/data"]

volumes:
  app-data:
```

- `build:` the folder with the Dockerfile.
- `environment:` the environment variables from Lecture 4.1. `${FAILURE_RATE:-0.2}` means "use the `FAILURE_RATE` from my terminal if set, otherwise 0.2." That's how you changed it in Lab Part 7.
- `ports: ["8080:8080"]`: *your PC's port : the container's port*. It makes the container reachable at `localhost:8080`.
- `BUREAU_URL: http://credit-bureau:8081`: compose puts both containers on a private network where **each service's name works as its hostname**.
- `depends_on`: start the bureau first.
- `volumes:` a **volume** is storage that survives when the container is deleted. Without it, every `docker compose down` would erase the database.

### 13.5 CI/CD

**CI (continuous integration):** every push is automatically built and tested, so problems are found in minutes, not weeks later. **CD (continuous delivery/deployment):** passing builds are automatically packaged, and possibly deployed.

```yaml
on:
  push:
    branches: [main]
  pull_request:

jobs:
  credit-bureau:
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: services/credit-bureau
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-go@v5
        with:
          go-version: "1.22"
      - name: Check formatting
        run: test -z "$(gofmt -l .)"
      - run: go vet ./...
      - run: go test -race -cover ./...
      - run: go build ./...
  ...
  docker:
    needs: [credit-bureau, application-service]
    steps:
      - uses: actions/checkout@v4
      - run: docker compose build
```

Reading the file from the top:

| Part | Meaning |
| --- | --- |
| `on:` | When to run: pushes to `main`, and every pull request |
| `jobs:` | Separate tasks. They run **in parallel** on fresh virtual machines unless `needs` says otherwise |
| `runs-on: ubuntu-latest` | The machine type GitHub provides |
| `uses: actions/checkout@v4` | A ready-made step that downloads your code |
| `uses: actions/setup-go@v5` | Installs Go |
| `test -z "$(gofmt -l .)"` | `gofmt -l` lists badly formatted files; `test -z` fails if that list isn't empty |
| `go vet` | Finds suspicious code that compiles but is probably wrong |
| `go test -race` | Also detects two goroutines touching the same data unsafely |
| `--cov-fail-under=90` (Python job) | Fails the build if coverage drops below 90% |
| `needs: [...]` | Docker builds only run after both test jobs pass |

YAML uses **indentation** for structure, like Python. A wrong indent breaks the file.

Combined with branch protection (Lab Part 4), nothing reaches `main` without passing every check. That's the "quality gate" enterprise teams depend on.

### Check yourself

1. What's the difference between an image and a container?
2. Why copy `requirements.txt` before the code?
3. Why not run containers as root?
4. What does a multi-stage build achieve?
5. How does application-service find the bureau inside compose?
6. What's the difference between CI and CD?

---

## Lecture 14: Rebuild it from scratch

The best proof that you understand a project is building it again. Here's the order, from the inside out: each step depends only on steps before it, and you can test each one before moving on.

### 14.1 Build order

| Step | Write | Test it by | Time |
| --- | --- | --- | --- |
| 1 | Empty folders, `requirements.txt`, a virtual environment | `pip install` works | 15 min |
| 2 | `decision.py`: constants, `apr_for_score`, `monthly_payment_cents`, `decide` | `test_decision.py` | 1.5 h |
| 3 | `models.py`: `ApplicationCreate` with validators | Creating models in a Python shell with bad values | 45 min |
| 4 | `config.py` | Printing `Settings()` | 10 min |
| 5 | `db.py`: schema, `_conn`, `create`, `get`, `update` | A quick script that saves and reads a row | 1.5 h |
| 6 | `main.py` v1: app factory, `/healthz`, submit and get, **no auth, fake score of 750** | `/docs` in the browser | 1 h |
| 7 | `auth.py`, then add `Depends` to routes | Logging in through `/docs` | 1.5 h |
| 8 | Go `server.go` + `main.go` | `curl` to `localhost:8081` | 2 h |
| 9 | `bureau_client.py`: first without retries, then add retries, then the breaker | `test_bureau_client.py` after each addition | 2 h |
| 10 | Replace the fake score in `main.py` with the real client | Both services running together | 30 min |
| 11 | `observability.py` and the middleware | Reading the JSON logs | 1 h |
| 12 | `conftest.py` and the API tests | `pytest` | 1.5 h |
| 13 | Dockerfiles, compose, CI | `docker compose up`; green CI | 1.5 h |

About 16 hours in total: two weekends, or a week of evenings.

**Key habit:** after every step, run it and commit. `git commit -m "Add decision engine with tests"`. Small working steps are how professionals work, and your commit history becomes evidence of how you built it.

### 14.2 How to rebuild without copying

1. Read the lecture for the file.
2. Close the original.
3. Write the file from your understanding. Use the "Check yourself" answers as a spec.
4. Run the original tests against your version.
5. Only then compare with the original, and note every difference: is yours worse, or just different?

Getting stuck and working it out yourself is the learning. Being able to say "I rebuilt it from scratch to make sure I understood every part" is also a strong interview answer.

### 14.3 Practice drills

Once you've rebuilt it, try these. Each is a realistic small ticket you might get in your first months at a bank.

1. **New field:** add `employment_status` (`EMPLOYED`, `SELF_EMPLOYED`, `UNEMPLOYED`) to applications. Unemployed → REFERRED. Touches: models, db schema, decision, tests.
2. **New endpoint:** `GET /v1/stats` for underwriters: count of applications per status. Practises SQL `GROUP BY`.
3. **Rate limiting:** block a username after 5 failed logins in 10 minutes. Practises state and time.
4. **Go:** add a `GET /v1/credit-reports/{applicant_id}/history` endpoint returning a fixed list. Practises Go routing and path values (`r.PathValue("applicant_id")`).
5. **Swap the database:** move from SQLite to PostgreSQL in Docker. Only `db.py` and compose should change. This proves the repository pattern works.
6. **Background retry:** a loop that retries every `PENDING_BUREAU` application each minute.

### 14.4 What to say in an interview

If asked "did you write this yourself?", answer honestly: you built it with an AI assistant as a learning project, then studied every file, rebuilt the parts, and extended it with your own features. Then *show* it by explaining any file they pick. Hiring managers care that you understand and can change the code; the lectures above are how you get there.

---

## Glossary

| Term | Meaning |
| --- | --- |
| **API** | The set of requests a server accepts and the responses it gives |
| **APR** | Annual percentage rate: yearly interest |
| **Amortization** | Paying off a loan in equal monthly payments covering interest and principal |
| **Audit trail** | A permanent record of who changed what, and when |
| **Authentication** | Proving who you are (fails with 401) |
| **Authorization** | Checking what you may do (fails with 403) |
| **Backoff** | Waiting longer between each retry |
| **Boundary testing** | Testing values right at and around each limit |
| **Branch** | A separate line of work in Git |
| **Cardinality** | How many different values a metric label can have |
| **Cascading failure** | One slow or broken service dragging down the services that call it |
| **CI/CD** | Automatically building and testing every change / packaging and deploying it |
| **Circuit breaker** | Stops calling a failing service for a while, so calls fail fast |
| **Claim** | A piece of information inside a JWT, like `sub` or `exp` |
| **Closure** | A function that remembers variables from where it was created |
| **Constant time** | Taking the same time regardless of input, to prevent timing attacks |
| **Container / image** | A running packaged app / the package itself |
| **Context manager** | An object used with `with` that guarantees setup and cleanup |
| **Correlation ID** | An ID carried through every service a request touches, to connect their logs |
| **CRUD** | Create, Read, Update, Delete |
| **Dataclass** | A Python class made mainly to hold data |
| **Decorator** | An `@name` line that wraps or registers a function |
| **Delinquency** | A missed or late payment |
| **Dependency injection** | A function declares what it needs, and the framework supplies it |
| **Distroless** | A container image with nothing but your program |
| **DTI** | Debt-to-income ratio: monthly debts ÷ monthly income |
| **Endpoint / route** | One method + path the API accepts, like `POST /v1/applications` |
| **Enum** | A fixed set of named values |
| **Environment variable** | A setting given to a program from outside |
| **Failure injection** | Making a system fail on purpose to test how others cope |
| **Fake** | A simple stand-in for a real dependency, used in tests |
| **Fixture** | Reusable setup code that pytest gives to tests |
| **Foreign key** | A column that must match a row in another table |
| **Goroutine** | A lightweight function running concurrently in Go |
| **Graceful shutdown** | Finishing in-flight requests before stopping |
| **Hash** | A one-way fingerprint of data |
| **Idempotency** | Doing something twice has the same effect as once |
| **Index (database)** | A structure that makes searching a column fast |
| **Jitter** | Random extra delay so many clients don't retry in sync |
| **JSON** | The text data format used between services |
| **JWT** | JSON Web Token: a signed token carrying claims |
| **Liveness / readiness** | "Is it running?" / "Can it serve traffic?" |
| **Microservice** | A small, separately running service with one job |
| **Middleware** | Code that runs around every request |
| **Mux / router** | Matches a request's method and path to a handler |
| **Parameterized query** | SQL with placeholders, so values can't be run as SQL |
| **Pure function** | Same input always gives the same output, with no side effects |
| **Repository pattern** | Keeping all database code in one class |
| **REST** | An API style using nouns in URLs and HTTP methods as verbs |
| **Rollback / commit** | Undo / save a transaction's changes |
| **Salt** | Random data mixed into a password before hashing |
| **Schema** | The definition of the database's tables and columns |
| **SQL injection** | An attack where input is run as SQL |
| **State machine** | A set of states and the allowed moves between them |
| **Stateless** | Each request carries everything needed; the server remembers nothing between them |
| **Status code** | The three-digit result number of an HTTP response |
| **Struct tag** | Go metadata like `json:"applicant_id"` |
| **Timing attack** | Learning secrets by measuring how long comparisons take |
| **Transaction** | A group of database changes that succeed or fail together |
| **Validation** | Checking input is acceptable before using it |
| **Volume** | Container storage that survives the container being deleted |
