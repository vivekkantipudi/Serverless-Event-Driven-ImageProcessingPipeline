import json
import os
import pytest
from unittest.mock import patch, MagicMock

@pytest.fixture
def mock_env(monkeypatch):
    monkeypatch.setenv('TARGET_WIDTH', '200')
    monkeypatch.setenv('WATERMARK_TEXT', 'Test Watermark')
    monkeypatch.setenv('SQS_QUEUE_URL', 'https://sqs.us-east-1.amazonaws.com/123456789012/test-queue')
    monkeypatch.setenv('DLQ_QUEUE_URL', 'https://sqs.us-east-1.amazonaws.com/123456789012/dlq-queue')
    monkeypatch.setenv('PROCESSED_BUCKET_NAME', 'processed-bucket')

@patch('src.image_processor.app.s3_client')
@patch('src.image_processor.app.sqs_client')
def test_handler_invalid_file_type(mock_sqs, mock_s3, mock_env):
    from src.image_processor.app import handler

    event = {
        "Records": [
            {
                "s3": {
                    "bucket": {"name": "test-bucket"},
                    "object": {"key": "test.txt"}
                }
            }
        ]
    }
    
    response = handler(event, None)
    
    # Validation error should trigger DLQ message
    assert mock_sqs.send_message.called
    call_args = mock_sqs.send_message.call_args[1]
    assert call_args['QueueUrl'] == 'https://sqs.us-east-1.amazonaws.com/123456789012/dlq-queue'
    body = json.loads(call_args['MessageBody'])
    assert body['errorType'] == 'ValidationError'

@patch('src.image_processor.app.s3_client')
@patch('src.image_processor.app.sqs_client')
@patch('src.image_processor.app.Image')
def test_handler_valid_image(mock_image, mock_sqs, mock_s3, mock_env):
    from src.image_processor.app import handler

    event = {
        "Records": [
            {
                "s3": {
                    "bucket": {"name": "test-bucket"},
                    "object": {"key": "image.jpg"}
                }
            }
        ]
    }
    
    # Mock Image context manager
    mock_img_instance = MagicMock()
    mock_img_instance.size = (400, 300)
    mock_img_instance.format = 'JPEG'
    mock_img_instance.resize.return_value = mock_img_instance
    mock_image.open.return_value.__enter__.return_value = mock_img_instance
    
    # Mock ImageDraw to avoid issues
    with patch('src.image_processor.app.ImageDraw'):
        with patch('src.image_processor.app.os.remove'):
            response = handler(event, None)
    
    assert response['statusCode'] == 200
    assert mock_s3.download_file.called
    assert mock_s3.upload_file.called
    
    # Assert successful SQS message
    assert mock_sqs.send_message.called
    call_args = mock_sqs.send_message.call_args[1]
    assert call_args['QueueUrl'] == 'https://sqs.us-east-1.amazonaws.com/123456789012/test-queue'
    body = json.loads(call_args['MessageBody'])
    assert body['status'] == 'SUCCESS'
    assert body['processedKey'] == 'resized_image.jpg'
