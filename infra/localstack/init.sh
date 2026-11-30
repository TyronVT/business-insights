#!/bin/bash
# Runs inside LocalStack once it is ready: bucket, queue + DLQ, Lambda, SQS trigger.
set -euo pipefail

awslocal s3 mb "s3://${S3_BUCKET}"

dlq_url=$(awslocal sqs create-queue --queue-name report-jobs-dlq --query QueueUrl --output text)
dlq_arn=$(awslocal sqs get-queue-attributes --queue-url "$dlq_url" \
  --attribute-names QueueArn --query Attributes.QueueArn --output text)
queue_url=$(awslocal sqs create-queue --queue-name report-jobs --attributes \
  "{\"VisibilityTimeout\":\"130\",\"RedrivePolicy\":\"{\\\"deadLetterTargetArn\\\":\\\"${dlq_arn}\\\",\\\"maxReceiveCount\\\":\\\"${MAX_RECEIVE_COUNT}\\\"}\"}" \
  --query QueueUrl --output text)
queue_arn=$(awslocal sqs get-queue-attributes --queue-url "$queue_url" \
  --attribute-names QueueArn --query Attributes.QueueArn --output text)

# Match host CPU so the Lambda container runs natively (wheels were built on the same arch).
case "$(uname -m)" in aarch64|arm64) arch=arm64 ;; *) arch=x86_64 ;; esac

awslocal lambda create-function \
  --function-name process-report \
  --runtime python3.12 \
  --architectures "$arch" \
  --handler app.lambda_handler.handler \
  --zip-file fileb:///lambda/function.zip \
  --role arn:aws:iam::000000000000:role/lambda-role \
  --timeout 120 \
  --memory-size 512 \
  --environment "Variables={DATABASE_URL=${LAMBDA_DATABASE_URL},S3_BUCKET=${S3_BUCKET},MAX_RECEIVE_COUNT=${MAX_RECEIVE_COUNT}}"

awslocal lambda wait function-active-v2 --function-name process-report

awslocal lambda create-event-source-mapping \
  --function-name process-report \
  --event-source-arn "$queue_arn" \
  --batch-size 5 \
  --function-response-types ReportBatchItemFailures

echo "LocalStack resources ready"
