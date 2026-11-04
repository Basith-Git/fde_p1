# Beginner Guide to the Project

This guide explains the project files we have discussed so far: data models, repository and queue interfaces, Python dependencies, Docker Compose, service clients, and the FastAPI application. It assumes you are new to Python and Docker.

## 1. Big Picture

This project is a small insurance-claim application. A person or another program sends claim details to it. The app checks those details, puts the claim in a waiting line, and can use pretend local services while you are learning or testing.

### A few words in plain English

- **API**: a way for one program to ask another program to do something. Think of it like a service counter: you send a request and get an answer.
- **JSON**: a common text format for sending information between programs. It looks a little like a Python dictionary.
- **Route**: a web address plus an action, such as sending a claim to `/api/v1/claims/ingest`.
- **Check / validation**: making sure the information is present and follows the rules.
- **Queue**: a waiting line for work. The API can place a claim in the line so it can be handled later.
- **Interface**: a list of jobs a kind of component promises to do. It is like a job description; another class supplies the actual work.
- **Environment variable**: a setting stored outside the Python code, so you can change an address or option without editing the code.
- **Container**: a packaged program running under Docker, separate from your regular Windows programs.

### Plain-English map of the project files

This is the short version of what each file does. The numbered sections below give more detail and examples.

| File or folder | In everyday words |
| --- | --- |
| `requirements.txt` | The shopping list of Python add-ons the project needs. |
| `docker-compose.yml` | Instructions for Docker to start the local Floci and WireMock helper programs. |
| `app/api/main.py` | Starts the web app, connects its routes, and provides a simple health check. |
| `app/api/router.py` | Receives a new claim, checks it, asks for it to be queued, and replies to the caller. |
| `app/api/dependencies.py` | Chooses which queue, identity-check, and policy-data objects the app should use. |
| `app/core/models.py` | Describes what a claim, policy, and triage result should look like. |
| `app/core/ports/queue_client.py` | Says what a queue sender must be able to do, without choosing how it sends. |
| `app/core/ports/legacy_client.py` | Says what an identity-check service must be able to do. |
| `app/core/ports/policy_repository.py` | Says what a policy lookup must be able to do. |
| `app/data/sqs_client.py` | Sends a claim to the local SQS-style waiting line in Floci. |
| `app/data/legacy_client.py` | Asks WireMock whether a tenant and policy are verified. |
| `app/data/supabase_repo.py` | Supplies pretend policy data; despite the name, this code currently returns fixed sample data rather than querying Supabase. |
| `wiremock/mappings/legacy_verify.json` | Tells WireMock what answer to give when the identity-check URL is requested. |
| `scripts/bootstrap.ps1` | Uses the AWS command-line tool to create the local queues Floci needs. |
| `errors/solution.txt` | A troubleshooting note for when Windows cannot find the `aws` command. |
| `frontend/` | This folder is currently empty, so there is no frontend file to explain yet. |

The `fdep1/` folder is the project's Python virtual environment. It holds installed packages for this project; it is not where the app's own source code lives.

A useful distinction:

- **Model**: describes the shape and validation rules for data.
- **Interface / abstract class**: describes what a component must do, without providing its real implementation.
- **Client / repository implementation**: contains code that communicates with another service or data store.
- **Dependency**: a library installed so Python code can use its features.
- **Container**: an isolated running program managed by Docker.

## 2. Data Models: `app/core/models.py`

The models use Pydantic. Think of each model as a form: it names the fields that should be present and checks that their values have the expected types and rules.

```python
from pydantic import BaseModel, Field
from typing import Literal, List
```

- `from ... import ...` makes named tools available from another Python module.
- `BaseModel` is the Pydantic base class that provides data parsing and validation.
- `Field` lets a model field have extra rules or descriptive information.
- `Literal` restricts a value to specific choices.
- `List` describes a list type. In this file, `List[str]` means a list of strings.

### `ClaimRequest`

