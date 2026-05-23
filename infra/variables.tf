variable "region" {
  description = "AWS Region"
  type        = string
  default     = "us-east-1"
}

variable "use_localstack" {
  description = "Set to true to use localstack endpoints"
  type        = bool
  default     = true
}

variable "environment" {
  description = "Environment name"
  type        = string
  default     = "dev"
}

variable "target_width" {
  description = "Target width for image resizing"
  type        = string
  default     = "200"
}

variable "watermark_text" {
  description = "Text to watermark on image"
  type        = string
  default     = "© MyCompany"
}
