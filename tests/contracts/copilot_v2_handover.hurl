# Use a new loopback-only workspace with three independent synthetic accounts.
POST {{baseUrl}}/api/v1/auth/login
Content-Type: application/json
{
  "username": "{{author}}",
  "password": "{{authorPassword}}"
}
HTTP 200
[Captures]
authorCsrf: jsonpath "$.csrf_token"

POST {{baseUrl}}/api/v2/change-requests
Content-Type: application/json
X-CSRF-Token: {{authorCsrf}}
Idempotency-Key: {{runKey}}-handover-request
{
  "kind": "PERMISSION",
  "operationId": "set_fixture_role_read",
  "targetRef": "fixture-role-read",
  "assetId": "A-103",
  "params": {"roleRef": "fixture-reader", "allowed": true},
  "claimKeys": ["inspection_priority"],
  "reason": "Night shift handover {{runKey}}",
  "effectiveAt": "{{at}}",
  "knownAsOf": "{{at}}"
}
HTTP 201
[Captures]
requestId: jsonpath "$.id"
revision: jsonpath "$.requestRevision"

POST {{baseUrl}}/api/v2/change-requests/{{requestId}}/dry-runs
Content-Type: application/json
X-CSRF-Token: {{authorCsrf}}
Idempotency-Key: {{runKey}}-initial-calculation
{"requestRevision": {{revision}}}
HTTP 201
[Captures]
simulation: jsonpath "$.simulationId"
digest: jsonpath "$.simulationDigest"

POST {{baseUrl}}/api/v1/auth/login
Content-Type: application/json
{
  "username": "{{reviewer}}",
  "password": "{{reviewerPassword}}"
}
HTTP 200
[Captures]
reviewerCsrf: jsonpath "$.csrf_token"

GET {{baseUrl}}/api/v2/change-requests/{{requestId}}
HTTP 200
[Captures]
review: jsonpath "$.reviewVersion"
[Asserts]
jsonpath "$.allowedActions" contains "HANDOVER"
jsonpath "$.allowedActions" contains "RUN_DRY_RUN"

POST {{baseUrl}}/api/v2/change-requests/{{requestId}}/handover
Content-Type: application/json
X-CSRF-Token: {{reviewerCsrf}}
Idempotency-Key: {{runKey}}-reassign
{
  "requestRevision": {{revision}},
  "reviewVersion": {{review}},
  "simulationId": "{{simulation}}",
  "simulationDigest": "{{digest}}",
  "assigneeRef": "{{successor}}",
  "reason": "Review the rollback window before the shift ends"
}
HTTP 200
[Captures]
assignedReview: jsonpath "$.reviewVersion"
[Asserts]
jsonpath "$.allowedActions" not contains "RUN_DRY_RUN"
jsonpath "$.reviewHistory.items[0].kind" == "HANDOVER"
jsonpath "$.reviewHistory.items[0].reason" not exists

# An open tab can still send a command after the UI has removed it.
POST {{baseUrl}}/api/v2/change-requests/{{requestId}}/dry-runs
Content-Type: application/json
X-CSRF-Token: {{reviewerCsrf}}
Idempotency-Key: {{runKey}}-old-reviewer
{"requestRevision": {{revision}}}
HTTP 403
[Asserts]
jsonpath "$.detail.code" == "ASSIGNED_REVIEW_REQUIRED"

POST {{baseUrl}}/api/v1/auth/login
Content-Type: application/json
{
  "username": "{{successor}}",
  "password": "{{successorPassword}}"
}
HTTP 200
[Captures]
successorCsrf: jsonpath "$.csrf_token"

POST {{baseUrl}}/api/v2/change-requests/search
Content-Type: application/json
X-CSRF-Token: {{successorCsrf}}
{"q": "Night shift handover {{runKey}}", "assignedToMe": true, "state": "REVIEW_PENDING"}
HTTP 200
[Asserts]
jsonpath "$.items" count == 1
jsonpath "$.items[0].id" == {{requestId}}

GET {{baseUrl}}/api/v2/change-requests/{{requestId}}
HTTP 200
[Asserts]
jsonpath "$.allowedActions" contains "RUN_DRY_RUN"
jsonpath "$.reviewVersion" == {{assignedReview}}
jsonpath "$.dryRun.simulationId" == {{simulation}}
jsonpath "$.dryRun.simulationDigest" == {{digest}}
jsonpath "$.reviewHistory.items[0].reason" == "Review the rollback window before the shift ends"

POST {{baseUrl}}/api/v2/change-requests/{{requestId}}/dry-runs
Content-Type: application/json
X-CSRF-Token: {{successorCsrf}}
Idempotency-Key: {{runKey}}-current-reviewer
{"requestRevision": {{revision}}}
HTTP 201
