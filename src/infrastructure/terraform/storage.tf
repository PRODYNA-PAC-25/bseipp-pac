# Azure Storage Account
# This creates blob storage for raw documents and file storage

resource "azurerm_storage_account" "main" {
  name                     = "${var.project_name}${var.environment}st${random_string.unique.result}"
  resource_group_name      = azurerm_resource_group.main.name
  location                 = azurerm_resource_group.main.location
  account_tier             = var.storage_account_tier
  account_replication_type = var.storage_replication_type

  # Security settings
  min_tls_version                 = "TLS1_2"
  allow_nested_items_to_be_public = false  # Don't allow public blob access
  enable_https_traffic_only       = true   # Force HTTPS

  # Blob properties
  blob_properties {
    # Enable versioning for backup/audit
    versioning_enabled = true

    # Delete protection
    delete_retention_policy {
      days = 7  # Keep deleted blobs for 7 days
    }

    # Container delete protection
    container_delete_retention_policy {
      days = 7
    }
  }

  tags = merge(
    azurerm_resource_group.main.tags,
    var.additional_tags,
    {
      Name = "Storage Account"
    }
  )
}

# Blob Container for raw documents
resource "azurerm_storage_container" "documents" {
  name                  = "documents"
  storage_account_name  = azurerm_storage_account.main.name
  container_access_type = "private"  # Private access only
}

# Blob Container for versioned documents
resource "azurerm_storage_container" "versions" {
  name                  = "versions"
  storage_account_name  = azurerm_storage_account.main.name
  container_access_type = "private"
}

# Blob Container for backups
resource "azurerm_storage_container" "backups" {
  name                  = "backups"
  storage_account_name  = azurerm_storage_account.main.name
  container_access_type = "private"
}
