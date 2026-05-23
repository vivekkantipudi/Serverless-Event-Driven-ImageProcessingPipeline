import json
import pytest
from unittest.mock import patch, MagicMock

@pytest.fixture
def mock_env(monkeypatch):
    monkeypatch.setenv('DYNAMODB_TABLE_NAME', 'TestTable')

@patch('src.metadata_updater.app.table')
def test_handler_success(mock_table, mock_env):
    from src.metadata_updater.app import handler

    sqs_message = {
        "originalKey": "image.jpg",
        "processedKey": "resized_image.jpg",
        "timestamp": "2026-05-23T10:00:00Z",
        "status": "SUCCESS",
        "processingDetails": {
            "durationMs": 150
        }
    }

    event = {
        "Records": [
            {
                "body": json.dumps(sqs_message)
            }
        ]
    }
    
    response = handler(event, None)
    
    assert response['statusCode'] == 200
    assert mock_table.put_item.called
    
    call_args = mock_table.put_item.call_args[1]
    item = call_args['Item']
    assert item['originalKey'] == 'image.jpg'
    assert item['status'] == 'SUCCESS'