```python
class ClaimRequest(BaseModel):
    claim_id: str = Field(..., description="Unique identifier for the claim")
    tenant_id: str = Field(..., description="ID of the insurance client")
    policy_id: str = Field(..., description="Policy number associated with the claim")
    claim_amount: float = Field(..., gt=0, description="Requested claim amount in USD")
    incident_description: str = Field(..., description="Unstructured text describing the loss")
```

- `class ClaimRequest(BaseModel):` defines a Pydantic model named `ClaimRequest`.
- Each line inside the class defines a field.
- The part after `:` is a type hint: `str` means text and `float` means a number that can have a decimal part.
- `Field(...)` adds validation settings or a description to a field.
- The three dots, `...`, are Python's Ellipsis value. Pydantic uses it here to mean the value is required and has no default.
- `description=...` is explanatory metadata, useful for documentation and API tools; it is not a validation rule.
- `gt=0` means the value must be greater than zero. A zero or negative claim amount is rejected.

So, a valid `ClaimRequest` needs all five fields, and `claim_amount` must be positive.

### `PolicyContext`

```python
class PolicyContext(BaseModel):
    policy_id: str
    coverage_limit: float
    active_clauses: List[str]
```

This model describes policy information used by the application:

- `policy_id` is the policy's identifier, as text.
- `coverage_limit` is the maximum covered amount, as a number.
- `active_clauses` is a list of text values describing or identifying clauses that apply.

These fields are required too. In Pydantic, a field without a default is required even if it does not use `Field(...)`.

Example list value:

```python
["FIRE_COVER", "WATER_DAMAGE"]
```

### `TriageDecision`

```python
class TriageDecision(BaseModel):
    claim_id: str
    decision: Literal["APPROVE", "DENY", "HUMAN_REVIEW"]
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    primary_reason: str
    policy_clauses_cited: List[str]
```

This model describes the result of evaluating a claim:

- `claim_id` identifies the claim the result belongs to.
- `decision` must be exactly `"APPROVE"`, `"DENY"`, or `"HUMAN_REVIEW"`. `Literal[...]` prevents other strings from being used.
- `confidence_score` is required. `ge=0.0` means greater than or equal to zero; `le=1.0` means less than or equal to one. Together, they set a range from 0 through 1.
- `primary_reason` is a text explanation of the decision.
- `policy_clauses_cited` is a list of text values naming clauses considered.

Pydantic checks model data when it is created. For example, a decision of `"MAYBE"` or a confidence score of `1.5` does not meet these rules.

## 3. Policy Repository Interface: `app/core/ports/policy_repository.py`

```python
from abc import ABC, abstractmethod
from app.core.models import PolicyContext
```

- `abc` is Python's built-in module for creating abstract base classes.
- `ABC` is the base class used to make an abstract class.
- `abstractmethod` marks a method that child classes are required to implement.
- `PolicyContext` is imported because the method below says it returns that model.

```python
class AbstractPolicyRepository(ABC):
    """Interface contract for policy data retrieval."""
```

This defines an abstract class named `AbstractPolicyRepository`. It acts like a contract or plug shape: it says what a policy repository must provide, but does not say how it gets the data. The text between triple quotes is a docstring, a description for people and documentation tools.

```python
    @abstractmethod
    async def get_policy_context(self, policy_id: str, tenant_id: str) -> PolicyContext:
        """Retrieves exact coverage limits and clauses for a specific policy."""
        pass
```

- `@abstractmethod` is a decorator. It changes how Python treats the method below it: a usable child class must implement the method.
- `async def` defines an asynchronous method, suitable for work that may wait on a database or network request.
- `self` refers to the current object. Python supplies it when a method is called on an object.
- `policy_id: str` and `tenant_id: str` are parameters expected to contain text.
- `-> PolicyContext` is a return type hint: implementations are expected to return a `PolicyContext`.
- `pass` is a placeholder that does nothing. It is used because this abstract class describes the method instead of performing the lookup itself.

A concrete repository class would inherit from `AbstractPolicyRepository` and write the actual lookup code. That implementation could use a database, an API, or a test fake while the rest of the application continues to use the same contract.

