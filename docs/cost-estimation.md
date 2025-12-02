# Cost Estimation Guide

## Overview

This document provides detailed cost estimates for running the AI-Powered Documentation Assistant system, including LLM usage, Azure infrastructure, and operational costs.

## LLM Usage Costs

### Token Usage Per Request

#### Goal Decomposition
- **Input tokens**: ~2,000 tokens
- **Output tokens**: ~250 tokens per query
- **Model**: GPT-4o-mini
- **Cost**: ~$0.0003 per request

#### Playbook Generation (per subtask)
- **Input tokens**: ~25,000 tokens (includes search results)
- **Output tokens**: ~1,500 tokens per query
- **Model**: GPT-4o or GPT-4o-large
- **Cost**: ~$0.05-0.10 per subtask

#### Synthesis
- **Input tokens**: ~5,000 tokens
- **Output tokens**: ~1,000 tokens per query
- **Model**: GPT-4o
- **Cost**: ~$0.10-0.15 per synthesis

### Per Playbook Generation Breakdown

Typical playbook generation (1 goal decomposition, 4-5 playbook generations, 1 synthesis):

| Component | Input Tokens | Output Tokens | Cost Range |
|-----------|-------------|---------------|------------|
| Goal Decomposition | 2,000 | 250 | $0.0003 |
| Playbook Gen (×4-5) | 100,000-125,000 | 6,000-7,500 | $0.20-0.50 |
| Synthesis | 5,000 | 1,000 | $0.10-0.15 |
| Search & Reranking | Variable | Variable | $0.004-0.01 |
| **Total per Playbook** | **~110,000-140,000** | **~7,500** | **$0.30-0.65** |

### Monthly LLM Usage Estimates

Based on typical usage patterns:

**Low Usage (100 playbooks/month)**:
- Input tokens: 11-14 million
- Output tokens: 750K
- **Cost**: $30-45/month

**Medium Usage (500 playbooks/month)**:
- Input tokens: 55-70 million
- Output tokens: 3.75 million
- **Cost**: $150-225/month

**High Usage (1,000 playbooks/month)**:
- Input tokens: 110-140 million
- Output tokens: 7.5 million
- **Cost**: $300-450/month

### Detailed Token Cost Breakdown

#### Azure OpenAI Pricing (Pay-as-you-go)

| Model | Input Cost | Output Cost | Use Case |
|-------|-----------|-------------|----------|
| GPT-4o-mini | $0.15/1M tokens | $0.60/1M tokens | Goal decomposition, reranking |
| GPT-4o | $2.50/1M tokens | $10.00/1M tokens | Playbook generation, synthesis |
| GPT-4o-large | $5.00/1M tokens | $15.00/1M tokens | Complex playbook generation |
| text-embedding-ada-002 | $0.10/1M tokens | N/A | Embeddings |

#### Monthly Token Usage (Medium - 500 playbooks)

**Input Tokens**:
- Goal decomposition: 1M tokens
- Playbook generation: 50-62.5M tokens
- Synthesis: 2.5M tokens
- Search embeddings: 2M tokens
- **Total input**: ~55-70M tokens
- **Cost**: $2.50 × 60M ÷ 1M = **$150/month**

**Output Tokens**:
- Goal decomposition: 125K tokens
- Playbook generation: 3-3.75M tokens
- Synthesis: 500K tokens
- **Total output**: ~3.75M tokens
- **Cost**: $10.00 × 3.75M ÷ 1M = **$37.50/month**

**Embeddings**:
- Initial ingestion: 50K documents × 1,500 tokens = 75M tokens (one-time)
- Incremental updates: ~2M tokens/month
- **Cost**: $0.10 × 2M ÷ 1M = **$0.20/month** (after initial ingestion)

**Total LLM Cost (Medium Usage)**: **~$188/month**

## Azure Infrastructure Costs

### Core Services

#### 1. Azure OpenAI Service
- **Included in LLM costs above**
- Pay-as-you-go pricing
- No base fee, only token usage

#### 2. Azure AI Search (Hybrid Search)

**Basic Tier** (Development/Small Production):
- 1 replica, 1 partition
- Up to 15 indexes
- 2GB storage
- **Cost**: $75/month

**Standard S1 Tier** (Production):
- 3 replicas, 1 partition
- 25GB storage
- Better performance and availability
- **Cost**: $250/month

**Recommended**: Basic for development, Standard S1 for production

#### 3. Azure Database for PostgreSQL

**Basic Tier** (Development):
- 1 vCore
- 5GB-1TB storage
- **Cost**: $25-50/month (depending on storage)

**General Purpose** (Production):
- 2-4 vCores
- 100GB storage
- Better performance and backups
- **Cost**: $100-250/month

**Recommended**: Basic ($25/month) for dev, General Purpose ($150/month) for production

#### 4. Azure Blob Storage

**Storage Costs**:
- Hot tier: $0.0184/GB/month
- Cool tier: $0.01/GB/month
- 50K documents (~10GB): **$0.18-0.50/month**

**Transaction Costs**:
- Write operations: $0.05 per 10K operations
- Read operations: $0.004 per 10K operations
- Typical monthly usage: **$2-5/month**

