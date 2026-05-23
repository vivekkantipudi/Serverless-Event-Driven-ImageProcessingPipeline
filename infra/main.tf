terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.4"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }
}

provider "aws" {
  region                      = var.region
  access_key                  = var.use_localstack ? "test" : null
  secret_key                  = var.use_localstack ? "test" : null
  skip_credentials_validation = var.use_localstack
  skip_metadata_api_check     = var.use_localstack
  skip_requesting_account_id  = var.use_localstack

  endpoints {
    s3       = var.use_localstack ? "http://localhost:4566" : null
    lambda   = var.use_localstack ? "http://localhost:4566" : null
    sqs      = var.use_localstack ? "http://localhost:4566" : null
    dynamodb = var.use_localstack ? "http://localhost:4566" : null
    iam      = var.use_localstack ? "http://localhost:4566" : null
    sts      = var.use_localstack ? "http://localhost:4566" : null
  }
}

resource "random_id" "bucket_suffix" {
  byte_length = 4
}

# --- SQS Queues ---
resource "aws_sqs_queue" "dlq_processor_errors" {
  name = "DLQProcessorErrors-${var.environment}"
}

resource "aws_sqs_queue" "dlq_processed_messages" {
  name = "DLQProcessedMessages-${var.environment}"
}

resource "aws_sqs_queue" "image_processed_queue" {
  name = "ImageProcessedQueue-${var.environment}"
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.dlq_processed_messages.arn
    maxReceiveCount     = 5
  })
}

# --- S3 Buckets ---
resource "aws_s3_bucket" "input_bucket" {
  bucket        = "input-image-bucket-${var.environment}-${random_id.bucket_suffix.hex}"
  force_destroy = true
}

resource "aws_s3_bucket" "processed_bucket" {
  bucket        = "processed-image-bucket-${var.environment}-${random_id.bucket_suffix.hex}"
  force_destroy = true
}

# --- DynamoDB Table ---
resource "aws_dynamodb_table" "metadata_table" {
  name           = "ImageMetadataTable-${var.environment}"
  billing_mode   = "PROVISIONED"
  read_capacity  = 5
  write_capacity = 5
  hash_key       = "originalKey"

  attribute {
    name = "originalKey"
    type = "S"
  }
}

# --- IAM Roles and Policies ---
data "aws_iam_policy_document" "lambda_assume_role" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "image_processor_role" {
  name               = "image_processor_role_${var.environment}"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume_role.json
}

resource "aws_iam_role_policy" "image_processor_policy" {
  name = "image_processor_policy_${var.environment}"
  role = aws_iam_role.image_processor_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = [
          "s3:GetObject"
        ]
        Effect   = "Allow"
        Resource = "${aws_s3_bucket.input_bucket.arn}/*"
      },
      {
        Action = [
          "s3:PutObject"
        ]
        Effect   = "Allow"
        Resource = "${aws_s3_bucket.processed_bucket.arn}/*"
      },
      {
        Action = [
          "sqs:SendMessage"
        ]
        Effect = "Allow"
        Resource = [
          aws_sqs_queue.image_processed_queue.arn,
          aws_sqs_queue.dlq_processor_errors.arn
        ]
      },
      {
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Effect   = "Allow"
        Resource = "*"
      }
    ]
  })
}

resource "aws_iam_role" "metadata_updater_role" {
  name               = "metadata_updater_role_${var.environment}"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume_role.json
}

resource "aws_iam_role_policy" "metadata_updater_policy" {
  name = "metadata_updater_policy_${var.environment}"
  role = aws_iam_role.metadata_updater_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = [
          "sqs:ReceiveMessage",
          "sqs:DeleteMessage",
          "sqs:GetQueueAttributes"
        ]
        Effect   = "Allow"
        Resource = aws_sqs_queue.image_processed_queue.arn
      },
      {
        Action = [
          "dynamodb:PutItem"
        ]
        Effect   = "Allow"
        Resource = aws_dynamodb_table.metadata_table.arn
      },
      {
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents"
        ]
        Effect   = "Allow"
        Resource = "*"
      }
    ]
  })
}