## 4. Dependencies: `requirements.txt`

This file lists Python packages the project needs. Install them with:

```powershell
python -m pip install -r requirements.txt
```

The `>=` symbol means "this version or newer." For example, `fastapi>=0.110.0` allows version 0.110.0 or a newer compatible release. It does not pin the project to exactly one version.

| Package | Purpose |
| --- | --- |
| `fastapi` | Framework for defining web API endpoints. |
| `uvicorn[standard]` | Server used to run an ASGI application such as FastAPI; `[standard]` requests extra supporting packages. |
| `pydantic` | Defines and validates structured data models. |
| `pydantic-settings` | Helps load application settings, often from environment variables. |
| `boto3` | AWS's Python SDK; commonly used to access services such as SQS and S3. |
| `httpx` | Makes HTTP requests, including asynchronous requests, as used by the WireMock client. |
| `supabase` | Python client for communicating with Supabase. |
| `structlog` | Provides structured application logging. |
| `tenacity` | Helps retry operations that fail temporarily, such as network calls. |
| `python-dotenv` | Loads values from a `.env` file into environment variables. |
| `pytest` | Runs automated Python tests. |
| `pytest-asyncio` | Lets pytest run and test asynchronous functions. |

This file is a package list, not Python code. Keeping it in the project helps developers install the same categories of tools. Because versions are specified with `>=`, a separate lock file would be needed if the team wanted to reproduce the exact same package versions every time.

## 5. Local Services: `docker-compose.yml`

Docker Compose reads this YAML file and starts the services described in it. YAML uses indentation to show which settings belong to which service, so keep the indentation consistent.

```yaml
version: '3.8'
```

This declares a Compose file format version. Newer Docker Compose releases may warn that the `version` field is obsolete and ignore it; the services can still work.

```yaml
services:
```

This starts the list of programs, called services, that Compose should run.

### Floci service

```yaml
  floci:
    image: floci/floci:latest
    container_name: fnol_floci
    ports:
      - "4566:4566"
    environment:
      - SERVICES=sqs,s3
```

- `floci:` is the Compose service name.
- `image:` tells Docker which packaged image to run. An image is a template from which Docker creates a container. Floci is used here as a local AWS-service emulator.
- `:latest` selects the image tagged as latest. That tag can change over time, so selecting a fixed version is more repeatable.
- `container_name:` gives the running container the name `fnol_floci`.
- `ports:` publishes container ports to your computer. The format is `"computer-port:container-port"`; `"4566:4566"` makes the service reachable from the computer at `localhost:4566`.
- `environment:` sets configuration values inside the container.
- `SERVICES=sqs,s3` asks Floci to provide SQS and S3 services.

SQS is a message-queue service. S3 is a service for storing files and other objects.

### WireMock service

```yaml
  wiremock:
    image: wiremock/wiremock:latest
    container_name: fnol_wiremock
    ports:
      - "8080:8080"
    volumes:
      - ./wiremock/mappings:/home/wiremock/mappings
```

- `wiremock:` is the Compose service name.
- `image:` selects the WireMock image. WireMock can imitate an HTTP service so the app can be tested without calling the real external service.
- `container_name:` gives the container the name `fnol_wiremock`.
- `"8080:8080"` makes WireMock available from your computer at `localhost:8080`.
- `volumes:` shares a location between your computer and the container.
- `./wiremock/mappings` is the project folder on your computer. The `.` means the folder is relative to the directory containing `docker-compose.yml`.
- `/home/wiremock/mappings` is the corresponding folder inside the container. WireMock reads mapping files there to decide how to answer requests.

Start the services from the project folder with:

```powershell
docker compose up
```

From a program running directly on your computer, the addresses are typically `http://localhost:4566` for Floci and `http://localhost:8080` for WireMock. Containers in the same Compose project can usually reach each other by service name, such as `http://wiremock:8080`.

## 6. WireMock Client: `app/data/legacy_client.py`

This Python file sends an HTTP request to WireMock and returns whether the response says identity verification passed.