**Total Blob Storage**: **$3-6/month**

#### 5. Azure Key Vault

**Base Cost**: $0.03 per 10K operations
- Typical usage: 100K operations/month
- **Cost**: $0.30/month

**Secrets**: $0.03 per secret per month
- ~10 secrets
- **Cost**: $0.30/month

**Total Key Vault**: **$0.60/month**

#### 6. Azure Application Insights

**Basic Ingestion**:
- First 5GB free per month
- $2.30/GB after that
- Typical usage: 2-5GB/month
- **Cost**: $0-5/month

**Data Retention**:
- 90 days free
- Extended retention: $0.10/GB/month
- **Cost**: $0-3/month

**Total Application Insights**: **$0-8/month**

#### 7. Azure Virtual Network (Optional)

**VNet Peering**: $0.01/GB
- Typical usage: 10GB/month
- **Cost**: $0.10/month

**Private Endpoints**: $0.01/hour per endpoint
- 3 endpoints × 730 hours
- **Cost**: $22/month

**Total Networking**: **$0-25/month** (if using private networking)

### Infrastructure Cost Summary

| Service | Development | Production |
|---------|-------------|------------|
| Azure AI Search | $75/month | $250/month |
| PostgreSQL | $25/month | $150/month |
| Blob Storage | $5/month | $10/month |
| Key Vault | $0.60/month | $0.60/month |
| Application Insights | $5/month | $8/month |
| Networking (Optional) | $0/month | $25/month |
| **Infrastructure Subtotal** | **$110.60/month** | **$443.60/month** |

## Total Cost Estimates

### Development Environment

| Component | Monthly Cost |
|-----------|--------------|
| LLM Usage (100 playbooks) | $30-45 |
| Azure Infrastructure | $111 |
| **Total** | **$141-156/month** |

### Small Production (500 playbooks/month)

| Component | Monthly Cost |
|-----------|--------------|
| LLM Usage | $150-225 |
| Azure Infrastructure | $444 |
| **Total** | **$594-669/month** |

### Large Production (1,000 playbooks/month)

| Component | Monthly Cost |
|-----------|--------------|
| LLM Usage | $300-450 |
| Azure Infrastructure | $444 |
| **Total** | **$744-894/month** |

## Cost Optimization Strategies

### LLM Usage Optimization

1. **Model Selection**:
   - Use GPT-4o-mini for simple tasks (goal decomposition, reranking)
   - Reserve GPT-4o-large only for complex playbooks
   - **Savings**: 30-40% on LLM costs

2. **Prompt Engineering**:
   - Minimize prompt size
   - Use efficient system prompts
   - Compress context when possible
   - **Savings**: 10-20% on token usage

3. **Caching**:
   - Cache search results within session
   - Reuse similar playbooks
   - Cache embeddings
   - **Savings**: 5-10% on repeated queries

4. **Batch Processing**:
   - Process multiple documents at once
   - Batch embedding generation
   - **Savings**: 15-25% on processing costs

### Infrastructure Optimization

1. **Right-Sizing**:
   - Start with Basic tier, scale up as needed
   - Monitor actual usage vs. capacity
   - **Savings**: $200-300/month initially

2. **Storage Optimization**:
   - Use Cool tier for archived documents
   - Implement lifecycle policies
   - Compress large documents
   - **Savings**: $5-10/month

3. **Reserved Capacity**:
   - 1-year reservation: 25% discount
   - 3-year reservation: 50% discount
   - Apply to predictable resources (Search, PostgreSQL)
   - **Savings**: $100-150/month with reservations

4. **Auto-Scaling**:
   - Scale down during off-hours
   - Use consumption-based pricing where possible
   - **Savings**: 20-30% on variable costs

### Monitoring and Alerts

Set up cost alerts for:
- Daily LLM token usage > threshold
- Search index size growth
- Database storage utilization
- Unexpected service spikes

**Recommended Tools**:
- Azure Cost Management + Billing
- Application Insights usage metrics
- Custom Langfuse dashboards

## Cost Breakdown by Feature

### Document Ingestion (One-Time + Maintenance)

**Initial Ingestion (50K documents)**:
- Embedding generation: 75M tokens × $0.10/1M = $7.50
- Storage: 10GB × $0.0184 = $0.18
- Processing: ~2 hours compute
- **One-time cost**: ~$10-15

**Monthly Maintenance**:
- Incremental updates: 1,000 docs
- Embeddings: 1.5M tokens × $0.10/1M = $0.15
- Storage growth: $0.50/month
- **Ongoing cost**: ~$1-2/month

### Search & Retrieval

**Per 1,000 searches**:
- Hybrid search: $0 (included in Search tier)
- Reranking: 1,000 × $0.001 = $1.00
- **Cost**: $1/1,000 searches

### Playbook Generation

**Per playbook** (detailed breakdown):
- Goal decomposition: $0.0003
- Search queries (2 per subtask, 4 subtasks): 8 × $0.001 = $0.008
- Playbook generation (4 subtasks): 4 × $0.075 = $0.30
- Synthesis: $0.125
- **Total**: $0.35 per playbook

