# Azure Application Insights
# This creates monitoring and logging for your application

# Log Analytics Workspace (required for Application Insights)
resource "azurerm_log_analytics_workspace" "main" {
  name                = "${var.project_name}-${var.environment}-logs"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  sku                 = "PerGB2018"  # Pay per GB ingested
  retention_in_days   = 30           # Keep logs for 30 days

  tags = merge(
    azurerm_resource_group.main.tags,
    var.additional_tags,
    {
      Name = "Log Analytics Workspace"
    }
  )
}

# Application Insights
resource "azurerm_application_insights" "main" {
  name                = "${var.project_name}-${var.environment}-appinsights"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name
  workspace_id        = azurerm_log_analytics_workspace.main.id
  application_type    = "web"  # For web applications

  tags = merge(
    azurerm_resource_group.main.tags,
    var.additional_tags,
    {
      Name = "Application Insights"
    }
  )
}

# What you get with Application Insights:
# - Request tracking (API calls, response times, failures)
# - Dependency tracking (database queries, external API calls)
# - Exception tracking (errors and stack traces)
# - Custom events and metrics
# - Live metrics stream
# - Application Map (visualize dependencies)
# - Smart detection (anomaly alerts)