```python
import os
import httpx
from app.core.ports.legacy_client import AbstractLegacyClient
```

- `import os` loads Python's built-in operating-system utilities. This code uses it to read an environment variable.
- `import httpx` loads the library used to make an HTTP request.
- The `from ... import ...` line imports the interface that this implementation must follow.

```python
class WireMockLegacyClient(AbstractLegacyClient):
    """Concrete implementation for third-party identity verification."""
```

This defines a class that inherits from `AbstractLegacyClient`. The class provides actual behavior for the interface. The triple-quoted text is its docstring.

```python
    def __init__(self):
        self.base_url = os.getenv("WIREMOCK_URL", "http://localhost:8080")
```

- `__init__` is called when a new `WireMockLegacyClient` object is created.
- `self` means this particular client object.
- `os.getenv("WIREMOCK_URL", "http://localhost:8080")` reads the `WIREMOCK_URL` environment variable. If it is not set, the code uses `http://localhost:8080` instead.
- `self.base_url = ...` saves that address on the object so another method can use it.

```python
    async def verify_identity(self, tenant_id: str, policy_id: str) -> bool:
```

This defines an asynchronous method named `verify_identity`.

- `async def` is used because a network request may take time. `await` can wait for it without blocking other asynchronous work.
- `tenant_id: str` and `policy_id: str` are text parameters.
- `-> bool` says the method is expected to return a Boolean value: `True` or `False`. These annotations describe expectations; they do not by themselves force the values to have those types.

```python
        async with httpx.AsyncClient() as client:
```

This creates an asynchronous HTTP client called `client`. `async with` also ensures the client is cleaned up when the indented block ends.

```python
            response = await client.get(
                f"{self.base_url}/api/v1/legacy/verify/{tenant_id}/{policy_id}"
            )
```

This sends a GET request and saves the server's reply in `response`.

- `client.get(...)` makes the HTTP request.
- `await` waits until the request completes.
- The `f` before the string makes it an f-string. Expressions inside braces are replaced with their values.
- The URL combines the base address, route, tenant ID, and policy ID.

For example, the values `tenant123` and `pol456`, with the default base URL, create this address:

```text
http://localhost:8080/api/v1/legacy/verify/tenant123/pol456
```

That is the same route shape as the `curl` request used to test WireMock.

```python
            if response.status_code == 200:
                return response.json().get("verified", False)
            return False
```

- `response.status_code` is the HTTP status returned by the server. `200` commonly means the request succeeded.
- `if` checks whether the status is exactly `200`.
- If it is, `response.json()` parses the response body as JSON. `.get("verified", False)` reads the `verified` value; if that key is absent, it uses `False`.
- `return` sends a result back to the caller and exits the method.
- If the status is not `200`, the final line returns `False`.

For example, a JSON response like `{"verified": true}` makes the method return `True`.

One limitation: if a `200` response contains invalid JSON, `response.json()` can raise an exception. This code does not catch that exception, so the method may fail instead of returning `False`.

## 7. SQS Client: `app/data/sqs_client.py`

This file sends a claim to an SQS message queue. In this project, Floci provides a local SQS-compatible service so the app can be developed and tested without sending messages to real AWS.

```python
import json
import os
import boto3
from app.core.models import ClaimRequest
from app.core.ports.queue_client import AbstractQueueClient
```

- `import json` imports Python's JSON utilities. It is not used elsewhere in this file right now, so it appears to be an unused import.
- `import os` gives access to operating-system settings, including environment variables.
- `import boto3` imports AWS's Python SDK. The code uses it to create an SQS client and send messages.
- `ClaimRequest` is the Pydantic model describing the claim data being queued.
- `AbstractQueueClient` is the interface this implementation follows.

```python
class FlociSQSClient(AbstractQueueClient):
  """Concrete implementation for publishing to Floci SQS."""
```

This defines a class named `FlociSQSClient`. It inherits from `AbstractQueueClient`, so it is a concrete implementation of the queue-client contract. The triple-quoted text is a docstring describing the class.

