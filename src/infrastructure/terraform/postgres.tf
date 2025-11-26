# Azure Database for PostgreSQL Flexible Server
# This creates a managed PostgreSQL database with pgvector extension support

# PostgreSQL Flexible Server
resource "azurerm_postgresql_flexible_server" "main" {
  name                   = "${var.project_name}-${var.environment}-postgres"
  resource_group_name    = azurerm_resource_group.main.name
  location               = azurerm_resource_group.main.location
  version                = "15"  # PostgreSQL version
  administrator_login    = var.db_admin_username
  administrator_password = var.db_admin_password

  # Server configuration
  sku_name   = var.postgres_sku
  storage_mb = var.postgres_storage_mb

  # Backup configuration
  backup_retention_days        = 7   # Keep backups for 7 days
  geo_redundant_backup_enabled = false  # Disable geo-redundant backups for dev (saves money)

  # High availability (disabled for development)
  # Enable this in production for 99.99% uptime SLA
  # high_availability {
  #   mode = "ZoneRedundant"
  # }

  tags = merge(
    azurerm_resource_group.main.tags,
    var.additional_tags,
    {
      Name = "PostgreSQL Database Server"
    }
  )
}

# PostgreSQL Database
# This creates the actual database within the server
resource "azurerm_postgresql_flexible_server_database" "main" {
  name      = "${var.project_name}_db"
  server_id = azurerm_postgresql_flexible_server.main.id
  collation = "en_US.utf8"
  charset   = "utf8"

  # Prevent accidental deletion in production
  lifecycle {
    prevent_destroy = false  # Set to true in production!
  }
}

# PostgreSQL Configuration - Enable pgvector extension
# pgvector allows storing and querying vector embeddings in PostgreSQL
resource "azurerm_postgresql_flexible_server_configuration" "pgvector" {
  name      = "azure.extensions"
  server_id = azurerm_postgresql_flexible_server.main.id
  value     = "VECTOR,PGCRYPTO"  # Enable vector and crypto extensions
}

# Firewall rule to allow Azure services
resource "azurerm_postgresql_flexible_server_firewall_rule" "azure_services" {
  name             = "AllowAzureServices"
  server_id        = azurerm_postgresql_flexible_server.main.id
  start_ip_address = "0.0.0.0"
  end_ip_address   = "0.0.0.0"
}

# Firewall rule to allow your local development machine
# This allows you to connect from your laptop for testing
resource "azurerm_postgresql_flexible_server_firewall_rule" "dev_access" {
  count            = var.environment == "dev" ? 1 : 0  # Only in development
  name             = "AllowDevelopmentAccess"
  server_id        = azurerm_postgresql_flexible_server.main.id
  start_ip_address = "0.0.0.0"  # Allow all IPs (dev only!)
  end_ip_address   = "255.255.255.255"

  # In production, replace with your specific IP:
  # start_ip_address = "YOUR_IP"
  # end_ip_address   = "YOUR_IP"
}
