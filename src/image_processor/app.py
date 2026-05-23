import json
import os
import boto3
import uuid
import datetime
from PIL import Image, ImageDraw, ImageFont
import io
import urllib.parse
import logging

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Initialize AWS clients
s3_client = boto3.client('s3')
sqs_client = boto3.client('sqs')

def handler(event, context):
    try:
        logger.info(f"Received event: {json.dumps(event)}")
        
        # Get environment variables
        target_width = int(os.environ.get('TARGET_WIDTH', '200'))
        watermark_text = os.environ.get('WATERMARK_TEXT', '© MyCompany')
        sqs_queue_url = os.environ.get('SQS_QUEUE_URL')
        dlq_queue_url = os.environ.get('DLQ_QUEUE_URL')
        processed_bucket_name = os.environ.get('PROCESSED_BUCKET_NAME')

        for record in event.get('Records', []):
            bucket_name = record['s3']['bucket']['name']
            original_key = urllib.parse.unquote_plus(record['s3']['object']['key'])

            logger.info(f"Processing object: {original_key} from bucket: {bucket_name}")

            # Validate file type
            if not original_key.lower().endswith(('.jpg', '.jpeg', '.png')):
                error_msg = f"Unsupported file type: {original_key}"
                logger.error(error_msg)
                send_error_to_dlq(dlq_queue_url, original_key, "ValidationError", error_msg)
                continue

            start_time = datetime.datetime.now()

            # Download image
            download_path = f"/tmp/{uuid.uuid4()}_{os.path.basename(original_key)}"
            s3_client.download_file(bucket_name, original_key, download_path)

            # Process image
            with Image.open(download_path) as img:
                original_size = img.size
                
                # Calculate new height to maintain aspect ratio
                w_percent = (target_width / float(img.size[0]))
                target_height = int((float(img.size[1]) * float(w_percent)))
                
                img_resized = img.resize((target_width, target_height), Image.Resampling.LANCZOS)
                
                # Apply watermark
                draw = ImageDraw.Draw(img_resized)
                # Using default font since custom TTF might not be available
                font = ImageFont.load_default()
                # Get bounding box of the text
                bbox = draw.textbbox((0, 0), watermark_text, font=font)
                text_w = bbox[2] - bbox[0]
                text_h = bbox[3] - bbox[1]
                
                # Position watermark at bottom right
                x = target_width - text_w - 10
                y = target_height - text_h - 10
                
                # Add text with a shadow for visibility
                draw.text((x-1, y-1), watermark_text, font=font, fill=(0, 0, 0))
                draw.text((x+1, y+1), watermark_text, font=font, fill=(0, 0, 0))
                draw.text((x, y), watermark_text, font=font, fill=(255, 255, 255))
                
                processed_path = f"/tmp/processed_{uuid.uuid4()}_{os.path.basename(original_key)}"
                
                # Save as original format
                img_format = img.format if img.format else "JPEG"
                if img_format == "JPEG" and img_resized.mode == "RGBA":
                    img_resized = img_resized.convert("RGB")
                    
                img_resized.save(processed_path, format=img_format)
                new_size = img_resized.size

            # Upload processed image
            processed_key = f"resized_{original_key}"
            s3_client.upload_file(processed_path, processed_bucket_name, processed_key)

            end_time = datetime.datetime.now()
            duration_ms = int((end_time - start_time).total_seconds() * 1000)

            # Clean up /tmp
            os.remove(download_path)
            os.remove(processed_path)

            # Publish message to SQS
            message_body = {
                "originalKey": original_key,
                "processedKey": processed_key,
                "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
                "status": "SUCCESS",
                "processingDetails": {
                    "originalSize": {"width": original_size[0], "height": original_size[1]},
                    "newSize": {"width": new_size[0], "height": new_size[1]},
                    "durationMs": duration_ms
                }
            }

            sqs_client.send_message(
                QueueUrl=sqs_queue_url,
                MessageBody=json.dumps(message_body)
            )
            logger.info(f"Successfully processed {original_key} and sent SQS message.")

        return {
            'statusCode': 200,
            'body': json.dumps('Image processing initiated successfully!')
        }
        
    except Exception as e:
        logger.error(f"Error processing image: {str(e)}", exc_info=True)
        try:
            original_key = urllib.parse.unquote_plus(event['Records'][0]['s3']['object']['key']) if 'Records' in event and len(event['Records']) > 0 else 'Unknown'
            dlq_queue_url = os.environ.get('DLQ_QUEUE_URL')
            send_error_to_dlq(dlq_queue_url, original_key, type(e).__name__, str(e))
        except Exception as inner_e:
            logger.error(f"Failed to send error to DLQ: {str(inner_e)}")
            
        raise e

def send_error_to_dlq(queue_url, original_key, error_type, error_message):
    if not queue_url:
        logger.warning("DLQ URL not provided, skipping DLQ message.")
        return
        
    error_payload = {
        "originalKey": original_key,
        "errorType": error_type,
        "errorMessage": error_message,
        "timestamp": datetime.datetime.utcnow().isoformat() + "Z"
    }
    
    sqs_client = boto3.client('sqs')
    sqs_client.send_message(
        QueueUrl=queue_url,
        MessageBody=json.dumps(error_payload)
    )
    logger.info(f"Sent error to DLQ for {original_key}")