```python
  def __init__(self):
    self.endpoint = os.getenv("AWS_ENDPOINT_URL", "http://localhost:4566")
```

- `__init__` runs when a new `FlociSQSClient` object is created.
- `os.getenv(...)` looks for an environment variable named `AWS_ENDPOINT_URL`.
- If the variable is not set, the client uses `http://localhost:4566`, which is the host port mapped to Floci in `docker-compose.yml`.
- `self.endpoint = ...` saves the chosen address on this client object.

```python
    # Floci defaults to account 000000000000
    self.queue_url = f"{self.endpoint}/000000000000/fnol-triage-queue"
```

- The comment records the account ID this local Floci setup expects.
- `self.queue_url` stores the full address of the queue.
- The `f` makes this an f-string, so `{self.endpoint}` is replaced with the endpoint value.
- `fnol-triage-queue` is the expected queue name. The queue must exist in Floci for sending to succeed.

```python
    self.sqs = boto3.client(
      "sqs",
      endpoint_url=self.endpoint,
      region_name="us-east-1",
      aws_access_key_id="test",
      aws_secret_access_key="test"
    )
```

This asks `boto3` to create an SQS client and saves it as `self.sqs`.

- `"sqs"` selects the AWS service.
- `endpoint_url=self.endpoint` points the client at Floci rather than the real AWS endpoint.
- `region_name="us-east-1"` provides the region setting expected by the SDK.
- The access key and secret are placeholder credentials for local development. They should not be treated as real AWS credentials or reused for a real AWS account.
- The parentheses let the function call span several lines, which makes its settings easier to read.

```python
  async def publish_claim(self, claim: ClaimRequest) -> bool:
```

This defines an asynchronous method called `publish_claim`.

- `claim: ClaimRequest` says the method expects a claim model as its argument.
- `-> bool` says it is expected to return `True` or `False`.
- These type hints help people and code tools understand the expected values; they do not automatically validate every call at runtime.

```python
    try:
      self.sqs.send_message(
        QueueUrl=self.queue_url,
        MessageBody=claim.model_dump_json()
      )
      return True
```

- `try` starts a block where Python will watch for errors.
- `self.sqs.send_message(...)` asks SQS to put a message on the queue.
- `QueueUrl` tells SQS which queue should receive the message.
- `claim.model_dump_json()` is a Pydantic method that converts the claim model into a JSON string, suitable for use as a message body.
- If the send completes without raising an exception, the method returns `True` to indicate success.

```python
    except Exception as e:
      # In a real FDE environment, this is logged via structlog
      print(f"Failed to publish to SQS: {e}")
      return False
```

- `except` runs if an error occurs in the `try` block.
- `Exception as e` catches the error and stores it in a variable named `e`.
- The f-string prints a message containing the error details.
- The method returns `False` to report that publishing failed.
- The comment says that a deployed environment should use the project's structured logging library (`structlog`) rather than a simple `print`.

### Important async detail

Although `publish_claim` is declared with `async def`, `boto3`'s `send_message` call is synchronous: it does not use `await` and can block while waiting for AWS or Floci. The `async` declaration alone does not make that SDK call non-blocking. This may be acceptable for a small local project, but it matters if the application handles many concurrent requests.

## 8. Dependency Setup: `app/api/dependencies.py`

This file decides which real or mock implementations the API will use. Think of it like a small parts counter: when the API asks for a queue client, this file hands it the configured queue-client object.

```python
from app.core.ports.queue_client import AbstractQueueClient
from app.core.ports.legacy_client import AbstractLegacyClient
from app.core.ports.policy_repository import AbstractPolicyRepository

from app.data.sqs_client import FlociSQSClient
from app.data.legacy_client import WireMockLegacyClient
from app.data.supabase_repo import MockSupabaseRepository
```

- The first three imports are abstract interfaces: they describe what each kind of component must do.
- The next three imports are concrete classes that actually provide behavior.
- This file connects the general contracts to the selected implementations: Floci for queues, WireMock for legacy identity checks, and a mock repository for policy data.