# --- Lambda Packages ---
# Using null_resource to run pip install
resource "null_resource" "install_image_processor_deps" {
  triggers = {
    requirements = filemd5("../src/image_processor/requirements.txt")
  }
  provisioner "local-exec" {
    command = "pip install -r ../src/image_processor/requirements.txt -t ../src/image_processor/package"
  }
}

resource "null_resource" "install_metadata_updater_deps" {
  triggers = {
    requirements = filemd5("../src/metadata_updater/requirements.txt")
  }
  provisioner "local-exec" {
    command = "pip install -r ../src/metadata_updater/requirements.txt -t ../src/metadata_updater/package"
  }
}

# Ensure app.py is copied to package before zipping
resource "null_resource" "prepare_image_processor_package" {
  depends_on = [null_resource.install_image_processor_deps]
  triggers = {
    app_py = filemd5("../src/image_processor/app.py")
  }
  provisioner "local-exec" {
    # Windows compatible copy
    command = "copy /Y ..\\src\\image_processor\\app.py ..\\src\\image_processor\\package\\app.py"
  }
}

resource "null_resource" "prepare_metadata_updater_package" {
  depends_on = [null_resource.install_metadata_updater_deps]
  triggers = {
    app_py = filemd5("../src/metadata_updater/app.py")
  }
  provisioner "local-exec" {
    # Windows compatible copy
    command = "copy /Y ..\\src\\metadata_updater\\app.py ..\\src\\metadata_updater\\package\\app.py"
  }
}

data "archive_file" "image_processor_zip" {
  type        = "zip"
  source_dir  = "../src/image_processor/package"
  output_path = "image_processor.zip"
  depends_on  = [null_resource.prepare_image_processor_package]
}

data "archive_file" "metadata_updater_zip" {
  type        = "zip"
  source_dir  = "../src/metadata_updater/package"
  output_path = "metadata_updater.zip"
  depends_on  = [null_resource.prepare_metadata_updater_package]
}

# --- Lambda Functions ---
resource "aws_lambda_function" "image_processor" {
  function_name    = "ImageProcessorLambda-${var.environment}"
  role             = aws_iam_role.image_processor_role.arn
  handler          = "app.handler"
  runtime          = "python3.12"
  timeout          = 30
  memory_size      = 256
  
  filename         = data.archive_file.image_processor_zip.output_path
  source_code_hash = data.archive_file.image_processor_zip.output_base64sha256

  environment {
    variables = {
      TARGET_WIDTH          = var.target_width
      WATERMARK_TEXT        = var.watermark_text
      SQS_QUEUE_URL         = aws_sqs_queue.image_processed_queue.url
      DLQ_QUEUE_URL         = aws_sqs_queue.dlq_processor_errors.url
      PROCESSED_BUCKET_NAME = aws_s3_bucket.processed_bucket.id
    }
  }
}

resource "aws_lambda_function" "metadata_updater" {
  function_name    = "MetadataUpdaterLambda-${var.environment}"
  role             = aws_iam_role.metadata_updater_role.arn
  handler          = "app.handler"
  runtime          = "python3.12"
  timeout          = 10
  
  filename         = data.archive_file.metadata_updater_zip.output_path
  source_code_hash = data.archive_file.metadata_updater_zip.output_base64sha256

  environment {
    variables = {
      DYNAMODB_TABLE_NAME = aws_dynamodb_table.metadata_table.name
    }
  }
}

# --- Lambda Triggers ---
resource "aws_lambda_permission" "allow_s3_to_call_image_processor" {
  statement_id  = "AllowExecutionFromS3"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.image_processor.function_name
  principal     = "s3.amazonaws.com"
  source_arn    = aws_s3_bucket.input_bucket.arn
}

resource "aws_s3_bucket_notification" "bucket_notification" {
  bucket = aws_s3_bucket.input_bucket.id

  lambda_function {
    lambda_function_arn = aws_lambda_function.image_processor.arn
    events              = ["s3:ObjectCreated:*"]
  }

  depends_on = [aws_lambda_permission.allow_s3_to_call_image_processor]
}

resource "aws_lambda_event_source_mapping" "sqs_to_metadata_updater" {
  event_source_arn = aws_sqs_queue.image_processed_queue.arn
  function_name    = aws_lambda_function.metadata_updater.arn
  batch_size       = 10
}
