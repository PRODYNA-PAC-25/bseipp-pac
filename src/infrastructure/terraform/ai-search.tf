# Azure AI Search (formerly Cognitive Search)
# This creates a vector search service for hybrid search capabilities

resource "azurerm_search_service" "main" {
  name                = "${var.project_name}-${var.environment}-search-${random_string.unique.result}"
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  sku                 = var.ai_search_sku

  # Replica and partition configuration (scale)
  # For basic tier, these are fixed at 1
  replica_count   = 1
  partition_count = 1

  # Network access
  public_network_access_enabled = true  # Allow public access for development

  tags = merge(
    azurerm_resource_group.main.tags,
    var.additional_tags,
    {
      Name = "Azure AI Search Service"
    }
  )
}

# Note: Search indexes are created by the application, not Terraform
# Your Python code will create indexes with the appropriate schema
# including vector fields for embeddings
