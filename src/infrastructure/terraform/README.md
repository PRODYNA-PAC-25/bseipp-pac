# Terraform Infrastructure Setup

This directory contains Infrastructure as Code (IaC) using Terraform to provision all Azure resources needed for the Document Assistant application.

## What is Terraform?

Terraform is a tool that lets you define cloud infrastructure in code files instead of clicking through the Azure Portal. Benefits:
- **Repeatable**: Run `terraform apply` to create identical environments
- **Version controlled**: Infrastructure changes are tracked in Git
- **Documented**: The code itself documents what resources exist
- **Safe**: Preview changes before applying them

## Prerequisites

### 1. Install Terraform

**macOS:**
```bash
brew install terraform
```

**Windows:**
```powershell
choco install terraform
```

**Linux:**
```bash
wget https://releases.hashicorp.com/terraform/1.6.0/terraform_1.6.0_linux_amd64.zip
unzip terraform_1.6.0_linux_amd64.zip
sudo mv terraform /usr/local/bin/
```

Verify installation:
```bash
terraform --version
```

### 2. Install Azure CLI

**macOS:**
```bash
brew install azure-cli
```

**Windows:**
Download from: https://aka.ms/installazurecliwindows

**Linux:**
```bash
curl -sL https://aka.ms/InstallAzureCLIDeb | sudo bash
```

Verify installation:
```bash
az --version
```

### 3. Azure Subscription

You need an Azure subscription. Get a free trial at: https://azure.microsoft.com/free/

## Quick Start (Step-by-Step)

### Step 1: Login to Azure

```bash
az login
```

This will open a browser window. Login with your Azure credentials.

### Step 2: Set Your Azure Subscription

```bash
# List available subscriptions
az account list --output table

# Set the subscription you want to use
az account set --subscription "YOUR_SUBSCRIPTION_ID"
```

### Step 3: Create Configuration File

```bash
# Copy the example file
cp terraform.tfvars.example terraform.tfvars

# Edit the file with your values
nano terraform.tfvars  # or use your preferred editor
```

Fill in these required values in `terraform.tfvars`:
```hcl
project_name = "docassist"           # Your project name (lowercase, no spaces)
location     = "eastus"               # Azure region
environment  = "dev"                  # dev, staging, or prod

# Database credentials (choose strong passwords!)
db_admin_username = "dbadmin"
db_admin_password = "YourSecurePassword123!"  # Min 8 chars, must include uppercase, lowercase, number

# Optional: customize resource SKUs
postgres_sku = "B_Standard_B1ms"      # Basic tier for dev
ai_search_sku = "basic"                # Basic tier for dev
```

### Step 4: Initialize Terraform

This downloads the Azure provider and prepares Terraform:

```bash
terraform init
```

You should see: `Terraform has been successfully initialized!`

### Step 5: Preview Changes

See what Terraform will create **without actually creating anything**:

```bash
terraform plan
```

This shows you:
- What resources will be created
- Estimated costs
- Any errors in your configuration

### Step 6: Create Resources

Actually create the Azure resources:

```bash
terraform apply
```

Terraform will show you the plan again and ask for confirmation. Type `yes` to proceed.

This will take **10-15 minutes** to create all resources. You'll see progress as each resource is created.

### Step 7: Get Output Values

After creation, Terraform outputs important values:

```bash
terraform output
```

You'll see:
- Database connection string
- Azure OpenAI endpoint
- Azure AI Search endpoint
- Storage account name
- Key Vault URL

**Copy these values!** You'll need them for your application configuration.

## What Gets Created

Terraform will create these Azure resources:

| Resource | Purpose | Estimated Monthly Cost |
|----------|---------|----------------------|
| **Resource Group** | Container for all resources | Free |
| **PostgreSQL Flexible Server** | Database for structured data | ~$25 (Basic tier) |
| **Azure OpenAI Service** | LLM and embeddings | ~$50-100 (pay per use) |
| **Azure AI Search** | Vector search engine | ~$75 (Basic tier) |
| **Storage Account** | Blob storage for raw documents | ~$5 |
| **Key Vault** | Secure secrets management | ~$1 |
| **Application Insights** | Monitoring and logs | ~$5 |
| **Virtual Network** | Private networking | Free |

**Total Development Cost: ~$160-190/month**

Production costs will be higher with scaled-up SKUs.

## Common Commands

```bash
# Initialize Terraform (run once, or after adding new providers)
terraform init

# Format your Terraform files
terraform fmt

# Validate configuration
terraform validate

# Preview changes
terraform plan

# Apply changes (create/update resources)
terraform apply

# Show current state
terraform show

# List all resources
terraform state list

# Get output values
terraform output

# Destroy all resources (DELETE EVERYTHING - be careful!)
terraform destroy
```

## File Structure

```
terraform/
├── README.md                  # This file
├── main.tf                    # Main configuration, provider setup
├── variables.tf               # Input variable definitions
├── outputs.tf                 # Output value definitions
├── terraform.tfvars.example   # Example values (copy to terraform.tfvars)
├── terraform.tfvars           # Your actual values (gitignored)
├── postgres.tf                # PostgreSQL database
├── openai.tf                  # Azure OpenAI Service
├── ai-search.tf               # Azure AI Search
├── storage.tf                 # Blob Storage
├── key-vault.tf               # Key Vault for secrets
├── app-insights.tf            # Application Insights monitoring
└── network.tf                 # VNet and networking
```

## Troubleshooting

### Error: "Subscription not found"
```bash
# Make sure you're logged in
az login

# Set your subscription
az account set --subscription "YOUR_SUBSCRIPTION_ID"
```

### Error: "Resource name already exists"
Change `project_name` in `terraform.tfvars` to something unique.

### Error: "Insufficient permissions"
Your Azure account needs "Contributor" role on the subscription.

### Error: "Quota exceeded"
Some regions have limited capacity. Try changing `location` to a different region (e.g., "westus2", "westeurope").

### Want to start over?
```bash
# Destroy everything
terraform destroy

# Clean up local state
rm -rf .terraform terraform.tfstate*

# Start fresh
terraform init
terraform apply
```

## Cost Management

### Development Tips:
- Use Basic tier SKUs (already configured in example)
- Destroy resources when not in use: `terraform destroy`
- Set spending alerts in Azure Portal

### Checking Costs:
```bash
# View cost estimate before applying
terraform plan

# Check actual costs in Azure Portal
az consumption usage list --output table
```

## Next Steps

After running `terraform apply`:

1. **Copy output values** to your `.env` file
2. **Test connectivity** to each service
3. **Run database migrations**: `alembic upgrade head`
4. **Start your application**: `uvicorn src.services.main:app`

## Getting Help

- Terraform docs: https://registry.terraform.io/providers/hashicorp/azurerm/latest/docs
- Azure docs: https://docs.microsoft.com/azure/
- If stuck, check `terraform.log` for detailed error messages

## Security Notes

⚠️ **NEVER commit `terraform.tfvars` to Git!** It contains secrets.

The `.gitignore` file already excludes:
- `terraform.tfvars`
- `*.tfstate`
- `.terraform/`

Always use Azure Key Vault for production secrets, not Terraform variables.