```python
def get_queue_client() -> AbstractQueueClient:
  return FlociSQSClient()
```

- `def` defines a regular function.
- `get_queue_client` is the function name.
- `-> AbstractQueueClient` is a type hint saying the function returns something that follows the queue-client contract.
- `FlociSQSClient()` creates a new Floci SQS client object, and `return` gives it back to the caller.

The other two functions work the same way:

- `get_legacy_client()` returns a new `WireMockLegacyClient`.
- `get_policy_repository()` returns a new `MockSupabaseRepository`.

The current claims route only asks FastAPI for the queue client. The legacy client and policy repository providers are defined here for other code paths, but this route does not call them yet.

The `lru_cache` comment mentions a way to reuse objects instead of creating new ones. This file does not currently use that cache, so each call to one of these functions creates a new object.

## 9. Starting the API: `app/api/main.py`

This is the entry point for the web API. It creates the FastAPI application, attaches the claims routes, and provides a small health-check route.

```python
from fastapi import FastAPI
from app.api.router import router
```

- `FastAPI` is the class used to create the web application.
- `router` is imported from the file that defines the claims endpoints.

```python
app = FastAPI(
  title="Automated FNOL Claims Triage API",
  description="FDE Client Integration Project 1",
  version="1.0.0"
)
```

This creates the application object and stores it in a variable named `app`. The title, description, and version are metadata used by FastAPI's interactive API documentation; they do not implement claim processing themselves.

```python
app.include_router(router)
```

This attaches the routes from `router` to the main application. Without this line, the claims endpoint defined in `router.py` would not be available through this app.

```python
@app.get("/health", tags=["System"])
def health_check():
  return {"status": "healthy", "service": "FNOL Gateway"}
```

- `@app.get(...)` is a decorator that tells FastAPI to run the function below when someone sends an HTTP GET request to `/health`.
- `tags=["System"]` groups this route under "System" in the API documentation.
- `health_check` is the function FastAPI runs for that request.
- The returned Python dictionary is converted to a JSON response. It is a simple signal that the API process is running; it does not check whether every external service is working.

## 10. Claims Endpoint: `app/api/router.py`

This file defines the route that accepts a new claim and tries to place it on the queue.

```python
from fastapi import APIRouter, Depends, HTTPException, status
from app.core.models import ClaimRequest
from app.core.ports.queue_client import AbstractQueueClient
from app.api.dependencies import get_queue_client
```

- `APIRouter` groups related API routes together.
- `Depends` is FastAPI's dependency-injection helper. It asks FastAPI to get a needed object from a provider function.
- `HTTPException` lets the route return an HTTP error response.
- `status` provides readable names for HTTP status codes.
- `ClaimRequest` is the Pydantic model used to validate incoming claim data.
- `AbstractQueueClient` is the contract expected by this route.
- `get_queue_client` is the function that supplies the concrete queue client.

```python
router = APIRouter(prefix="/api/v1/claims", tags=["FNOL Claims"])
```

This creates a group of routes. `prefix` is added to the beginning of every route in this router. The tag groups these routes in the interactive API docs.

```python
@router.post("/ingest", status_code=status.HTTP_202_ACCEPTED)
async def ingest_claim(
  claim: ClaimRequest,
  queue_client: AbstractQueueClient = Depends(get_queue_client)
):
```

- `@router.post(...)` registers a route that accepts HTTP POST requests.
- Combined with the prefix, its full path is `/api/v1/claims/ingest`.
- `HTTP_202_ACCEPTED` means the request was accepted for processing, not that the claim has finished processing.
- `async def` defines an asynchronous route function.
- `claim: ClaimRequest` tells FastAPI to read the request's JSON body and validate it using the model. Missing required fields or an invalid amount are rejected before the function runs.
- `queue_client: AbstractQueueClient` says the function needs an object following the queue-client contract.
- `Depends(get_queue_client)` tells FastAPI to call `get_queue_client()` and pass its result into the `queue_client` parameter.

The triple-quoted text inside the function is a docstring describing the route. It says the route receives a new claim and queues it for later work.

