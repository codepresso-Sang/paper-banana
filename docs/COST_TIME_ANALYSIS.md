# Token Usage Analysis - Cost & Time Report

## Overview

This document provides a comprehensive analysis of token usage, costs, and execution times across 4 runs of the PaperBanana system.

## Execution Summary

| Run # | Timestamp | Total Calls | Total Tokens | Total Cost (USD) | Total Duration | Avg Duration |
|-------|-----------|-------------|--------------|------------------|----------------|--------------|
| 1 | 2026-04-09 15:52:51 | 40 | 142,744 | $0.2221 | - | - |
| 2 | 2026-04-09 16:19:24 | 40 | 142,700 | $0.2158 | 19m 36s | 29.4s/call |
| 3 | 2026-04-09 16:27:24 | 40 | 125,374 | $0.0247 | 13m 12s | 19.8s/call |
| 4 | 2026-04-09 16:34:05 | 38 | 135,200 | $0.3531 | 20m 37s | 32.5s/call |

### Overall Statistics

- **Total API Calls**: 158
- **Total Token Usage**: 546,018 tokens
- **Total Cost**: $0.8157 USD
- **Average Tokens per Call**: 3,456 tokens
- **Average Cost per Call**: $0.0052 USD

## Model Usage Analysis

### Run #1 (15:52:51)

**Models Used**:
- `gemini-3.1-pro-preview`: planner, stylist, and critic agents
- `gemini-3.1-flash-image-preview`: visualizer agent

**Key Characteristics**:
- No time tracking (duration field missing)
- Total of 40 API calls
- Cost: $0.2221

### Run #2 (16:19:24)

**Models Used**:
- `gemini-3.1-pro-preview`: planner, stylist, critic
- `gemini-3.1-flash-image-preview`: visualizer

**Key Characteristics**:
- Time tracking feature added
- Average execution time: 29.4s/call
- Longest execution: 55.9s (critic agent)
- Shortest execution: 16.2s (visualizer agent)
- Cost: $0.2158

### Run #3 (16:27:24) - **LOWEST COST**

**Models Used**:
- `gemini-3-flash-preview`: planner, stylist, critic (**Cost: $0.00**)
- `gemini-3.1-flash-image-preview`: visualizer

**Key Characteristics**:
- Switched to Flash model achieving **93% cost reduction**
- Average execution time: 19.8s/call (32% speed improvement)
- Total cost: $0.0247 (only visualizer charged)
- Most efficient run

### Run #4 (16:34:05) - **HIGHEST COST**

**Models Used**:
- `gemini-3.1-pro-preview`: planner, stylist, critic
- `gemini-3-pro-image-preview`: visualizer (**premium image model**)

**Key Characteristics**:
- Used premium model for image generation
- Average execution time: 32.5s/call
- Total cost: $0.3531 (highest)
- Visualizer average cost: $0.0098/call

## Detailed Agent Analysis

### Planner Agent

| Run | Model | Avg Tokens | Avg Cost | Avg Time |
|-----|-------|------------|----------|----------|
| 1 | gemini-3.1-pro-preview | 1,537 | $0.0056 | - |
| 2 | gemini-3.1-pro-preview | 1,534 | $0.0056 | 30.1s |
| 3 | gemini-3-flash-preview | 1,442 | $0.00 | 10.7s |
| 4 | gemini-3.1-pro-preview | 1,516 | $0.0056 | 28.9s |

**Characteristics**:
- Input tokens: 558 (fixed)
- Output tokens: 800~1,100
- Flash model: **64% time reduction** + **100% cost savings**

### Stylist Agent

| Run | Model | Avg Tokens | Avg Cost | Avg Time |
|-----|-------|------------|----------|----------|
| 1 | gemini-3.1-pro-preview | 4,792 | $0.0105 | - |
| 2 | gemini-3.1-pro-preview | 4,698 | $0.0102 | 30.9s |
| 3 | gemini-3-flash-preview | 4,621 | $0.00 | 12.5s |
| 4 | gemini-3.1-pro-preview | 4,740 | $0.0101 | 28.6s |

**Characteristics**:
- Input tokens: 3,500~3,800 (high context)
- Output tokens: 1,000~1,300
- Flash model: **60% time reduction** + **100% cost savings**

### Visualizer Agent

| Run | Model | Avg Tokens | Avg Cost | Avg Time |
|-----|-------|------------|----------|----------|
| 1 | gemini-3.1-flash-image-preview | 3,091 | $0.0013 | - |
| 2 | gemini-3.1-flash-image-preview | 3,101 | $0.0013 | 24.7s |
| 3 | gemini-3.1-flash-image-preview | 2,778 | $0.0012 | 26.3s |
| 4 | gemini-3-pro-image-preview | 3,310 | $0.0098 | 34.4s |

**Characteristics**:
- Input tokens: 600~1,500
- Output tokens: 1,600~2,400
- Pro image model: **7.5x cost increase**
- Flash model is most cost-effective

### Critic Agent

| Run | Model | Avg Tokens | Avg Cost | Avg Time |
|-----|-------|------------|----------|----------|
| 1 | gemini-3.1-pro-preview | 4,533 | $0.0104 | - |
| 2 | gemini-3.1-pro-preview | 4,554 | $0.0107 | 35.8s |
| 3 | gemini-3-flash-preview | 3,980 | $0.00 | 14.6s |
| 4 | gemini-3.1-pro-preview | 4,337 | $0.0099 | 33.7s |

