# Terraform Variables
# These define all the inputs you can customize
# Set actual values in terraform.tfvars file

# Project Configuration
variable "project_name" {
  description = "Project name used to prefix all resource names"
  type        = string
  default     = "docassist"

  validation {
    condition     = can(regex("^[a-z0-9-]{3,20}$", var.project_name))
    error_message = "Project name must be 3-20 characters, lowercase letters, numbers, and hyphens only."
  }
}

variable "location" {
  description = "Azure region where resources will be created"
  type        = string
  default     = "eastus"

  # Common regions:
  # - eastus (East US)
  # - westus2 (West US 2)
  # - westeurope (West Europe)
  # - northeurope (North Europe)
  # - southeastasia (Southeast Asia)
}

variable "environment" {
  description = "Environment name (dev, staging, prod)"
  type        = string
  default     = "dev"

  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "Environment must be dev, staging, or prod."
  }
}

# Database Configuration
variable "db_admin_username" {
  description = "PostgreSQL administrator username"
  type        = string
  sensitive   = true  # Terraform won't show this in logs

  validation {
    condition     = length(var.db_admin_username) >= 3
    error_message = "Database username must be at least 3 characters."
  }
}

variable "db_admin_password" {
  description = "PostgreSQL administrator password (min 8 chars, must include uppercase, lowercase, and number)"
  type        = string
  sensitive   = true

  validation {
    condition     = length(var.db_admin_password) >= 8
    error_message = "Database password must be at least 8 characters."
  }
}

variable "postgres_sku" {
  description = "PostgreSQL SKU (pricing tier)"
  type        = string
  default     = "B_Standard_B1ms"  # Basic tier, good for development

  # Options:
  # - B_Standard_B1ms: Basic tier (~$25/month)
  # - GP_Standard_D2s_v3: General Purpose 2 vCores (~$150/month)
  # - MO_Standard_E4s_v3: Memory Optimized 4 vCores (~$300/month)
}

variable "postgres_storage_mb" {
  description = "PostgreSQL storage size in MB"
  type        = number
  default     = 32768  # 32GB

  validation {
    condition     = var.postgres_storage_mb >= 32768 && var.postgres_storage_mb <= 16777216
    error_message = "Storage must be between 32GB (32768MB) and 16TB (16777216MB)."
  }
}

# Azure OpenAI Configuration
variable "openai_deployments" {
  description = "Azure OpenAI model deployments"
  type = map(object({
    model_name = string
    model_version = string
    scale_type = string
    capacity = number
  }))

  default = {
    "gpt-4" = {
      model_name    = "gpt-4"
      model_version = "0613"
      scale_type    = "Standard"
      capacity      = 10  # 10K TPM (tokens per minute)
    }
    "gpt-35-turbo" = {
      model_name    = "gpt-35-turbo"
      model_version = "0613"
      scale_type    = "Standard"
      capacity      = 30  # 30K TPM
    }
    "text-embedding-ada-002" = {
      model_name    = "text-embedding-ada-002"
      model_version = "2"
      scale_type    = "Standard"
      capacity      = 120  # 120K TPM
    }
  }
}

# Azure AI Search Configuration
variable "ai_search_sku" {
  description = "Azure AI Search pricing tier"
  type        = string
  default     = "basic"

  # Options:
  # - free: Free tier (limited features, good for testing)
  # - basic: Basic tier (~$75/month, good for development)
  # - standard: Standard tier (~$250/month, production-ready)
  # - standard2: Standard tier with more capacity
  # - standard3: Highest tier for large-scale deployments

  validation {
    condition     = contains(["free", "basic", "standard", "standard2", "standard3"], var.ai_search_sku)
    error_message = "AI Search SKU must be free, basic, standard, standard2, or standard3."
  }
}

# Storage Configuration
variable "storage_account_tier" {
  description = "Storage account tier"
  type        = string
  default     = "Standard"  # Standard is cheaper, Premium is faster

  validation {
    condition     = contains(["Standard", "Premium"], var.storage_account_tier)
    error_message = "Storage tier must be Standard or Premium."
  }
}

variable "storage_replication_type" {
  description = "Storage replication type"
  type        = string
  default     = "LRS"  # Locally Redundant Storage (cheapest)

  # Options:
  # - LRS: Locally Redundant (3 copies in one datacenter)
  # - GRS: Geo-Redundant (6 copies across 2 regions)
  # - ZRS: Zone-Redundant (3 copies across availability zones)
  # - GZRS: Geo-Zone-Redundant (best durability, most expensive)
}

# Tags
variable "additional_tags" {
  description = "Additional tags to apply to all resources"
  type        = map(string)
  default     = {}
}