```python
  success = await queue_client.publish_claim(claim)
```

This asks the queue client to publish the validated claim. `await` waits for the asynchronous method to finish. The result, expected to be `True` or `False`, is saved in `success`.

```python
  if not success:
    raise HTTPException(status_code=500, detail="Failed to enqueue claim.")
```

- `if not success` means "if success is False."
- `raise` stops normal execution and reports an error.
- `HTTPException` tells FastAPI to send an HTTP 500 response with the detail message. This can happen, for example, if the queue is unavailable or the queue name is wrong.

```python
  return {
    "status": "accepted",
    "claim_id": claim.claim_id,
    "message": "Claim successfully queued for background triage."
  }
```

If publishing succeeds, the route returns this dictionary. FastAPI turns it into JSON and responds with HTTP 202. The response means the claim was queued; it does not mean a triage decision has already been made.

## 11. Live Demo: Send a Claim

This demo runs the local services, starts the API, and sends one sample claim. Run the commands from the project folder.

### Start Floci and WireMock

In PowerShell, start the Docker containers:

```powershell
docker compose up -d
```

The `-d` option leaves the containers running in the background. Wait until Floci is ready before creating its queues.

### Create the SQS queues

Run the project's queue initialization script:

```powershell
.\scripts\bootstrap.ps1
```

The script creates `fnol-triage-queue`, which `FlociSQSClient` expects, and a dead-letter queue for failed processing.

Note: the current script's first line appears to say `docker Write-Host ...`. `Write-Host` is a PowerShell command, so the extra `docker` may cause an error message. The AWS commands later in the script are the ones that create the queues. If you see a Docker error here, check whether both queues were still created before continuing.

### Start the API

In a terminal with the project's virtual environment activated, run:

```powershell
python -m uvicorn app.api.main:app --reload
```

This tells Uvicorn to load the `app` object from `app/api/main.py`. The `--reload` option restarts the server when you change Python files, which is handy while developing.

You can open `http://127.0.0.1:8000/docs` in a browser to see FastAPI's interactive documentation. The health endpoint is `http://127.0.0.1:8000/health`.

### Submit a sample claim

In another PowerShell terminal, send this POST request:

```powershell
$body = @{
  claim_id = "claim-001"
  tenant_id = "tenant123"
  policy_id = "pol456"
  claim_amount = 1200.50
  incident_description = "Water damage in the kitchen"
} | ConvertTo-Json

Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/v1/claims/ingest" `
  -ContentType "application/json" `
  -Body $body
```

What happens:

1. PowerShell sends the JSON claim to FastAPI.
2. FastAPI checks the fields against `ClaimRequest`.
3. FastAPI calls `get_queue_client()` and gives the resulting client to `ingest_claim`.
4. The route asks the client to put the claim JSON onto the local SQS queue.
5. If that succeeds, the API responds with status `202` and a JSON message containing `"status": "accepted"` and `"claim_id": "claim-001"`.

This demo only shows the claim being accepted and queued. It does not run a background triage worker or return an approve/deny decision. If you receive an HTTP 500 error, check that Docker is running, Floci is ready, and the bootstrap script created the queue.

## 12. How These Parts Fit Together

1. A request can be represented and validated using a model such as `ClaimRequest`.
2. A service can depend on an abstract repository contract to request a `PolicyContext`, without knowing which database or API provides it.
3. The `requirements.txt` file lists libraries the Python app needs.
4. Docker Compose starts local helper services, including WireMock and Floci.
5. `WireMockLegacyClient` uses `httpx` to ask WireMock for a verification result.
6. `FlociSQSClient` converts a claim to JSON and sends it to the local SQS queue.
7. `dependencies.py` chooses the concrete clients and repository used by the API.
8. `main.py` creates the FastAPI app and attaches its routes.
9. `router.py` validates incoming claims, asks the queue client to publish them, and returns an HTTP response.

The overall design keeps data definitions, service contracts, external communication, and local development services in separate places. That makes each piece easier to understand, test, and replace.