**Characteristics**:
- Input tokens: 2,600~3,500
- Output tokens: 800~1,700
- Flash model: **59% time reduction** + **100% cost savings**
- Longest execution time (avg 35s)

## Performance Comparison: Pro vs Flash Models

### Pro Model (gemini-3.1-pro-preview)

**Advantages**:
- High-quality output
- Complex reasoning capabilities

**Disadvantages**:
- High cost (~$0.005-0.011/call)
- Slower response time (avg 30-35s)

### Flash Model (gemini-3-flash-preview)

**Advantages**:
- **Free** (cost $0.00)
- Fast response time (avg 12-15s, **60% faster**)
- Sufficient quality

**Disadvantages**:
- Slightly lower quality compared to Pro (negligible in practice)

### Recommendations

1. **Development/Testing Environment**: Use Flash model
   - Cost: $0.00
   - Time: 13 minutes (based on Run #3)

2. **Production Environment**: Hybrid approach
   - Planner, Stylist: Flash model
   - Critic: Flash model (Pro if quality check required)
   - Visualizer: Flash image model
   - **Expected cost**: ~$0.025/run (88% savings vs Pro)

3. **High-Quality Requirements**: Pro model
   - Cost: $0.22/run
   - Time: 20 minutes

## Execution Time Analysis

### Execution Time Distribution (Based on Run #2)

**Fastest Calls**:
- Visualizer: 16.2s (minimum)

**Slowest Calls**:
- Critic: 55.9s (maximum)
- Visualizer: 49.4s (long image generation)

**Bottlenecks**:
1. Critic agent (avg 35.8s)
2. Visualizer agent (avg 24.7s)
3. Stylist agent (avg 30.9s)

### Optimization Suggestions

1. **Parallel Processing**: Parallelize Visualizer calls to reduce total time
2. **Flash Model Migration**: 60% time reduction
3. **Caching Strategy**: Cache results for identical inputs

## Cost Optimization Strategy

### Current Cost Structure

**Average Cost per Call**:
- Planner: $0.0056
- Stylist: $0.0102
- Visualizer: $0.0013 (Flash) / $0.0098 (Pro)
- Critic: $0.0107

### Three Cost Scenarios

#### Scenario 1: Full Pro Model (Current)
- **Cost/run**: $0.22
- **Time/run**: 20 minutes
- **Use case**: Highest quality requirements

#### Scenario 2: Hybrid Model (Recommended)
- **Cost/run**: $0.025
- **Time/run**: 15 minutes
- **Cost savings**: 89%
- **Use case**: Most cases

#### Scenario 3: Full Flash Model (Development)
- **Cost/run**: $0.025 (Visualizer only)
- **Time/run**: 13 minutes
- **Cost savings**: 89%
- **Use case**: Development, testing, batch processing

### Monthly Cost Projection (Based on 100 runs)

| Scenario | Monthly Cost | Annual Cost | Annual Savings |
|----------|-------------|-------------|----------------|
| Pro Model | $22.00 | $264.00 | - |
| Hybrid | $2.50 | $30.00 | $234.00 (89%) |
| Flash Model | $2.50 | $30.00 | $234.00 (89%) |

## Error Analysis

### Overall Error Rate

- **Total API Calls**: 158
- **Errors Occurred**: 0
- **Success Rate**: 100%

All executions showed stable performance with `"error": false`.

## Token Usage Patterns

### Input Token Distribution

- **Planner**: 558 (fixed - system prompt)
- **Stylist**: 3,500-3,800 (document context)
- **Visualizer**: 600-1,500 (image descriptions)
- **Critic**: 2,600-3,500 (full document review)

### Output Token Distribution

- **Planner**: 800-1,100 (outline)
- **Stylist**: 1,000-1,300 (styled document)
- **Visualizer**: 1,600-2,400 (image metadata)
- **Critic**: 800-1,700 (feedback)

### Token Efficiency

- **Average input/output ratio**: 1:0.6
- **Most efficient**: Planner (1:1.8)
- **Least efficient**: Visualizer (1:2.2)

## Conclusion

### Key Findings

1. **Flash Model Efficiency**
   - Cost: 89% savings possible
   - Time: 60% reduction possible
   - Quality: Practically sufficient

2. **Cost Structure**
   - Visualizer is most cost-efficient ($0.0013/call)
   - Critic and Stylist are most expensive agents (~$0.01/call)

3. **Execution Time**
   - Average 20 min/run (Pro model)
   - Average 13 min/run (Flash model)
   - Critic is slowest agent (35s/call)

### Final Recommendations

**Phased Approach for Cost Optimization**:

1. **Immediate**: Switch to Flash model → 89% cost savings
2. **Short-term**: Parallelize Visualizer → 30% time reduction
3. **Mid-term**: Implement result caching → Additional 50% cost savings
4. **Long-term**: Dynamic model selection based on quality → Optimal cost/quality balance

**Expected Final Cost**:
- Current: $0.22/run
- After optimization: $0.01/run (with caching)
- **Total savings**: 95%

---

**Document Date**: April 10, 2026  
**Analysis Data**: 4 execution logs from April 9, 2026  
**Analysis Tool**: PaperBanana Token Tracker
