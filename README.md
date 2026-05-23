# Serverless Event-Driven Image Processing Pipeline

This project implements a resilient and scalable serverless image processing pipeline using AWS Lambda, S3, SQS, and DynamoDB. The entire infrastructure is defined using Terraform and can be run locally using LocalStack.

## Architecture
1. An image is uploaded to the input S3 bucket.
2. The upload triggers the `ImageProcessorLambda`.
3. The Lambda function downloads the image, validates it, resizes it to a specific width, and adds a watermark.
4. The processed image is saved to a processed S3 bucket.
5. A metadata message is pushed to an SQS queue (`ImageProcessedQueue`).
6. The `MetadataUpdaterLambda` consumes the message from SQS and saves the metadata to DynamoDB (`ImageMetadataTable`).
7. Dead-Letter Queues (DLQs) handle processing errors and message failures.

## Setup and Local Development Instructions

### Prerequisites
- Docker and docker-compose
- Terraform
- AWS CLI
- Python 3.12 (for testing or local script execution)

### Running Locally with LocalStack

1. **Start LocalStack:**
   ```bash
   docker-compose up -d
   ```
   This will spin up a LocalStack container simulating AWS services locally.

2. **Deploy Infrastructure (Terraform):**
   ```bash
   cd infra
   terraform init
   terraform apply -var="use_localstack=true" -auto-approve
   ```
   *(Note: Set the provider endpoints correctly for LocalStack or use tflocal).*

## Usage Guide
1. **Triggering the Pipeline:**
   Upload an image using the AWS CLI configured for LocalStack:
   ```bash
   aws --endpoint-url=http://localhost:4566 s3 cp test-image.jpg s3://input-image-bucket-local/
   ```

2. **Checking Results:**
   Check the processed image in the destination bucket:
   ```bash
   aws --endpoint-url=http://localhost:4566 s3 ls s3://processed-image-bucket-local/
   aws --endpoint-url=http://localhost:4566 s3 cp s3://processed-image-bucket-local/resized_test-image.jpg .
   ```

   Check the DynamoDB entry:
   ```bash
   aws --endpoint-url=http://localhost:4566 dynamodb scan --table-name ImageMetadataTable
   ```

## Testing Instructions
We provide an end-to-end integration test to verify the pipeline using `pytest`.
```bash
pip install -r tests/requirements.txt
pytest tests/e2e_test.py
```

## Assumptions and Trade-offs
- LocalStack is used for a seamless local development experience.
- The Pillow library is used for image processing due to its reliability in Python environments.

## Future Improvements
- Automating Terraform deployment with CI/CD.
- Adding API Gateway for a public facing API to upload images.
- Support for more image formats and dynamic transformations based on API inputs.
