# Run only against a Phase 3 synthetic workspace. Starting records intent, not target effects.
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
Idempotency-Key: {{runKey}}-conditional-approval-request
{
  "kind": "CONFIG",
  "operationId": "set_alert_interval",
  "targetRef": "alert-interval",
  "assetId": "A-103",
  "params": {"minutes": 20},
  "claimKeys": ["inspection_priority"],
  "reason": "Local canary start contract",
  "effectiveAt": "{{at}}",
  "knownAsOf": "{{at}}"
}
HTTP 201
[Captures]
changeId: jsonpath "$.id"

POST {{baseUrl}}/api/v2/change-requests/{{changeId}}/dry-runs
Content-Type: application/json
X-CSRF-Token: {{authorCsrf}}
Idempotency-Key: {{runKey}}-conditional-approval-dry
{
  "requestRevision": 1
}
HTTP 201

POST {{baseUrl}}/api/v1/auth/login
Content-Type: application/json
{
  "username": "{{reviewer}}",
  "password": "{{reviewerPassword}}"
}
HTTP 200
[Captures]
reviewerCsrf: jsonpath "$.csrf_token"

GET {{baseUrl}}/api/v2/change-requests/{{changeId}}
HTTP 200
[Captures]
reviewVersion: jsonpath "$.reviewVersion"
simulationId: jsonpath "$.dryRun.simulationId"
simulationDigest: jsonpath "$.dryRun.simulationDigest"
[Asserts]
jsonpath "$.riskAssessment.recommendation" == "APPROVE_WITH_CONDITIONS"
jsonpath "$.requesterRef" == "{{author}}"

POST {{baseUrl}}/api/v2/change-requests/{{changeId}}/decision
Content-Type: application/json
X-CSRF-Token: {{reviewerCsrf}}
Idempotency-Key: {{runKey}}-conditional-approval
{
  "requestRevision": 1,
  "reviewVersion": {{reviewVersion}},
  "simulationId": "{{simulationId}}",
  "simulationDigest": "{{simulationDigest}}",
  "action": "APPROVE_WITH_CONDITIONS",
  "conditions": {
    "activeTtlSeconds": 30,
    "observationWindowSeconds": 5,
    "observationTimeoutSeconds": 10,
    "errorThresholdBps": null,
    "conflictThreshold": null
  }
}
HTTP 200
[Captures]
approvalId: jsonpath "$.approval.id"
approvalDigest: jsonpath "$.approval.approvalDigest"
decisionVersion: jsonpath "$.approval.reviewVersion"
[Asserts]
jsonpath "$.state" == "APPROVED"
jsonpath "$.approval.approverRef" == "{{reviewer}}"
jsonpath "$.executionId" == null

POST {{baseUrl}}/api/v2/change-requests/{{changeId}}/executions
Content-Type: application/json
X-CSRF-Token: {{reviewerCsrf}}
Idempotency-Key: {{runKey}}-start-1
{
  "approvalId": "{{approvalId}}",
  "reviewVersion": {{decisionVersion}},
  "approvalDigest": "{{approvalDigest}}"
}
HTTP 202
[Captures]
executionId: jsonpath "$.executionId"
[Asserts]
jsonpath "$.state" == "APPLY_QUEUED"
jsonpath "$.observation" == null
jsonpath "$.receipts" count == 0

POST {{baseUrl}}/api/v2/change-requests/{{changeId}}/executions
Content-Type: application/json
X-CSRF-Token: {{reviewerCsrf}}
Idempotency-Key: {{runKey}}-start-2
{
  "approvalId": "{{approvalId}}",
  "reviewVersion": {{decisionVersion}},
  "approvalDigest": "{{approvalDigest}}"
}
HTTP 202
[Asserts]
jsonpath "$.executionId" == {{executionId}}
