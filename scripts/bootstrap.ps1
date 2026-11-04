docker Write-Host "Initializing Floci SQS Queues on Windows..." -ForegroundColor Green

# Create primary FNOL processing queue
aws --endpoint-url=http://localhost:4566 sqs create-queue `
  --queue-name fnol-triage-queue `
  --region us-east-1 `
  --no-sign-request

# Create Dead Letter Queue (DLQ) for failed triage processing
aws --endpoint-url=http://localhost:4566 sqs create-queue `
  --queue-name fnol-triage-dlq `
  --region us-east-1 `
  --no-sign-request

Write-Host "Floci SQS initialization complete." -ForegroundColor Green