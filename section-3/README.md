# Section 3: Image Processing System Design

This section proposes an AWS event-driven medallion architecture for an image
processing company. The architecture supports image uploads from an API-based
web application and a separate Kafka-based application, then validates,
processes, stores, curates, analyzes, and purges the data within the required
7-day retention window.

## Architecture Diagram

![Section 3 system design](image/Section3_SystemDesign.drawio.svg)

The draw.io diagram is available at:

```text
section-3/Section3_SystemDesign.drawio
```

## Architecture Overview

The design uses two ingestion paths that converge into a shared cloud data
pipeline:

1. API-based image uploads from a web application.
2. Kafka-based image uploads through Amazon MSK.

Both ingestion paths write uploaded images into an S3 Landing bucket first. From
there, Step Functions orchestrates validation, image processing, and failure
handling. The storage layout follows a medallion pattern:

- Landing: unvalidated uploaded images.
- Bronze: validated raw images.
- Silver: processed images and metadata.
- Gold: curated analytics tables for BI.

## End-to-End Flow

### API Upload Path

Users upload images through a web application. The web application calls Amazon
API Gateway, which routes the upload request to an upload service. The uploaded
image lands in the S3 Landing bucket as unvalidated data.

```text
Web Application -> API Gateway -> Upload Service -> S3 Landing Bucket
```

### Kafka Upload Path

The separate Kafka web application publishes image upload events to Amazon MSK.
An ECS Fargate Kafka consumer reads from the Kafka stream and writes the uploaded
image and raw metadata into the same S3 Landing bucket.

```text
Kafka Producer -> Amazon MSK -> Kafka Consumer -> S3 Landing Bucket
```

Amazon MSK is used because the requirement includes a Kafka stream that must be
managed by the company's engineers. MSK provides managed Kafka infrastructure
while still allowing engineers to manage topics, producers, consumers, schemas,
and stream configuration.

### Validation and Quarantine

New objects in the S3 Landing bucket trigger EventBridge, which starts a Step
Functions workflow. The workflow runs an ECS Fargate task for malware scanning
and file validation.

```text
S3 Landing -> EventBridge -> Step Functions -> ECS Fargate Scanner
```

If validation passes, the image is written to the S3 Bronze bucket as validated
raw data. If validation fails, the image is moved to an S3 Quarantine bucket and
an SNS notification can be sent for operational alerting.

```text
Valid image -> S3 Bronze Bucket
Rejected image -> S3 Quarantine Bucket + SNS Notification
```

### Image Processing

Validated raw images in the Bronze layer are processed by the existing image
processing code. This code is containerized, stored in Amazon ECR, and run on
ECS Fargate.

```text
S3 Bronze -> Step Functions -> ECS Fargate Image Processor -> S3 Silver
```

The image processor writes processed images to the S3 Silver bucket and updates
DynamoDB with image metadata and processing status.

Example metadata includes:

- image ID
- upload source
- validation status
- processing status
- raw S3 path
- processed S3 path
- uploaded timestamp
- processed timestamp
- expiry timestamp

### Analytics and BI

AWS Glue transforms processed metadata from the Silver layer into curated
analytics tables in the Gold layer. The Glue Data Catalog stores table
definitions, Athena provides SQL-based analytical computation, and QuickSight
provides dashboards for analysts.

```text
S3 Silver + DynamoDB Metadata
    -> AWS Glue ETL
    -> S3 Gold
    -> Glue Data Catalog
    -> Amazon Athena
    -> Amazon QuickSight
```

The Gold bucket stores analytics-ready tables rather than image files. Example
tables include daily image upload counts, processing success rates, validation
failure counts, upload volume by source, and image file type summaries.

## Existing Code Deployment

The image processing code written by software engineers is packaged as a Docker
container and stored in Amazon ECR. ECS Fargate pulls the image from ECR and
runs it without requiring the team to manage EC2 servers or Kubernetes clusters.

```text
Software Engineers -> Amazon ECR -> ECS Fargate
```

ECS Fargate is used for application workloads such as the Kafka consumer,
malware scanner, file validator, and image processor. AWS Glue is used for the
data engineering workload that transforms Silver data into Gold analytics
tables.

## Retention and Compliance

Images and image-derived metadata are retained for 7 days and then purged.

S3 Lifecycle Rules are configured to delete image objects after 7 days from:

- S3 Landing bucket
- S3 Quarantine bucket
- S3 Bronze bucket
- S3 Silver bucket
- S3 Gold bucket

DynamoDB TTL is configured using an expiry timestamp to delete image metadata
after 7 days.

CloudWatch logs should avoid storing raw image contents. If logs contain image
identifiers or sensitive metadata, CloudWatch log retention should also be set
to 7 days.

## Security and Monitoring

The design includes the following governance and operational controls:

- IAM for least-privilege access between AWS services.
- AWS KMS for encryption at rest.
- AWS Secrets Manager for application secrets.
- Amazon CloudWatch for logs, metrics, and alarms.
- Amazon SNS for operational notifications on validation or processing failures.

## Assumptions

- AWS is the selected cloud provider.
- All services are deployed in a single AWS account and AWS region.
- Uploaded files are standard image formats such as JPEG or PNG.
- Uploaded images are moderate in size and do not require GPU processing.
- Application services can be containerized and deployed on ECS Fargate.
- The existing image processing code can run in a Docker container.
- Analysts query curated metadata and aggregated data, not raw private images.
- The ingestion and processing pipeline is event-driven.
- The analytics Gold layer can be created through scheduled or event-triggered
  AWS Glue ETL jobs.
- Step Functions is used because the validation and processing stages include
  branching, retries, and operational failure handling.
