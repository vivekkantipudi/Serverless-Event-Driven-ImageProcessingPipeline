import boto3
import time
import os
import json
from PIL import Image, ImageDraw

# Configure boto3 for LocalStack
endpoint_url = os.environ.get('AWS_ENDPOINT_URL', 'http://localhost:4566')
region_name = os.environ.get('AWS_DEFAULT_REGION', 'us-east-1')

session = boto3.Session(
    aws_access_key_id='test',
    aws_secret_access_key='test',
    region_name=region_name
)

s3 = session.client('s3', endpoint_url=endpoint_url)
dynamodb = session.resource('dynamodb', endpoint_url=endpoint_url)

def create_test_image(filename="test_image.jpg"):
    img = Image.new('RGB', (800, 600), color = (73, 109, 137))
    d = ImageDraw.Draw(img)
    d.text((10,10), "Hello World", fill=(255,255,0))
    img.save(filename)
    return filename

def test_e2e_pipeline():
    print("Finding S3 buckets...")
    buckets = s3.list_buckets()['Buckets']
    input_bucket = next((b['Name'] for b in buckets if 'input-image-bucket' in b['Name']), None)
    processed_bucket = next((b['Name'] for b in buckets if 'processed-image-bucket' in b['Name']), None)
    
    assert input_bucket is not None, "Input bucket not found"
    assert processed_bucket is not None, "Processed bucket not found"
    
    print(f"Input Bucket: {input_bucket}")
    print(f"Processed Bucket: {processed_bucket}")
    
    test_file = create_test_image("test_image.jpg")
    object_key = "test_upload.jpg"
    
    print(f"Uploading {test_file} to {input_bucket}/{object_key}...")
    s3.upload_file(test_file, input_bucket, object_key)
    
    print("Waiting for processing (10 seconds)...")
    time.sleep(10)
    
    print(f"Checking processed bucket {processed_bucket}...")
    processed_key = f"resized_{object_key}"
    try:
        response = s3.head_object(Bucket=processed_bucket, Key=processed_key)
        print("Success! Processed image found.")
    except Exception as e:
        pytest.fail(f"Processed image not found: {e}")
        
    print("Checking DynamoDB for metadata...")
    tables = list(dynamodb.tables.all())
    metadata_table_name = next((t.name for t in tables if 'ImageMetadataTable' in t.name), None)
    assert metadata_table_name is not None, "Metadata table not found"
    
    table = dynamodb.Table(metadata_table_name)
    response = table.get_item(Key={'originalKey': object_key})
    
    assert 'Item' in response, "Metadata not found in DynamoDB"
    item = response['Item']
    print(f"Found Metadata: {json.dumps(item, indent=2)}")
    
    assert item['status'] == 'SUCCESS'
    assert item['processedKey'] == processed_key
    
    print("Cleaning up test image...")
    os.remove(test_file)
    print("E2E Test Passed!")

if __name__ == "__main__":
    test_e2e_pipeline()
