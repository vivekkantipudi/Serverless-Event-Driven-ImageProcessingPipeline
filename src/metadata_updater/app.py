import json
import os
import boto3
import logging

logger = logging.getLogger()
logger.setLevel(logging.INFO)

dynamodb = boto3.resource('dynamodb')
table_name = os.environ.get('DYNAMODB_TABLE_NAME')
table = dynamodb.Table(table_name) if table_name else None

def handler(event, context):
    try:
        logger.info(f"Received event: {json.dumps(event)}")
        
        if not table:
            raise ValueError("DYNAMODB_TABLE_NAME environment variable is not set")

        for record in event.get('Records', []):
            # Parse SQS message
            message_body = json.loads(record['body'])
            logger.info(f"Processing message: {json.dumps(message_body)}")
            
            # Extract metadata
            original_key = message_body.get('originalKey')
            if not original_key:
                logger.warning("Message missing originalKey, skipping.")
                continue

            # Store in DynamoDB
            # We add an additional 'id' or just use 'originalKey' as partition key
            item = {
                'originalKey': original_key,
                'processedKey': message_body.get('processedKey', ''),
                'timestamp': message_body.get('timestamp', ''),
                'status': message_body.get('status', 'UNKNOWN'),
                'processingDetails': message_body.get('processingDetails', {})
            }
            
            table.put_item(Item=item)
            logger.info(f"Successfully stored metadata for {original_key} in DynamoDB.")
            
        return {
            'statusCode': 200,
            'body': json.dumps('Metadata updated successfully!')
        }
    except Exception as e:
        logger.error(f"Error updating metadata: {str(e)}", exc_info=True)
        raise e
