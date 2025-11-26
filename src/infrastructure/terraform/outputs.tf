# Terraform Outputs
# These values are displayed after `terraform apply` completes
# You'll need to copy these into your application configuration

# Resource Group
output "resource_group_name" {
  description = "Name of the resource group"
  value       = azurerm_resource_group.main.name
}

output "location" {
  description = "Azure region where resources are deployed"
  value       = azurerm_resource_group.main.location
}

# PostgreSQL Database
output "postgres_server_name" {
  description = "PostgreSQL server name"
  value       = azurerm_postgresql_flexible_server.main.name
}

output "postgres_fqdn" {
  description = "PostgreSQL fully qualified domain name"
  value       = azurerm_postgresql_flexible_server.main.fqdn
}

output "postgres_database_name" {
  description = "PostgreSQL database name"
  value       = azurerm_postgresql_flexible_server_database.main.name
}

output "postgres_connection_string" {
  description = "PostgreSQL connection string (use this in your app)"
  value       = "postgresql://${var.db_admin_username}@${azurerm_postgresql_flexible_server.main.name}:${var.db_admin_password}@${azurerm_postgresql_flexible_server.main.fqdn}:5432/${azurerm_postgresql_flexible_server_database.main.name}"
  sensitive   = true  # Won't show in console, use `terraform output postgres_connection_string`
}

# Azure OpenAI
output "openai_endpoint" {
  description = "Azure OpenAI endpoint URL"
  value       = azurerm_cognitive_account.openai.endpoint
}

output "openai_key" {
  description = "Azure OpenAI API key"
  value       = azurerm_cognitive_account.openai.primary_access_key
  sensitive   = true
}

output "openai_deployments" {
  description = "Deployed OpenAI models"
  value       = { for k, v in azurerm_cognitive_deployment.openai : k => v.name }
}

# Azure AI Search
output "ai_search_endpoint" {
  description = "Azure AI Search endpoint URL"
  value       = "https://${azurerm_search_service.main.name}.search.windows.net"
}

output "ai_search_key" {
  description = "Azure AI Search admin key"
  value       = azurerm_search_service.main.primary_key
  sensitive   = true
}

# Storage Account
output "storage_account_name" {
  description = "Storage account name"
  value       = azurerm_storage_account.main.name
}

output "storage_connection_string" {
  description = "Storage account connection string"
  value       = azurerm_storage_account.main.primary_connection_string
  sensitive   = true
}

output "storage_blob_endpoint" {
  description = "Blob storage endpoint"
  value       = azurerm_storage_account.main.primary_blob_endpoint
}

# Key Vault
output "key_vault_name" {
  description = "Key Vault name"
  value       = azurerm_key_vault.main.name
}

output "key_vault_uri" {
  description = "Key Vault URI"
  value       = azurerm_key_vault.main.vault_uri
}

# Application Insights
output "app_insights_instrumentation_key" {
  description = "Application Insights instrumentation key"
  value       = azurerm_application_insights.main.instrumentation_key
  sensitive   = true
}

output "app_insights_connection_string" {
  description = "Application Insights connection string"
  value       = azurerm_application_insights.main.connection_string
  sensitive   = true
}

# Summary for .env file
output "env_file_template" {
  description = "Template for .env file - copy these values"
  value = <<-EOT
# Database
DATABASE_HOST=${azurerm_postgresql_flexible_server.main.fqdn}
DATABASE_PORT=5432
DATABASE_NAME=${azurerm_postgresql_flexible_server_database.main.name}
DATABASE_USER=${var.db_admin_username}@${azurerm_postgresql_flexible_server.main.name}
DATABASE_PASSWORD=${var.db_admin_password}
DATABASE_URL=postgresql+asyncpg://${var.db_admin_username}@${azurerm_postgresql_flexible_server.main.name}:${var.db_admin_password}@${azurerm_postgresql_flexible_server.main.fqdn}:5432/${azurerm_postgresql_flexible_server_database.main.name}

# Azure OpenAI
AZURE_OPENAI_ENDPOINT=${azurerm_cognitive_account.openai.endpoint}
AZURE_OPENAI_KEY=${azurerm_cognitive_account.openai.primary_access_key}
AZURE_OPENAI_API_VERSION=2024-02-01

# Azure AI Search
AZURE_SEARCH_ENDPOINT=https://${azurerm_search_service.main.name}.search.windows.net
AZURE_SEARCH_KEY=${azurerm_search_service.main.primary_key}

# Azure Storage
AZURE_STORAGE_ACCOUNT_NAME=${azurerm_storage_account.main.name}
AZURE_STORAGE_CONNECTION_STRING=${azurerm_storage_account.main.primary_connection_string}

# Azure Key Vault
AZURE_KEY_VAULT_URL=${azurerm_key_vault.main.vault_uri}

# Application Insights
APPINSIGHTS_INSTRUMENTATION_KEY=${azurerm_application_insights.main.instrumentation_key}
APPLICATIONINSIGHTS_CONNECTION_STRING=${azurerm_application_insights.main.connection_string}

# Application Settings
ENVIRONMENT=${var.environment}
LOG_LEVEL=INFO
EOT
  sensitive = true
}

# Helpful command
output "next_steps" {
  description = "What to do next"
  value = <<-EOT

✅ Terraform apply completed successfully!

Next steps:

1. Copy connection details to .env file:
   terraform output -raw env_file_template > ../.env

2. View sensitive outputs:
   terraform output postgres_connection_string
   terraform output openai_key
   terraform output ai_search_key

3. Test database connection:
   psql "$(terraform output -raw postgres_connection_string)"

4. Run database migrations:
   cd ../.. && alembic upgrade head

5. Start your application:
   uvicorn src.services.main:app --reload

📊 Estimated monthly cost: ~$160-190 (development tier)

EOT
}
