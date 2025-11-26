# Azure OpenAI Service
# This creates an Azure OpenAI resource with GPT-4, GPT-3.5, and embedding models

# Azure OpenAI Account (Cognitive Services)
resource "azurerm_cognitive_account" "openai" {
  name                = "${var.project_name}-${var.environment}-openai"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  kind                = "OpenAI"  # This is Azure OpenAI Service
  sku_name            = "S0"       # Standard tier (pay-per-use)

  # Network access
  # In production, restrict this to your VNet only
  public_network_access_enabled = true  # Allow public access for development

  tags = merge(
    azurerm_resource_group.main.tags,
    var.additional_tags,
    {
      Name = "Azure OpenAI Service"
    }
  )
}

# Model Deployments
# These deploy specific models (GPT-4, GPT-3.5, embeddings) to your Azure OpenAI resource

# GPT-4 Deployment (for complex queries)
resource "azurerm_cognitive_deployment" "openai" {
  for_each = var.openai_deployments

  name                 = each.key
  cognitive_account_id = azurerm_cognitive_account.openai.id

  model {
    format  = "OpenAI"
    name    = each.value.model_name
    version = each.value.model_version
  }

  scale {
    type     = each.value.scale_type
    capacity = each.value.capacity  # Tokens per minute (TPM) in thousands
  }
}

# Example of what gets created with default variables:
#
# 1. gpt-4 deployment:
#    - Model: GPT-4 (0613 version)
#    - Capacity: 10K tokens/minute
#    - Best for: Complex reasoning, high-quality responses
#
# 2. gpt-35-turbo deployment:
#    - Model: GPT-3.5 Turbo (0613 version)
#    - Capacity: 30K tokens/minute
#    - Best for: Fast responses, simple queries, lower cost
#
# 3. text-embedding-ada-002 deployment:
#    - Model: Ada-002 embeddings
#    - Capacity: 120K tokens/minute
#    - Best for: Generating vector embeddings for search

# Private Endpoint (Optional - for production)
# Uncomment this to connect to OpenAI via private network only
# resource "azurerm_private_endpoint" "openai" {
#   name                = "${var.project_name}-${var.environment}-openai-pe"
#   location            = azurerm_resource_group.main.location
#   resource_group_name = azurerm_resource_group.main.name
#   subnet_id           = azurerm_subnet.private_endpoints.id
#
#   private_service_connection {
#     name                           = "openai-private-connection"
#     private_connection_resource_id = azurerm_cognitive_account.openai.id
#     subresource_names              = ["account"]
#     is_manual_connection           = false
#   }
# }