## Annual Cost Projections

### Small Organization (500 playbooks/month)

| Year | Monthly Avg | Annual Total | Notes |
|------|-------------|--------------|-------|
| Year 1 | $650 | $7,800 | Initial setup + learning |
| Year 2 | $550 | $6,600 | Optimizations + reservations |
| Year 3 | $500 | $6,000 | Mature usage patterns |

**3-Year Total**: ~$20,400

### Enterprise (2,000 playbooks/month)

| Year | Monthly Avg | Annual Total | Notes |
|------|-------------|--------------|-------|
| Year 1 | $1,400 | $16,800 | Initial scale-up |
| Year 2 | $1,200 | $14,400 | Reserved capacity |
| Year 3 | $1,100 | $13,200 | Fully optimized |

**3-Year Total**: ~$44,400

## Cost Comparison: Build vs. Buy

### This Solution (Self-Hosted on Azure)

**Annual Cost** (500 playbooks/month): $6,600-7,800

**Benefits**:
- Full control and customization
- Own your data and infrastructure
- No per-seat licensing
- Unlimited users

### Alternative Solutions

**GitHub Copilot Enterprise**:
- $39/user/month
- 10 users = $390/month = $4,680/year
- Limited to code, not infrastructure playbooks

**Traditional Documentation Search**:
- Algolia: $199-399/month = $2,400-4,800/year
- No AI generation, search only

**Manual Process**:
- Engineer time: 2 hours/playbook × $100/hour = $200/playbook
- 500 playbooks/year = $100,000/year in labor

**ROI**: Self-hosted solution pays for itself with 40-50 playbooks

## Frequently Asked Questions

### Q: How much does the initial setup cost?

**A**: Initial setup costs are minimal:
- Infrastructure provisioning: $0 (Terraform)
- Initial document ingestion: $10-15
- Testing and configuration: $5-10
- **Total**: ~$25-30 one-time cost

### Q: Can I run this cheaper?

**A**: Yes, development setup can run for ~$140/month:
- Use Basic tiers for all services
- Process fewer documents initially
- Limit playbook generations during testing

### Q: What happens if I exceed my budget?

**A**: Set up Azure Cost Management alerts:
- Daily budget alerts
- Monthly spending limits
- Automatic scale-down policies
- Can pause non-critical services

### Q: How do costs scale with usage?

**A**: Costs scale primarily with:
- **Linear**: Number of playbooks generated
- **Sublinear**: Infrastructure (shared across users)
- **Fixed**: Base service tiers

Doubling usage increases costs by ~60-70%, not 100%

### Q: Are there any hidden costs?

**A**: Minimal hidden costs:
- Egress bandwidth: $0.05-0.08/GB (typically <$5/month)
- GitHub API usage: Free up to 5,000 requests/hour
- Developer time: Varies by organization

### Q: How can I predict my costs?

**A**: Use this formula:
```
Monthly Cost = Infrastructure_Base + (Playbooks × $0.35) + (Documents × $0.0002)

Where:
- Infrastructure_Base = $111 (dev) or $444 (prod)
- Playbooks = number of playbooks generated per month
- Documents = number of documents ingested per month
```

**Example**: 300 playbooks, 1,000 new docs
```
Cost = $444 + (300 × $0.35) + (1,000 × $0.0002)
     = $444 + $105 + $0.20
     = $549.20/month
```

## Cost Tracking and Reporting

### Azure Cost Management

**Setup**:
1. Enable Azure Cost Management in portal
2. Create cost analysis views by service
3. Set up budget alerts
4. Export cost data to Power BI

### Langfuse Cost Tracking

**LLM-Specific Costs**:
- Track token usage per agent
- Monitor cost per playbook
- Analyze model performance vs. cost
- Export to CSV for analysis

### Custom Dashboards

**Recommended Metrics**:
- Cost per playbook generated
- Infrastructure cost per user
- Token usage trends
- Storage growth rate
- Search query volume

## Summary

### Key Takeaways

1. **Development**: ~$140-160/month
2. **Production (Small)**: ~$600-670/month (500 playbooks)
3. **Production (Large)**: ~$750-900/month (1,000 playbooks)

### Cost Drivers

1. **LLM Usage** (30-60% of total): Scales with playbook generation
2. **Azure AI Search** (20-40%): Fixed cost, choose right tier
3. **PostgreSQL** (10-25%): Scales with data volume
4. **Other Infrastructure** (5-10%): Relatively fixed

### Optimization Priorities

1. **Immediate**: Use GPT-4o-mini where possible (40% savings)
2. **Short-term**: Right-size infrastructure (20% savings)
3. **Long-term**: Reserved capacity (25-50% savings)

### ROI Calculation

**Cost per playbook**: $0.35 (LLM) + $1.20 (infrastructure share) = **$1.55**

**Value per playbook**:
- Manual creation time: 2 hours × $100/hour = $200
- **ROI**: ~130:1 return on investment

---

**Last Updated**: December 2024
**Next Review**: Quarterly cost analysis recommended
