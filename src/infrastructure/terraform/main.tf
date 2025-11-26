# Main Terraform Configuration
# This file sets up the Azure provider and creates the resource group

# Terraform configuration block
# Specifies which version of Terraform and which providers to use
terraform {
  required_version = ">= 1.0"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 3.80"  # Use Azure provider version 3.80 or newer
    }
  }

  # Optional: Store Terraform state in Azure Storage (recommended for teams)
  # Uncomment this block after creating a storage account manually
  # backend "azurerm" {
  #   resource_group_name  = "terraform-state-rg"
  #   storage_account_name = "tfstate"
  #   container_name       = "tfstate"
  #   key                  = "doc-assistant.tfstate"
  # }
}

# Configure the Azure Provider
# This tells Terraform how to talk to Azure
provider "azurerm" {
  features {
    # Enable soft-delete protection for Key Vault
    key_vault {
      purge_soft_delete_on_destroy = false  # Keep deleted vaults for 90 days
      recover_soft_deleted_key_vaults = true
    }

    # Enable soft-delete for databases
    resource_group {
      prevent_deletion_if_contains_resources = false  # Allow deletion even if resources exist
    }
  }
}

# Resource Group
# A container that holds related Azure resources
# Everything we create will go in this resource group
resource "azurerm_resource_group" "main" {
  name     = "${var.project_name}-${var.environment}-rg"
  location = var.location

  tags = {
    Environment = var.environment
    Project     = var.project_name
    ManagedBy   = "Terraform"
    Purpose     = "AI Document Assistant"
  }
}

# Random string for unique resource names
# Azure requires globally unique names for some resources (storage, key vault)
resource "random_string" "unique" {
  length  = 8
  special = false
  upper   = false
}
