# Run against a freshly provisioned, loopback-only copilot fixture workspace.
POST {{baseUrl}}/api/v1/auth/login
Content-Type: application/json
{
  "username": "{{author}}",
  "password": "{{authorPassword}}"
}
HTTP 200
[Captures]
authorCsrf: jsonpath "$.csrf_token"

GET {{baseUrl}}/api/v2/capabilities
HTTP 200
[Asserts]
jsonpath "$.phase" >= 1

POST {{baseUrl}}/api/v2/change-requests
Content-Type: application/json
X-CSRF-Token: {{authorCsrf}}
Idempotency-Key: {{runKey}}-register
{
  "kind": "CONFIG",
  "operationId": "set_alert_interval",
  "targetRef": "alert-interval",
  "assetId": "A-103",
  "params": {"minutes": 20},
  "claimKeys": ["inspection_priority"],
  "reason": "Local impact contract",
  "effectiveAt": "{{at}}",
  "knownAsOf": "{{at}}"
}
HTTP 201
[Captures]
changeId: jsonpath "$.id"
requestRevision: jsonpath "$.requestRevision"

POST {{baseUrl}}/api/v2/change-requests/{{changeId}}/dry-runs
Content-Type: application/json
X-CSRF-Token: {{authorCsrf}}
Idempotency-Key: {{runKey}}-dry-run
{
  "requestRevision": {{requestRevision}}
}
HTTP 201
[Captures]
simulationId: jsonpath "$.simulationId"
simulationDigest: jsonpath "$.simulationDigest"
[Asserts]
jsonpath "$.counts" count > 0

GET {{baseUrl}}/api/v2/change-requests/{{changeId}}
HTTP 200
[Asserts]
jsonpath "$.dryRun.simulationId" == {{simulationId}}
jsonpath "$.dryRun.simulationDigest" == {{simulationDigest}}

GET {{baseUrl}}/api/v1/proposals/{{changeId}}
HTTP 404
