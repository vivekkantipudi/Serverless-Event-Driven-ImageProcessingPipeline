output "input_bucket_name" {
  value = aws_s3_bucket.input_bucket.id
}

output "processed_bucket_name" {
  value = aws_s3_bucket.processed_bucket.id
}

output "dynamodb_table_name" {
  value = aws_dynamodb_table.metadata_table.name
}

output "sqs_image_processed_queue_url" {
  value = aws_sqs_queue.image_processed_queue.url
}
